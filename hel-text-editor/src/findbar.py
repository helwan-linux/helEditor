"""Inline find & replace bar (regex, case, whole word, Arabic-smart)."""
import re

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QToolButton, QVBoxLayout, QWidget)

from . import text_tools as tt

MAX_COUNT = 100000


class FindBar(QWidget):
    closed = pyqtSignal()
    message = pyqtSignal(str)

    def __init__(self, get_editor, parent=None):
        super().__init__(parent)
        self.get_editor = get_editor
        self._matches = []
        self._pattern = None

        self.find_edit = QLineEdit(placeholderText="Find…")
        self.find_edit.setClearButtonEnabled(True)
        self.replace_edit = QLineEdit(placeholderText="Replace with…")
        self.replace_edit.setClearButtonEnabled(True)
        self.case_cb = QCheckBox("Aa")
        self.case_cb.setToolTip("Match case")
        self.word_cb = QCheckBox("Word")
        self.word_cb.setToolTip("Whole words only")
        self.regex_cb = QCheckBox(".*")
        self.regex_cb.setToolTip("Regular expression (use \\1 in the replacement)")
        self.arabic_cb = QCheckBox("عربي")
        self.arabic_cb.setToolTip("Arabic-smart: ignore tashkeel/tatweel and treat أ إ آ ا and ى ي alike")
        self.count_label = QLabel("")
        self.count_label.setMinimumWidth(90)
        prev_btn = QToolButton(text="▲")
        prev_btn.setToolTip("Previous (Shift+F3)")
        next_btn = QToolButton(text="▼")
        next_btn.setToolTip("Next (F3)")
        self.replace_btn = QPushButton("Replace")
        self.replace_all_btn = QPushButton("Replace All")
        close_btn = QToolButton(text="✕")
        close_btn.setToolTip("Close (Esc)")
        close_btn.setAutoRaise(True)

        row1 = QHBoxLayout()
        for w in (self.find_edit, self.case_cb, self.word_cb, self.regex_cb, self.arabic_cb,
                  prev_btn, next_btn, self.count_label, close_btn):
            row1.addWidget(w)
        row1.setStretch(0, 1)
        row2 = QHBoxLayout()
        row2.addWidget(self.replace_edit, 1)
        row2.addWidget(self.replace_btn)
        row2.addWidget(self.replace_all_btn)
        self.replace_row = QWidget()
        self.replace_row.setLayout(row2)
        row2.setContentsMargins(0, 0, 0, 0)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(4)
        lay.addLayout(row1)
        lay.addWidget(self.replace_row)

        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self.refresh)
        self.find_edit.textChanged.connect(lambda: self._timer.start())
        for cb in (self.case_cb, self.word_cb, self.regex_cb, self.arabic_cb):
            cb.toggled.connect(lambda: self._timer.start())
        self.find_edit.returnPressed.connect(self.find_next)
        self.replace_edit.returnPressed.connect(self.replace_current)
        next_btn.clicked.connect(self.find_next)
        prev_btn.clicked.connect(self.find_prev)
        self.replace_btn.clicked.connect(self.replace_current)
        self.replace_all_btn.clicked.connect(self.replace_all)
        close_btn.clicked.connect(self.close_bar)
        self.hide()

    # ------------------------------------------------------------ UI
    def open_bar(self, replace=False):
        self.replace_row.setVisible(replace)
        self.show()
        ed = self.get_editor()
        if ed is not None:
            sel = ed.selected_text()
            if sel and "\n" not in sel and len(sel) < 200:
                self.find_edit.setText(sel)
        self.find_edit.setFocus()
        self.find_edit.selectAll()
        self.refresh()

    def close_bar(self):
        ed = self.get_editor()
        if ed is not None:
            ed.set_matches([])
            ed.setFocus()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_bar()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------- matching
    def _compile(self):
        needle = self.find_edit.text()
        if not needle:
            return None
        flags = re.MULTILINE
        if not self.case_cb.isChecked():
            flags |= re.IGNORECASE
        try:
            if self.regex_cb.isChecked():
                pat = needle
            elif self.arabic_cb.isChecked():
                pat = tt.arabic_smart_pattern(needle)
            else:
                pat = re.escape(needle)
            if self.word_cb.isChecked():
                pat = r"(?<!\w)(?:%s)(?!\w)" % pat
            rx = re.compile(pat, flags)
        except re.error as exc:
            self.count_label.setText("bad regex")
            self.count_label.setToolTip(str(exc))
            self.find_edit.setStyleSheet("QLineEdit { background: #6b2a2a; color: white; }")
            return False
        self.find_edit.setStyleSheet("")
        self.count_label.setToolTip("")
        return rx

    def refresh(self):
        ed = self.get_editor()
        self._matches = []
        if ed is None or not self.isVisible():
            return
        rx = self._compile()
        self._pattern = rx or None
        if not rx:
            ed.set_matches([])
            if rx is None:
                self.count_label.setText("")
                self.find_edit.setStyleSheet("")
            return
        text = ed.toPlainText()
        for m in rx.finditer(text):
            if m.end() > m.start():
                self._matches.append((m.start(), m.end()))
                if len(self._matches) >= MAX_COUNT:
                    break
        n = len(self._matches)
        self.count_label.setText("No results" if n == 0 else ("%d match%s" % (n, "" if n == 1 else "es")))
        ed.set_matches(self._matches)

    def _select(self, ed, start, end):
        c = QTextCursor(ed.document())
        c.setPosition(start)
        c.setPosition(end, QTextCursor.KeepAnchor)
        ed.setTextCursor(c)
        ed.ensureCursorVisible()

    def find_next(self, backwards=False):
        ed = self.get_editor()
        if ed is None:
            return
        if not self.isVisible():
            self.open_bar()
            return
        self.refresh()
        if not self._matches:
            return
        c = ed.textCursor()
        pos_after, pos_before = c.selectionEnd(), c.selectionStart()
        if backwards:
            cand = [m for m in self._matches if m[1] <= pos_before]
            target = cand[-1] if cand else self._matches[-1]
            wrapped = not cand
        else:
            cand = [m for m in self._matches if m[0] >= pos_after]
            target = cand[0] if cand else self._matches[0]
            wrapped = not cand
        self._select(ed, *target)
        idx = self._matches.index(target) + 1
        self.count_label.setText("%d of %d" % (idx, len(self._matches)))
        if wrapped:
            self.message.emit("Search wrapped around")

    def find_prev(self):
        self.find_next(backwards=True)

    def _replacement(self, m):
        repl = self.replace_edit.text()
        if self.regex_cb.isChecked():
            return m.expand(repl)
        return repl

    def replace_current(self):
        ed = self.get_editor()
        if ed is None:
            return
        self.refresh()
        if not self._pattern:
            return
        c = ed.textCursor()
        if c.hasSelection():
            text = ed.toPlainText()
            m = self._pattern.fullmatch(text, c.selectionStart(), c.selectionEnd())
            if m is None:
                # fullmatch with lookbehinds/anchors may differ; fall back to search at start
                m = self._pattern.match(text, c.selectionStart())
                if m is None or m.end() != c.selectionEnd():
                    m = None
            if m is not None:
                try:
                    new = self._replacement(m)
                except (re.error, IndexError) as exc:
                    self.message.emit("Bad replacement: %s" % exc)
                    return
                c.insertText(new)
                ed.setTextCursor(c)
        self.find_next()

    def replace_all(self):
        ed = self.get_editor()
        if ed is None:
            return
        rx = self._compile()
        if not rx:
            return
        text = ed.toPlainText()
        matches = [m for m in rx.finditer(text) if m.end() > m.start()]
        if not matches:
            self.message.emit("Nothing to replace")
            return
        try:
            repls = [self._replacement(m) for m in matches]
        except (re.error, IndexError) as exc:
            self.message.emit("Bad replacement: %s" % exc)
            return
        c = QTextCursor(ed.document())
        c.beginEditBlock()
        for m, new in zip(reversed(matches), reversed(repls)):
            c.setPosition(m.start())
            c.setPosition(m.end(), QTextCursor.KeepAnchor)
            c.insertText(new)
        c.endEditBlock()
        self.message.emit("Replaced %d occurrence%s" % (len(matches), "" if len(matches) == 1 else "s"))
        self.refresh()
