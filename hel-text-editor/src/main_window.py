import json
import os
import time

from PyQt5.QtCore import (QDateTime, QFileSystemWatcher, QSettings, QSize, QStandardPaths, Qt,
                          QTimer)
from PyQt5.QtGui import (QColor, QFont, QIcon, QKeySequence, QPixmap,
                         QTextCharFormat, QTextCursor, QTextListFormat)
from PyQt5.QtPrintSupport import QPrintDialog, QPrintPreviewDialog, QPrinter
from PyQt5.QtWidgets import (QAction, QActionGroup, QApplication, QColorDialog, QComboBox,
                             QDockWidget, QFileDialog, QFontComboBox, QInputDialog, QLabel,
                             QMainWindow, QMessageBox, QTabWidget, QTextBrowser, QToolBar,
                             QVBoxLayout, QWidget)

from . import fileio
from . import text_tools as tt
from . import themes
from .app_info import APP_ID, APP_NAME, HOMEPAGE, ORG_NAME, VERSION
from .editor import EditorWidget
from .findbar import FindBar
from .icons import make_icon

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_RECENT = 12

ENCODINGS = [
    ("UTF-8", "utf-8"),
    ("UTF-8 with BOM", "utf-8-sig"),
    ("UTF-16", "utf-16"),
    ("Windows-1256 (Arabic)", "cp1256"),
    ("ISO-8859-6 (Arabic)", "iso8859-6"),
    ("Windows-1252 (Western)", "cp1252"),
]

OPEN_FILTER = ("All Files (*);;Text Files (*.txt *.log *.md *.markdown);;"
               "Rich Text (*.rtf);;HTML (*.html *.htm)")
SAVE_FILTERS = {
    "Rich Text (*.rtf)": ".rtf",
    "HTML (*.html *.htm)": ".html",
    "Text Files (*.txt)": ".txt",
    "Markdown (*.md)": ".md",
    "All Files (*)": "",
}


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class MainWindow(QMainWindow):
    def __init__(self, files=None):
        super().__init__()
        self.settings = QSettings(ORG_NAME, APP_ID)
        self.zoom = 0
        self._prompting = False
        self._icon_actions = []       # (action, kind)
        self._editor_actions = []     # need an open document
        self._format_actions = []     # need a rich document
        self.font_color = QColor("#d32f2f")
        self.hl_color = QColor("#ffd54f")

        icon_path = os.path.join(BASE_DIR, "assets", "images", "splash_screen.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1000, 720)
        self.setAcceptDrops(True)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.find_bar = FindBar(lambda: self.ed)
        self.find_bar.message.connect(lambda m: self.statusBar().showMessage(m, 3000))
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.tabs)
        lay.addWidget(self.find_bar)
        self.setCentralWidget(container)

        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._file_changed)

        self._build_preview_dock()
        self._build_actions_and_menus()
        self._build_toolbars()
        self._build_statusbar()

        self._stats_timer = QTimer(self, singleShot=True, interval=200)
        self._stats_timer.timeout.connect(self._update_stats)
        self._preview_timer = QTimer(self, singleShot=True, interval=300)
        self._preview_timer.timeout.connect(self._update_preview)
        self._autosave_timer = QTimer(self, interval=20000)
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start()

        self._restore_settings()
        self._startup(files or [])

    # ================================================================ state
    @property
    def ed(self):
        w = self.tabs.currentWidget()
        return w if isinstance(w, EditorWidget) else None

    def editors(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]

    def _startup(self, files):
        self._check_recovery()
        if files:
            self.open_files(files)
        elif self.tabs.count() == 0:
            session = self.settings.value("session/files", [], type=list)
            active = self.settings.value("session/active", "", type=str)
            for p in session:
                if os.path.isfile(p):
                    self.open_path(p, quiet=True)
            for i, e in enumerate(self.editors()):
                if e.path == active:
                    self.tabs.setCurrentIndex(i)
        if self.tabs.count() == 0:
            self.new_tab()

    # ========================================================== construction
    def act(self, text, slot=None, shortcut=None, icon=None, tip=None, checkable=False,
            needs_editor=True, rich_only=False, checked=False):
        a = QAction(text, self)
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                a.setShortcuts([QKeySequence(s) for s in shortcut])
            elif isinstance(shortcut, QKeySequence.StandardKey):
                a.setShortcut(QKeySequence(shortcut))
            else:
                a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(tip + ((" (%s)" % a.shortcut().toString(QKeySequence.NativeText)) if shortcut else ""))
        if checkable:
            a.setCheckable(True)
            a.setChecked(checked)
        if slot:
            if checkable:
                a.toggled.connect(slot)
            else:
                a.triggered.connect(lambda *_: slot())
        if icon:
            self._icon_actions.append((a, icon))
        if needs_editor:
            self._editor_actions.append(a)
        if rich_only:
            self._format_actions.append(a)
        return a

    def _build_actions_and_menus(self):
        mb = self.menuBar()
        E = lambda f: (lambda: self.ed and f(self.ed))   # run on current editor

        # ------------------------------------------------------------ File
        self.a_new = self.act("New", self.new_tab, QKeySequence.New, "new", "New document", needs_editor=False)
        self.a_new_plain = self.act("New Plain Text", lambda: self.new_tab(rich=False), "Ctrl+Shift+N",
                                    tip="New plain-text document", needs_editor=False)
        self.a_open = self.act("Open…", self.open_dialog, QKeySequence.Open, "open", "Open a file", needs_editor=False)
        self.a_save = self.act("Save", lambda: self.ed and self.save_tab(self.ed), QKeySequence.Save, "save", "Save")
        self.a_save_as = self.act("Save As…", lambda: self.ed and self.save_tab_as(self.ed), QKeySequence.SaveAs,
                                  tip="Save with a new name")
        self.a_save_all = self.act("Save All", self.save_all, "Ctrl+Alt+S", tip="Save every modified document")
        self.a_export_pdf = self.act("Export as PDF…", self.export_pdf, tip="Export the document to PDF")
        self.a_print_preview = self.act("Print Preview…", self.print_preview)
        self.a_print = self.act("Print…", self.print_doc, QKeySequence.Print, "print", "Print")
        self.a_close = self.act("Close Tab", lambda: self.close_tab(self.tabs.currentIndex()), "Ctrl+W")
        self.a_quit = self.act("Quit", self.close, "Ctrl+Q", needs_editor=False)

        m = mb.addMenu("&File")
        for a in (self.a_new, self.a_new_plain, self.a_open):
            m.addAction(a)
        self.recent_menu = m.addMenu("Open Recent")
        self.recent_menu.aboutToShow.connect(self._rebuild_recent)
        m.addSeparator()
        for a in (self.a_save, self.a_save_as, self.a_save_all):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_export_pdf, self.a_print_preview, self.a_print):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_close)
        m.addAction(self.a_quit)

        # ------------------------------------------------------------ Edit
        self.a_undo = self.act("Undo", E(lambda e: e.undo()), QKeySequence.Undo, "undo", "Undo")
        self.a_redo = self.act("Redo", E(lambda e: e.redo()), QKeySequence.Redo, "redo", "Redo")
        self.a_cut = self.act("Cut", E(lambda e: e.cut()), QKeySequence.Cut)
        self.a_copy = self.act("Copy", E(lambda e: e.copy()), QKeySequence.Copy)
        self.a_paste = self.act("Paste", E(lambda e: e.paste()), QKeySequence.Paste)
        self.a_select_all = self.act("Select All", E(lambda e: e.selectAll()), QKeySequence.SelectAll)
        self.a_find = self.act("Find…", lambda: self.find_bar.open_bar(False), QKeySequence.Find, "find", "Find")
        self.a_replace = self.act("Replace…", lambda: self.find_bar.open_bar(True), "Ctrl+H", "replace", "Find and replace")
        self.a_find_next = self.act("Find Next", self.find_bar.find_next, ["F3", "Ctrl+G"])
        self.a_find_prev = self.act("Find Previous", self.find_bar.find_prev, "Shift+F3")
        self.a_goto = self.act("Go to Line…", self.goto_line, "Ctrl+Alt+G")
        self.a_dup = self.act("Duplicate Line", E(lambda e: e.duplicate_line()), "Ctrl+D")
        self.a_del_line = self.act("Delete Line", E(lambda e: e.delete_line()), "Ctrl+Shift+K")
        self.a_up = self.act("Move Line Up", E(lambda e: e.move_lines(-1)), "Alt+Up")
        self.a_down = self.act("Move Line Down", E(lambda e: e.move_lines(1)), "Alt+Down")
        self.a_join = self.act("Join Lines", E(lambda e: e.join_lines()), "Ctrl+J")
        self.a_datetime = self.act("Insert Date && Time", self.insert_datetime, "F5")
        self.a_stats = self.act("Document Statistics…", self.show_stats, "Ctrl+Shift+I")

        m = mb.addMenu("&Edit")
        for a in (self.a_undo, self.a_redo):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_cut, self.a_copy, self.a_paste, self.a_select_all):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_find, self.a_replace, self.a_find_next, self.a_find_prev, self.a_goto):
            m.addAction(a)
        m.addSeparator()
        lm = m.addMenu("Lines")
        for a in (self.a_dup, self.a_del_line, self.a_up, self.a_down, self.a_join):
            lm.addAction(a)
        m.addAction(self.a_datetime)
        m.addAction(self.a_stats)

        # ---------------------------------------------------------- Format
        self.a_bold = self.act("Bold", self.set_bold, "Ctrl+B", checkable=True, rich_only=True)
        self.a_italic = self.act("Italic", self.set_italic, "Ctrl+I", checkable=True, rich_only=True)
        self.a_underline = self.act("Underline", self.set_underline, "Ctrl+U", checkable=True, rich_only=True)
        self.a_strike = self.act("Strikethrough", self.set_strike, "Ctrl+Shift+X", checkable=True, rich_only=True)
        self.a_font_color = self.act("Font Color…", self.choose_font_color, icon="font-color", tip="Text colour", rich_only=True)
        self.a_highlight = self.act("Highlight Colour…", self.choose_highlight, icon="highlight", tip="Highlight colour", rich_only=True)
        self.a_no_highlight = self.act("Remove Highlight", self.remove_highlight, rich_only=True)
        self.a_left = self.act("Align Left", E(lambda e: e.set_alignment_abs(Qt.AlignLeft)), "Ctrl+L", "align-left", "Align left", rich_only=True)
        self.a_center = self.act("Center", E(lambda e: e.set_alignment_abs(Qt.AlignHCenter)), "Ctrl+E", "align-center", "Center", rich_only=True)
        self.a_right = self.act("Align Right", E(lambda e: e.set_alignment_abs(Qt.AlignRight)), "Ctrl+R", "align-right", "Align right", rich_only=True)
        self.a_justify = self.act("Justify", E(lambda e: e.set_alignment_abs(Qt.AlignJustify)), "Ctrl+Shift+J", "align-justify", "Justify", rich_only=True)
        self.a_bullets = self.act("Bulleted List", E(lambda e: e.toggle_list(QTextListFormat.ListDisc)), "Ctrl+Shift+8", "bullets", "Bulleted list", rich_only=True)
        self.a_numbers = self.act("Numbered List", E(lambda e: e.toggle_list(QTextListFormat.ListDecimal)), "Ctrl+Shift+7", "numbers", "Numbered list", rich_only=True)
        self.a_indent = self.act("Increase Indent", E(lambda e: e.change_indent(1)), "Ctrl+]", "indent", "Increase indent")
        self.a_outdent = self.act("Decrease Indent", E(lambda e: e.change_indent(-1)), "Ctrl+[", "outdent", "Decrease indent")
        self.a_ltr = self.act("Left-to-Right", E(lambda e: e.set_direction("ltr")), "Ctrl+Shift+L", "ltr", "Left-to-right paragraph")
        self.a_rtl = self.act("Right-to-Left", E(lambda e: e.set_direction("rtl")), "Ctrl+Shift+R", "rtl", "Right-to-left paragraph")
        self.a_auto_dir = self.act("Auto Direction", E(lambda e: e.set_direction("auto")), "Ctrl+Shift+A",
                                   tip="Direction follows the first letter of each paragraph (Arabic → RTL)")
        self.a_clear_fmt = self.act("Clear Formatting", E(lambda e: e.clear_formatting()), "Ctrl+Space", rich_only=True)
        self.a_rich_mode = self.act("Rich Text Mode", self.toggle_rich_mode, checkable=True, checked=True,
                                    tip="Off = plain text (monospace, no formatting)")

        m = mb.addMenu("F&ormat")
        for a in (self.a_bold, self.a_italic, self.a_underline, self.a_strike):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_font_color, self.a_highlight, self.a_no_highlight):
            m.addAction(a)
        m.addSeparator()
        am = m.addMenu("Alignment")
        for a in (self.a_left, self.a_center, self.a_right, self.a_justify):
            am.addAction(a)
        lm = m.addMenu("Lists && Indent")
        for a in (self.a_bullets, self.a_numbers, self.a_indent, self.a_outdent):
            lm.addAction(a)
        dm = m.addMenu("Text Direction")
        for a in (self.a_ltr, self.a_rtl, self.a_auto_dir):
            dm.addAction(a)
        m.addSeparator()
        m.addAction(self.a_clear_fmt)
        m.addAction(self.a_rich_mode)

        # ------------------------------------------------------------ Text
        T = lambda f, **kw: (lambda: self.ed and self._transform(f, **kw))
        m = mb.addMenu("&Text")
        cm = m.addMenu("Change Case")
        for label, fn in (("UPPERCASE", str.upper), ("lowercase", str.lower), ("Title Case", tt.title_case),
                          ("Swap Case", str.swapcase)):
            cm.addAction(self.act(label, T(fn, whole=False)))
        lm = m.addMenu("Lines")
        for label, fn in (("Sort Ascending", tt.sort_lines),
                          ("Sort Descending", lambda t: tt.sort_lines(t, reverse=True)),
                          ("Reverse Lines", tt.reverse_lines),
                          ("Remove Duplicate Lines", tt.unique_lines),
                          ("Remove Blank Lines", tt.remove_blank_lines)):
            lm.addAction(self.act(label, T(fn)))
        wm = m.addMenu("Whitespace")
        for label, fn in (("Trim Trailing Spaces", tt.trim_trailing), ("Collapse Repeated Spaces", tt.collapse_spaces)):
            wm.addAction(self.act(label, T(fn)))
        arm = m.addMenu("Arabic Tools")
        for label, fn in (("Remove Tashkeel (التشكيل)", tt.strip_tashkeel),
                          ("Remove Tatweel (ـ)", tt.strip_tatweel),
                          ("Digits → Arabic-Indic (٠١٢٣)", tt.to_eastern_digits),
                          ("Digits → Western (0123)", tt.to_western_digits)):
            arm.addAction(self.act(label, T(fn)))

        # ------------------------------------------------------------ View
        self.a_line_numbers = self.act("Line Numbers", self.apply_view_settings, checkable=True, checked=True,
                                       needs_editor=False, tip="Show line numbers in plain-text documents")
        self.a_wrap = self.act("Word Wrap", self.apply_view_settings, checkable=True, checked=True, needs_editor=False)
        self.a_preview = self.act("Preview Panel", self._toggle_preview, "F4", checkable=True, needs_editor=False,
                                  tip="Live preview (Markdown for plain text, formatted view for rich text)")
        self.a_zoom_in = self.act("Zoom In", lambda: self.change_zoom(1), ["Ctrl+=", "Ctrl++"], needs_editor=False)
        self.a_zoom_out = self.act("Zoom Out", lambda: self.change_zoom(-1), "Ctrl+-", needs_editor=False)
        self.a_zoom_reset = self.act("Reset Zoom", lambda: self.change_zoom(0), "Ctrl+0", needs_editor=False)
        self.a_fullscreen = self.act("Full Screen", self.toggle_fullscreen, "F11", needs_editor=False)
        self.a_next_tab = self.act("Next Tab", lambda: self._cycle_tab(1), "Ctrl+PgDown", needs_editor=False)
        self.a_prev_tab = self.act("Previous Tab", lambda: self._cycle_tab(-1), "Ctrl+PgUp", needs_editor=False)

        m = mb.addMenu("&View")
        for a in (self.a_line_numbers, self.a_wrap, self.a_preview):
            m.addAction(a)
        tm = m.addMenu("Theme")
        grp = QActionGroup(self)
        self.theme_actions = {}
        for name in themes.THEMES:
            a = QAction(name, self, checkable=True)
            a.triggered.connect(lambda _, n=name: self.set_theme(n))
            grp.addAction(a)
            tm.addAction(a)
            self.theme_actions[name] = a
        m.addSeparator()
        for a in (self.a_zoom_in, self.a_zoom_out, self.a_zoom_reset, self.a_fullscreen, self.a_next_tab, self.a_prev_tab):
            m.addAction(a)

        # -------------------------------------------------------- Encoding
        m = mb.addMenu("E&ncoding")
        self.enc_group = QActionGroup(self)
        self.enc_actions = {}
        for label, code in ENCODINGS:
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _, c=code: self.set_encoding(c))
            self.enc_group.addAction(a)
            m.addAction(a)
            self.enc_actions[code] = a
        m.addSeparator()
        rm = m.addMenu("Reopen with Encoding")
        for label, code in ENCODINGS:
            rm.addAction(self.act(label, lambda c=code: self.reopen_with_encoding(c)))
        m.addSeparator()
        self.eol_group = QActionGroup(self)
        self.eol_actions = {}
        for label, code in (("Unix (LF)", "\n"), ("Windows (CRLF)", "\r\n"), ("Classic Mac (CR)", "\r")):
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _, c=code: self.set_eol(c))
            self.eol_group.addAction(a)
            m.addAction(a)
            self.eol_actions[code] = a

        # ------------------------------------------------------------ Help
        m = mb.addMenu("&Help")
        m.addAction(self.act("Keyboard Shortcuts", self.show_shortcuts, "F1", needs_editor=False))
        m.addAction(self.act("About", self.show_about, needs_editor=False))

    def _build_toolbars(self):
        tb = QToolBar("File", self)
        tb.setObjectName("fileToolbar")
        tb.setIconSize(QSize(22, 22))
        tb.setMovable(False)
        for a in (self.a_new, self.a_open, self.a_save, self.a_print):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_undo, self.a_redo):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_find, self.a_replace):
            tb.addAction(a)
        self.addToolBar(tb)
        self.addToolBarBreak()

        fb = QToolBar("Format", self)
        fb.setObjectName("formatToolbar")
        fb.setIconSize(QSize(22, 22))
        fb.setMovable(False)
        self.font_combo = QFontComboBox()
        self.font_combo.setMaximumWidth(190)
        self.font_combo.setToolTip("Font family")
        self.font_combo.activated.connect(lambda _: self.apply_font_family())
        self.size_combo = QComboBox()
        self.size_combo.setEditable(True)
        self.size_combo.setToolTip("Font size")
        self.size_combo.addItems([str(s) for s in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72)])
        self.size_combo.setMaximumWidth(70)
        self.size_combo.activated.connect(lambda _: self.apply_font_size())
        self.size_combo.lineEdit().returnPressed.connect(self.apply_font_size)
        self._format_widgets = [self.font_combo, self.size_combo]
        fb.addWidget(self.font_combo)
        fb.addWidget(self.size_combo)
        fb.addSeparator()
        for a, style in ((self.a_bold, "font-weight:bold"), (self.a_italic, "font-style:italic"),
                         (self.a_underline, "text-decoration:underline"), (self.a_strike, "text-decoration:line-through")):
            a.setText({"Bold": "B", "Italic": "I", "Underline": "U", "Strikethrough": "S"}[a.text()])
            fb.addAction(a)
            w = fb.widgetForAction(a)
            w.setStyleSheet("QToolButton { %s; font-size:14px; min-width:18px; }" % style)
        fb.addSeparator()
        for a in (self.a_font_color, self.a_highlight):
            fb.addAction(a)
        fb.addSeparator()
        for a in (self.a_left, self.a_center, self.a_right, self.a_justify):
            fb.addAction(a)
        fb.addSeparator()
        for a in (self.a_bullets, self.a_numbers, self.a_outdent, self.a_indent):
            fb.addAction(a)
        fb.addSeparator()
        for a in (self.a_ltr, self.a_rtl):
            fb.addAction(a)
        self.addToolBar(fb)
        self.format_toolbar = fb

    def _build_statusbar(self):
        sb = self.statusBar()
        self.pos_label = QLabel("Ln 1, Col 1")
        self.stats_label = QLabel("")
        self.mode_label = QLabel("")
        self.enc_label = QLabel("")
        self.zoom_label = QLabel("")
        for w in (self.pos_label, self.stats_label, self.mode_label, self.enc_label, self.zoom_label):
            w.setStyleSheet("padding: 0 8px;")
            sb.addPermanentWidget(w)

    def _build_preview_dock(self):
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        self.preview_dock = QDockWidget("Preview", self)
        self.preview_dock.setObjectName("previewDock")
        self.preview_dock.setWidget(self.preview)
        self.addDockWidget(Qt.RightDockWidgetArea, self.preview_dock)
        self.preview_dock.hide()
        self.preview_dock.visibilityChanged.connect(self._preview_visibility)

    # ============================================================== settings
    def _restore_settings(self):
        s = self.settings
        theme = s.value("theme", "Light", type=str)
        if theme not in themes.THEMES:
            theme = "Light"
        self.a_line_numbers.setChecked(s.value("view/line_numbers", True, type=bool))
        self.a_wrap.setChecked(s.value("view/word_wrap", True, type=bool))
        self.set_theme(theme)
        geo = s.value("window/geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    def set_theme(self, name):
        themes.apply_theme(QApplication.instance(), name)
        self.theme_actions[name].setChecked(True)
        self.settings.setValue("theme", name)
        self.refresh_icons()

    def refresh_icons(self):
        color = self.palette().color(self.palette().ButtonText)
        for a, kind in self._icon_actions:
            accent = self.font_color if kind == "font-color" else self.hl_color if kind == "highlight" else None
            a.setIcon(make_icon(kind, color, accent))
        for ed in self.editors():
            ed.update()

    def apply_view_settings(self, *_):
        for ed in self.editors():
            self._configure_editor(ed)
        self.settings.setValue("view/line_numbers", self.a_line_numbers.isChecked())
        self.settings.setValue("view/word_wrap", self.a_wrap.isChecked())

    def _apply_saved_plain_font(self, ed):
        fam = self.settings.value("plain/font_family", "", type=str)
        size = self.settings.value("plain/font_size", 0, type=float)
        if not ed.rich and fam and size > 0:
            f = QFont(fam)
            f.setPointSizeF(size)
            ed.document().setDefaultFont(f)

    def _configure_editor(self, ed):
        ed.set_word_wrap(self.a_wrap.isChecked())
        ed.set_line_numbers(self.a_line_numbers.isChecked() and not ed.rich)

    # ================================================================= tabs
    def new_tab(self, rich=True):
        ed = EditorWidget(rich=rich)
        used = {e.untitled_no for e in self.editors() if e.path is None}
        n = 1
        while n in used:
            n += 1
        ed.untitled_no = n
        self._configure_editor(ed)
        self._apply_saved_plain_font(ed)
        if self.zoom:
            ed.zoomIn(self.zoom) if self.zoom > 0 else ed.zoomOut(-self.zoom)
        ed.document().modificationChanged.connect(lambda _m, e=ed: self._refresh_tab_title(e))
        ed.textChanged.connect(self._on_text_changed)
        ed.cursorPositionChanged.connect(self._on_cursor_moved)
        ed.selectionChanged.connect(self._on_cursor_moved)
        ed.currentCharFormatChanged.connect(lambda _f, e=ed: e is self.ed and self._sync_format())
        ed.undoAvailable.connect(lambda v, e=ed: e is self.ed and self.a_undo.setEnabled(v))
        ed.redoAvailable.connect(lambda v, e=ed: e is self.ed and self.a_redo.setEnabled(v))
        ed.filesDropped.connect(self.open_files)
        idx = self.tabs.addTab(ed, ed.display_name)
        self.tabs.setCurrentIndex(idx)
        ed.setFocus()
        self._refresh_tab_title(ed)
        return ed

    def _refresh_tab_title(self, ed):
        i = self.tabs.indexOf(ed)
        if i < 0:
            return
        dirty = ed.document().isModified()
        self.tabs.setTabText(i, ("● " if dirty else "") + ed.display_name)
        self.tabs.setTabToolTip(i, ed.path or ed.display_name)
        if ed is self.ed:
            self._update_window_title()

    def _update_window_title(self):
        ed = self.ed
        if ed is None:
            self.setWindowTitle(APP_NAME)
            return
        self.setWindowTitle("%s%s — %s" % ("*" if ed.document().isModified() else "", ed.display_name, APP_NAME))

    def _cycle_tab(self, step):
        n = self.tabs.count()
        if n:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % n)

    def _on_tab_changed(self, _i):
        ed = self.ed
        for other in self.editors():
            if other is not ed:
                other.set_matches([])
        for a in self._editor_actions:
            a.setEnabled(ed is not None)
        self._update_window_title()
        if ed is None:
            return
        self._update_mode_actions()
        self.a_undo.setEnabled(ed.document().isUndoAvailable())
        self.a_redo.setEnabled(ed.document().isRedoAvailable())
        self._on_cursor_moved()
        self._sync_format()
        self._update_stats()
        self._update_preview()
        self.find_bar.refresh()
        self.enc_actions.get(ed.encoding, self.enc_actions["utf-8"]).setChecked(True)
        self.eol_actions.get(ed.eol, self.eol_actions["\n"]).setChecked(True)
        self._update_enc_label()

    def _update_mode_actions(self):
        ed = self.ed
        rich = bool(ed and ed.rich)
        for a in self._format_actions:
            a.setEnabled(ed is not None)
        for w in self._format_widgets:
            w.setEnabled(ed is not None)
        self.a_rich_mode.blockSignals(True)
        self.a_rich_mode.setChecked(rich)
        self.a_rich_mode.blockSignals(False)
        self.mode_label.setText("Rich Text" if rich else "Plain Text")
        if ed is not None:
            self._configure_editor(ed)

    def close_tab(self, index):
        ed = self.tabs.widget(index)
        if ed is None:
            return False
        if not self._confirm_close(ed):
            return False
        self._discard_tab(ed)
        if self.tabs.count() == 0:
            self.new_tab()
        return True

    def _confirm_close(self, ed):
        if not ed.document().isModified():
            return True
        self.tabs.setCurrentWidget(ed)
        box = QMessageBox(QMessageBox.Warning, "Unsaved changes",
                          "Save changes to “%s” before closing?" % ed.display_name,
                          QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, self)
        box.setInformativeText("Your changes will be lost if you don't save them.")
        box.setDefaultButton(QMessageBox.Save)
        r = box.exec_()
        if r == QMessageBox.Save:
            return self.save_tab(ed)
        return r == QMessageBox.Discard

    def _discard_tab(self, ed):
        if ed.path and ed.path in self.watcher.files():
            self.watcher.removePath(ed.path)
        self._remove_recovery(ed)
        i = self.tabs.indexOf(ed)
        if i >= 0:
            self.tabs.removeTab(i)
        ed.deleteLater()

    # ================================================================== open
    def open_dialog(self):
        start = os.path.dirname(self.ed.path) if self.ed and self.ed.path else self.settings.value("last_dir", "", type=str)
        paths, _ = QFileDialog.getOpenFileNames(self, "Open", start, OPEN_FILTER)
        self.open_files(paths)

    def open_files(self, paths):
        for p in paths:
            self.open_path(p)

    def open_path(self, path, quiet=False):
        path = os.path.abspath(path)
        for i, e in enumerate(self.editors()):
            if e.path and os.path.abspath(e.path) == path:
                self.tabs.setCurrentIndex(i)
                return e
        reuse = self.ed if self.ed is not None and self.ed.is_blank_untitled else None
        if not os.path.exists(path):
            if quiet:
                return None
            ed = reuse or self.new_tab(rich=fileio.is_rich_path(path))
            if ed.rich != fileio.is_rich_path(path):
                ed.set_rich(fileio.is_rich_path(path))
            ed.path = path
            self._refresh_tab_title(ed)
            self.statusBar().showMessage("New file: %s" % path, 4000)
            return ed
        ed = reuse or self.new_tab(rich=fileio.is_rich_path(path))
        try:
            info = fileio.load_into(ed, path)
        except fileio.FileError as exc:
            if reuse is None:
                self._discard_tab(ed)
                if self.tabs.count() == 0:
                    self.new_tab()
            QMessageBox.critical(self, "Can't open file", "%s\n\n%s" % (path, exc))
            return None
        self._finish_load(ed, path, info)
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._add_recent(path)
        self.statusBar().showMessage("Opened %s (%s)" % (path, info.encoding), 4000)
        return ed

    def _finish_load(self, ed, path, info):
        if ed.rich != info.rich:
            ed.set_rich(info.rich)
        ed.path, ed.encoding, ed.eol = path, info.encoding, info.eol
        ed.document().setModified(False)
        ed.document().clearUndoRedoStacks()
        ed.moveCursor(ed.textCursor().Start)
        self._remember_mtime(ed)
        if path not in self.watcher.files():
            self.watcher.addPath(path)
        self._configure_editor(ed)
        self._refresh_tab_title(ed)
        self._on_tab_changed(0)

    def _remember_mtime(self, ed):
        try:
            ed.mtime = os.stat(ed.path).st_mtime_ns
        except OSError:
            ed.mtime = None

    def reload(self, ed):
        pos = ed.textCursor().position()
        scroll = ed.verticalScrollBar().value()
        try:
            info = fileio.load_into(ed, ed.path)
        except fileio.FileError as exc:
            QMessageBox.critical(self, "Can't reload", str(exc))
            return
        self._finish_load(ed, ed.path, info)
        c = ed.textCursor()
        c.setPosition(min(pos, ed.document().characterCount() - 1))
        ed.setTextCursor(c)
        ed.verticalScrollBar().setValue(scroll)

    def _file_changed(self, path):
        ed = next((e for e in self.editors() if e.path == path), None)
        if ed is None:
            return
        if os.path.exists(path):
            if path not in self.watcher.files():
                self.watcher.addPath(path)
            try:
                if os.stat(path).st_mtime_ns == ed.mtime:
                    return
            except OSError:
                return
        else:
            self.statusBar().showMessage("“%s” was deleted on disk." % ed.display_name, 6000)
            ed.document().setModified(True)
            return
        if self._prompting:
            return
        if not ed.document().isModified():
            self.reload(ed)
            self.statusBar().showMessage("Reloaded “%s” (changed on disk)." % ed.display_name, 4000)
            return
        self._prompting = True
        try:
            r = QMessageBox.question(self, "File changed on disk",
                                     "“%s” was modified by another program.\nReload it and lose your unsaved changes?" % ed.display_name)
            if r == QMessageBox.Yes:
                self.reload(ed)
            else:
                self._remember_mtime(ed)
        finally:
            self._prompting = False

    # ================================================================== save
    def save_tab(self, ed):
        if not ed.path:
            return self.save_tab_as(ed)
        return self._write(ed, ed.path)

    def save_tab_as(self, ed):
        self.tabs.setCurrentWidget(ed)
        start = ed.path or os.path.join(self.settings.value("last_dir", os.path.expanduser("~"), type=str), ed.display_name)
        filters = list(SAVE_FILTERS)
        if not ed.rich:
            filters.insert(0, filters.pop(filters.index("Text Files (*.txt)")))
        if ed.path:
            ext = fileio.ext_of(ed.path)
            for f, e in SAVE_FILTERS.items():
                if e and e == (".html" if ext == ".htm" else ext):
                    filters.insert(0, filters.pop(filters.index(f)))
                    break
        path, chosen = QFileDialog.getSaveFileName(self, "Save As", start, ";;".join(filters), filters[0])
        if not path:
            return False
        if not fileio.ext_of(path):
            path += SAVE_FILTERS.get(chosen, "") or (".rtf" if ed.rich else ".txt")
        # rich -> plain: formatting would be lost
        if ed.rich and not fileio.is_rich_path(path):
            r = QMessageBox.question(self, "Remove formatting?",
                                     "Saving as “%s” keeps only plain text.\nThe document will become plain text. Continue?"
                                     % os.path.basename(path))
            if r != QMessageBox.Yes:
                return False
        old = ed.path
        if not self._write(ed, path, convert_kind=True):
            return False
        if old and old != path and old in self.watcher.files():
            self.watcher.removePath(old)
        return True

    def _write(self, ed, path, convert_kind=False):
        try:
            fileio.save_from(ed, path, ed.encoding, ed.eol)
        except fileio.FileError as exc:
            QMessageBox.critical(self, "Can't save", "%s\n\n%s" % (path, exc))
            return False
        ed.path = path
        if convert_kind:
            want_rich = fileio.is_rich_path(path)
            if want_rich != ed.rich:
                ed.set_rich(want_rich)
        ed.document().setModified(False)
        self._remember_mtime(ed)
        if path not in self.watcher.files():
            self.watcher.addPath(path)
        self._remove_recovery(ed)
        self._add_recent(path)
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._refresh_tab_title(ed)
        self._on_tab_changed(0)
        self.statusBar().showMessage("Saved %s" % path, 3000)
        return True

    def save_all(self):
        for ed in self.editors():
            if ed.document().isModified() and not self.save_tab(ed):
                break

    # ============================================================== recents
    def _add_recent(self, path):
        recent = [p for p in self.settings.value("recent", [], type=list) if p != path]
        recent.insert(0, path)
        self.settings.setValue("recent", recent[:MAX_RECENT])

    def _rebuild_recent(self):
        self.recent_menu.clear()
        recent = [p for p in self.settings.value("recent", [], type=list) if os.path.exists(p)]
        for p in recent:
            a = self.recent_menu.addAction(os.path.basename(p))
            a.setToolTip(p)
            a.setStatusTip(p)
            a.triggered.connect(lambda _, q=p: self.open_path(q))
        self.recent_menu.setEnabled(bool(recent))
        if recent:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Clear List").triggered.connect(lambda: self.settings.setValue("recent", []))

    # ======================================================= crash recovery
    def _recovery_dir(self):
        base = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or os.path.expanduser("~/.local/share/" + APP_ID)
        d = os.path.join(base, "recovery")
        os.makedirs(d, exist_ok=True)
        return d

    def _recovery_file(self, ed):
        return os.path.join(self._recovery_dir(), "%d-%d.json" % (os.getpid(), ed.uid))

    def _remove_recovery(self, ed):
        try:
            os.remove(self._recovery_file(ed))
        except OSError:
            pass
        ed.last_autosave_rev = -1

    def _autosave(self):
        for ed in self.editors():
            doc = ed.document()
            if not doc.isModified() or doc.revision() == ed.last_autosave_rev:
                continue
            data = {"path": ed.path, "rich": ed.rich, "encoding": ed.encoding, "eol": ed.eol,
                    "name": ed.display_name, "content": ed.toHtml() if ed.rich else ed.toPlainText(),
                    "saved_at": time.time()}
            try:
                tmp = self._recovery_file(ed) + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False)
                os.replace(tmp, self._recovery_file(ed))
                ed.last_autosave_rev = doc.revision()
            except OSError:
                pass

    def _check_recovery(self):
        d = self._recovery_dir()
        found = []
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json"):
                continue
            try:
                pid = int(name.split("-", 1)[0])
            except ValueError:
                continue
            if pid != os.getpid() and _pid_alive(pid):
                continue
            found.append(os.path.join(d, name))
        if not found:
            return
        r = QMessageBox.question(self, "Recover unsaved work",
                                 "The editor didn't close properly last time.\nRestore %d unsaved document%s?"
                                 % (len(found), "" if len(found) == 1 else "s"))
        for f in found:
            try:
                if r == QMessageBox.Yes:
                    with open(f, encoding="utf-8") as fh:
                        data = json.load(fh)
                    ed = self.new_tab(rich=data.get("rich", True))
                    if ed.rich:
                        ed.setHtml(data["content"])
                    else:
                        ed.setPlainText(data["content"])
                    ed.path = data.get("path")
                    ed.encoding = data.get("encoding", "utf-8")
                    ed.eol = data.get("eol", "\n")
                    ed.document().setModified(True)
                    self._refresh_tab_title(ed)
            except (OSError, ValueError, KeyError):
                pass
            finally:
                try:
                    os.remove(f)
                except OSError:
                    pass

    # ============================================================ printing
    def _printable_doc(self):
        """A private copy, so printing never disturbs the live editor layout."""
        return self.ed.document().clone(self) if self.ed else None

    def print_doc(self):
        if not self.ed:
            return
        self._printer = QPrinter(QPrinter.HighResolution)
        dlg = QPrintDialog(self._printer, self)
        if dlg.exec_() == QPrintDialog.Accepted:
            doc = self._printable_doc()
            doc.print_(self._printer)
            doc.deleteLater()

    def print_preview(self):
        if not self.ed:
            return
        self._printer = QPrinter(QPrinter.HighResolution)
        doc = self._printable_doc()
        dlg = QPrintPreviewDialog(self._printer, self)
        dlg.paintRequested.connect(lambda printer: doc.print_(printer))
        dlg.resize(900, 700)
        dlg.exec_()
        dlg.deleteLater()
        doc.deleteLater()

    def export_pdf(self):
        ed = self.ed
        if not ed:
            return
        base = os.path.splitext(ed.path)[0] + ".pdf" if ed.path else os.path.join(os.path.expanduser("~"), ed.display_name + ".pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Export as PDF", base, "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(path)
        doc = self._printable_doc()
        doc.print_(printer)
        doc.deleteLater()
        self.statusBar().showMessage("Exported %s" % path, 4000)

    # ======================================================== edit actions
    def goto_line(self):
        ed = self.ed
        if not ed:
            return
        n, ok = QInputDialog.getInt(self, "Go to Line", "Line number (1 – %d):" % ed.document().blockCount(),
                                    ed.textCursor().blockNumber() + 1, 1, ed.document().blockCount())
        if ok:
            ed.goto_line(n)

    def insert_datetime(self):
        if self.ed:
            self.ed.textCursor().insertText(QDateTime.currentDateTime().toString("yyyy-MM-dd HH:mm"))

    def _transform(self, func, whole=True):
        ed = self.ed
        if ed and not ed.transform(func, whole_if_none=whole):
            self.statusBar().showMessage("Nothing to change" if whole else "Select some text first", 2500)

    def show_stats(self):
        ed = self.ed
        if not ed:
            return
        s = tt.stats(ed.toPlainText())
        sel = tt.stats(ed.selected_text()) if ed.textCursor().hasSelection() else None
        rows = [("Words", s["words"]), ("Characters", s["chars"]), ("Characters (no spaces)", s["chars_no_space"]),
                ("Lines", s["lines"]), ("Paragraphs", s["paragraphs"]), ("Reading time", "%d min" % s["reading_min"])]
        html = "<h3>%s</h3><table cellpadding=3>" % ed.display_name
        for k, v in rows:
            html += "<tr><td>%s</td><td align=right><b>%s</b></td></tr>" % (k, v)
        html += "</table>"
        if sel:
            html += "<p>Selection: %d words, %d characters</p>" % (sel["words"], sel["chars"])
        QMessageBox.information(self, "Document Statistics", html)

    # ======================================================= format actions
    def _merge(self, fmt, whole_doc_ok=False):
        """Apply a character format. Plain documents offer to become rich first;
        font family/size on a plain document just restyles the whole document."""
        ed = self.ed
        if ed is None:
            return
        if not ed.rich:
            if whole_doc_ok:
                self._style_plain_document(ed, fmt)
                return
            if not self._offer_rich(ed):
                self._sync_format()
                return
        c = ed.textCursor()
        if not c.hasSelection():
            # like Word: with no selection, style the word under the cursor too
            w = QTextCursor(c)
            w.select(QTextCursor.WordUnderCursor)
            if w.hasSelection() and w.selectedText().strip():
                w.mergeCharFormat(fmt)
        ed.mergeCurrentCharFormat(fmt)
        ed.setFocus()

    def _offer_rich(self, ed):
        r = QMessageBox.question(
            self, "Switch to rich text?",
            "This is a plain-text document, which can't hold bold, colours, etc.\n"
            "Switch to rich text mode? (Save as .rtf or .html to keep the formatting.)")
        if r != QMessageBox.Yes:
            return False
        modified = ed.document().isModified()
        ed.set_rich(True)
        ed.document().setModified(modified)
        self._update_mode_actions()
        return True

    def _style_plain_document(self, ed, fmt):
        f = QFont(ed.document().defaultFont())
        if fmt.fontFamily():
            f.setFamily(fmt.fontFamily())
        if fmt.fontPointSize() > 0:
            f.setPointSizeF(fmt.fontPointSize())
        doc = ed.document()
        modified = doc.isModified()
        doc.setDefaultFont(f)
        ed.setTabStopDistance(ed.fontMetrics().horizontalAdvance(" ") * 4)
        doc.setModified(modified)
        ed.viewport().update()
        ed._gutter.update()
        self.settings.setValue("plain/font_family", f.family())
        self.settings.setValue("plain/font_size", f.pointSizeF())
        ed.setFocus()

    def set_bold(self, on):
        f = QTextCharFormat(); f.setFontWeight(QFont.Bold if on else QFont.Normal); self._merge(f)

    def set_italic(self, on):
        f = QTextCharFormat(); f.setFontItalic(on); self._merge(f)

    def set_underline(self, on):
        f = QTextCharFormat(); f.setFontUnderline(on); self._merge(f)

    def set_strike(self, on):
        f = QTextCharFormat(); f.setFontStrikeOut(on); self._merge(f)

    def choose_font_color(self):
        c = QColorDialog.getColor(self.font_color, self, "Text colour")
        if c.isValid():
            self.font_color = c
            self.refresh_icons()
            f = QTextCharFormat(); f.setForeground(c); self._merge(f)

    def choose_highlight(self):
        c = QColorDialog.getColor(self.hl_color, self, "Highlight colour")
        if c.isValid():
            self.hl_color = c
            self.refresh_icons()
            f = QTextCharFormat(); f.setBackground(c); self._merge(f)

    def remove_highlight(self):
        from PyQt5.QtGui import QBrush
        f = QTextCharFormat(); f.setBackground(QBrush(Qt.NoBrush)); self._merge(f)

    def apply_font_family(self):
        f = QTextCharFormat(); f.setFontFamily(self.font_combo.currentFont().family()); self._merge(f, whole_doc_ok=True)

    def apply_font_size(self):
        try:
            size = float(self.size_combo.currentText())
        except ValueError:
            return
        if 1 <= size <= 400:
            f = QTextCharFormat(); f.setFontPointSize(size); self._merge(f, whole_doc_ok=True)

    def _sync_format(self):
        ed = self.ed
        if ed is None:
            return
        fmt = ed.currentCharFormat() if ed.rich else type(ed.currentCharFormat())()
        for a, val in ((self.a_bold, fmt.fontWeight() >= QFont.Bold), (self.a_italic, fmt.fontItalic()),
                       (self.a_underline, fmt.fontUnderline()), (self.a_strike, fmt.fontStrikeOut())):
            a.blockSignals(True); a.setChecked(bool(val)); a.blockSignals(False)
        size = fmt.fontPointSize() or ed.document().defaultFont().pointSizeF()
        family = fmt.fontFamily() or ed.document().defaultFont().family()
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentFont(QFont(family))
        self.font_combo.blockSignals(False)
        if not self.size_combo.lineEdit().hasFocus():
            self.size_combo.blockSignals(True)
            self.size_combo.setEditText(("%g" % size) if size > 0 else "")
            self.size_combo.blockSignals(False)

    def toggle_rich_mode(self, on):
        ed = self.ed
        if not ed or on == ed.rich:
            return
        if not on:
            r = QMessageBox.question(self, "Switch to plain text?",
                                     "All formatting (fonts, colours, lists…) will be removed. Continue?")
            if r != QMessageBox.Yes:
                self._update_mode_actions()
                return
        modified = ed.document().isModified()
        ed.set_rich(on)
        ed.document().setModified(modified or True)
        self._update_mode_actions()
        self._update_preview()

    # ================================================== encoding / line end
    def set_encoding(self, code):
        ed = self.ed
        if ed:
            ed.encoding = code
            ed.document().setModified(True)
            self._update_enc_label()

    def set_eol(self, code):
        ed = self.ed
        if ed:
            ed.eol = code
            ed.document().setModified(True)
            self._update_enc_label()

    def reopen_with_encoding(self, code):
        ed = self.ed
        if not ed or not ed.path or not os.path.exists(ed.path):
            self.statusBar().showMessage("Save the file first, then reopen it with another encoding.", 4000)
            return
        if ed.document().isModified() and QMessageBox.question(
                self, "Reopen", "Discard unsaved changes and reopen as %s?" % code) != QMessageBox.Yes:
            return
        try:
            with open(ed.path, "rb") as fh:
                data = fh.read()
            text = data.decode(code, errors="replace")
        except (OSError, LookupError) as exc:
            QMessageBox.critical(self, "Reopen", str(exc))
            return
        ed.setPlainText(tt.normalize_eol(text))
        ed.encoding = code
        ed.document().setModified(False)
        ed.document().clearUndoRedoStacks()
        self._on_tab_changed(0)

    def _update_enc_label(self):
        ed = self.ed
        if ed:
            self.enc_label.setText("%s · %s" % (ed.encoding.upper().replace("-SIG", " BOM"),
                                                {"\n": "LF", "\r\n": "CRLF", "\r": "CR"}[ed.eol]))

    # ===================================================== status / preview
    def _on_text_changed(self):
        if self.sender() is not self.ed:
            return
        self._stats_timer.start()
        if self.preview_dock.isVisible():
            self._preview_timer.start()
        if self.find_bar.isVisible():
            self.find_bar._timer.start()

    def _on_cursor_moved(self):
        ed = self.ed
        if ed is None or (self.sender() is not None and isinstance(self.sender(), EditorWidget) and self.sender() is not ed):
            return
        c = ed.textCursor()
        text = "Ln %d, Col %d" % (c.blockNumber() + 1, c.positionInBlock() + 1)
        if c.hasSelection():
            text += "  (%d selected)" % (c.selectionEnd() - c.selectionStart())
        self.pos_label.setText(text)
        self._stats_timer.start()

    def _update_stats(self):
        ed = self.ed
        if ed is None:
            self.stats_label.setText("")
            return
        s = tt.stats(ed.toPlainText())
        label = "%d words · %d chars" % (s["words"], s["chars"])
        if s["reading_min"]:
            label += " · ~%d min" % s["reading_min"]
        if ed.textCursor().hasSelection():
            sel = tt.stats(ed.selected_text())
            label = "Selection: %d words, %d chars   |   %s" % (sel["words"], sel["chars"], label)
        self.stats_label.setText(label)

    def _toggle_preview(self, on):
        self.preview_dock.setVisible(on)

    def _preview_visibility(self, visible):
        self.a_preview.blockSignals(True)
        self.a_preview.setChecked(visible)
        self.a_preview.blockSignals(False)
        if visible:
            self._update_preview()

    def _update_preview(self):
        ed = self.ed
        if ed is None or not self.preview_dock.isVisible():
            return
        bar = self.preview.verticalScrollBar().value()
        if ed.rich:
            self.preview.setHtml(ed.toHtml())
        elif hasattr(self.preview, "setMarkdown"):
            self.preview.setMarkdown(ed.toPlainText())
        else:
            self.preview.setPlainText(ed.toPlainText())
        self.preview.verticalScrollBar().setValue(bar)

    # ============================================================ view / misc
    def change_zoom(self, step):
        if step == 0:
            delta, self.zoom = -self.zoom, 0
        else:
            if not -6 <= self.zoom + step <= 40:
                return
            delta = step
            self.zoom += step
        for ed in self.editors():
            if delta > 0:
                ed.zoomIn(delta)
            elif delta < 0:
                ed.zoomOut(-delta)
        self.zoom_label.setText("" if self.zoom == 0 else "Zoom %+d" % self.zoom)

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def show_shortcuts(self):
        rows = [
            ("Ctrl+N / Ctrl+O / Ctrl+S", "New / Open / Save"), ("Ctrl+Shift+S", "Save As"), ("Ctrl+W", "Close tab"),
            ("Ctrl+PgUp / PgDn", "Previous / next tab"), ("Ctrl+F / Ctrl+H", "Find / Replace"),
            ("F3 / Shift+F3", "Next / previous match"), ("Ctrl+Alt+G", "Go to line"),
            ("Ctrl+D", "Duplicate line"), ("Ctrl+Shift+K", "Delete line"), ("Alt+Up / Alt+Down", "Move line"),
            ("Tab / Shift+Tab", "Indent / unindent"), ("Ctrl+B / I / U", "Bold / Italic / Underline"),
            ("Ctrl+L / E / R", "Align left / center / right"),
            ("Ctrl+Shift+L / R / A", "Direction LTR / RTL / Auto"),
            ("Ctrl+= / Ctrl+- / Ctrl+0", "Zoom in / out / reset"), ("F4", "Preview panel"),
            ("F5", "Insert date & time"), ("F11", "Full screen"),
        ]
        html = "<table cellpadding=4>" + "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % r for r in rows) + "</table>"
        QMessageBox.information(self, "Keyboard Shortcuts", html)

    def show_about(self):
        box = QMessageBox(self)
        box.setWindowTitle("About " + APP_NAME)
        box.setTextFormat(Qt.RichText)
        box.setText("<h2>%s</h2><p>Version %s</p>"
                    "<p>A fast, tabbed rich/plain text editor with first-class Arabic support:<br>"
                    "automatic RTL/LTR, tashkeel-aware search, legacy encoding detection, real RTF files, "
                    "crash recovery and PDF export.</p>"
                    "<p>Developed by the Helwan Linux team.<br><a href='%s'>%s</a></p>" % (APP_NAME, VERSION, HOMEPAGE, HOMEPAGE))
        pm = QPixmap(os.path.join(BASE_DIR, "assets", "images", "splash_screen.png"))
        if not pm.isNull():
            box.setIconPixmap(pm.scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        box.exec_()

    # =========================================================== drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.open_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    # ================================================================= close
    def closeEvent(self, event):
        editors = self.editors()
        for ed in editors:
            if not self._confirm_close(ed):
                event.ignore()
                return
        self.settings.setValue("session/files", [e.path for e in editors if e.path])
        self.settings.setValue("session/active", self.ed.path if self.ed and self.ed.path else "")
        self.settings.setValue("window/geometry", self.saveGeometry())
        for ed in editors:
            self._remove_recovery(ed)
        event.accept()
