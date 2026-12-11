"""The editor widget: QTextEdit + line-number gutter + code-style editing helpers."""
import itertools

from PyQt5.QtCore import QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QPainter, QTextCharFormat,
                         QTextCursor, QTextFormat, QTextListFormat)
from PyQt5.QtWidgets import QTextEdit, QWidget

_counter = itertools.count(1)
INDENT = "    "


class _Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class EditorWidget(QTextEdit):
    filesDropped = pyqtSignal(list)

    def __init__(self, rich=True, parent=None):
        super().__init__(parent)
        self.uid = next(_counter)
        self.path = None
        self.untitled_no = self.uid
        self.encoding = "utf-8"
        self.eol = "\n"
        self.mtime = None
        self.last_autosave_rev = -1
        self.show_line_numbers = False
        self.highlight_line = True
        self._matches = []
        self._rich = rich
        self._gutter = _Gutter(self)
        self.setAcceptRichText(rich)
        self.setFrameShape(QTextEdit.NoFrame)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        # Auto direction: Arabic paragraphs flow right-to-left, English left-to-right.
        opt = self.document().defaultTextOption()
        opt.setTextDirection(Qt.LayoutDirectionAuto)
        self.document().setDefaultTextOption(opt)
        self.apply_default_font()
        self.document().blockCountChanged.connect(self._update_gutter_width)
        self.verticalScrollBar().valueChanged.connect(lambda _: self._gutter.update())
        self.textChanged.connect(self._gutter.update)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._update_gutter_width()

    # ------------------------------------------------------------- mode
    @property
    def rich(self):
        return self._rich

    def set_rich(self, rich: bool):
        if rich == self._rich:
            return
        self._rich = rich
        if not rich:
            text = self.toPlainText()
            self.setAcceptRichText(False)
            self.setPlainText(text)
        else:
            self.setAcceptRichText(True)
        self.apply_default_font()
        self.refresh_selections()

    def apply_default_font(self):
        if self._rich:
            f = QFont(QFontDatabase.systemFont(QFontDatabase.GeneralFont))
            f.setPointSizeF(max(f.pointSizeF(), 12))
        else:
            f = QFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
            f.setPointSizeF(max(f.pointSizeF(), 11))
        doc = self.document()
        modified = doc.isModified()
        doc.setDefaultFont(f)
        doc.setDocumentMargin(14 if self._rich else 8)
        doc.setModified(modified)   # style changes are not user edits
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)

    def set_word_wrap(self, on: bool):
        self.setLineWrapMode(QTextEdit.WidgetWidth if on else QTextEdit.NoWrap)

    @property
    def display_name(self):
        import os
        return os.path.basename(self.path) if self.path else "Untitled-%d" % self.untitled_no

    @property
    def is_blank_untitled(self):
        return self.path is None and not self.document().isModified() and self.document().isEmpty()

    # ----------------------------------------------------------- gutter
    def gutter_width(self):
        if not self.show_line_numbers:
            return 0
        digits = max(3, len(str(self.document().blockCount())))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def set_line_numbers(self, on: bool):
        self.show_line_numbers = on
        self._gutter.setVisible(on)
        self._update_gutter_width()

    def _update_gutter_width(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self._place_gutter()

    def _place_gutter(self):
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_gutter()

    def paint_gutter(self, event):
        p = QPainter(self._gutter)
        pal = self.palette()
        bg = pal.color(pal.Window)
        p.fillRect(event.rect(), bg)
        fg = pal.color(pal.Text)
        fg.setAlpha(110)
        p.setPen(pal.color(pal.Mid))
        p.drawLine(self._gutter.width() - 1, 0, self._gutter.width() - 1, self._gutter.height())
        fm = self.fontMetrics()
        doc_layout = self.document().documentLayout()
        scroll = self.verticalScrollBar().value()
        current = self.textCursor().blockNumber()
        block = self.cursorForPosition(QPoint(0, 0)).block()
        height = self._gutter.height()
        while block.isValid():
            if block.isVisible():
                rect = doc_layout.blockBoundingRect(block)
                y = rect.top() - scroll
                if y > height:
                    break
                line_h = fm.height()
                lay = block.layout()
                if lay is not None and lay.lineCount():
                    line_h = lay.lineAt(0).height()
                if y + rect.height() >= 0:
                    is_cur = block.blockNumber() == current
                    p.setPen(pal.color(pal.Text) if is_cur else fg)
                    f = p.font(); f.setBold(is_cur); p.setFont(f)
                    p.drawText(QRect(0, int(y), self._gutter.width() - 7, int(line_h)),
                               Qt.AlignRight | Qt.AlignVCenter, str(block.blockNumber() + 1))
            block = block.next()

    # --------------------------------------------- selections / highlight
    def _on_cursor_moved(self):
        self.refresh_selections()
        self._gutter.update()

    def set_matches(self, ranges):
        self._matches = ranges
        self.refresh_selections()

    def refresh_selections(self):
        sels = []
        if self.highlight_line and not self._rich and not self.textCursor().hasSelection():
            s = QTextEdit.ExtraSelection()
            c = self.palette().color(self.palette().Highlight)
            c.setAlpha(28)
            s.format.setBackground(c)
            s.format.setProperty(QTextFormat.FullWidthSelection, True)
            s.cursor = self.textCursor()
            s.cursor.clearSelection()
            sels.append(s)
        if self._matches:
            col = QColor("#f5c542")
            col.setAlpha(120)
            for start, end in self._matches[:3000]:
                s = QTextEdit.ExtraSelection()
                s.format.setBackground(col)
                c = QTextCursor(self.document())
                c.setPosition(start)
                c.setPosition(end, QTextCursor.KeepAnchor)
                s.cursor = c
                sels.append(s)
        self.setExtraSelections(sels)

    # ----------------------------------------------------- key handling
    def keyPressEvent(self, e):
        key, mods = e.key(), e.modifiers()
        plain_mods = mods & ~Qt.KeypadModifier
        if key in (Qt.Key_Tab, Qt.Key_Backtab) and plain_mods in (Qt.NoModifier, Qt.ShiftModifier):
            back = key == Qt.Key_Backtab or plain_mods == Qt.ShiftModifier
            c = self.textCursor()
            multi = c.hasSelection() and c.document().findBlock(c.selectionStart()) != c.document().findBlock(c.selectionEnd())
            in_list = c.currentList() is not None
            if back or multi or in_list:
                self.change_indent(-1 if back else 1)
                return
            if not self._rich:
                col = c.positionInBlock()
                c.insertText(" " * (len(INDENT) - col % len(INDENT)))
                return
        if key in (Qt.Key_Return, Qt.Key_Enter) and not self._rich and plain_mods == Qt.NoModifier:
            c = self.textCursor()
            line = c.block().text()
            lead = line[:len(line) - len(line.lstrip(" \t"))]
            c.beginEditBlock()
            c.insertText("\n" + lead[:c.positionInBlock()])
            c.endEditBlock()
            self.setTextCursor(c)
            self.ensureCursorVisible()
            return
        super().keyPressEvent(e)

    def canInsertFromMimeData(self, source):
        if source.hasUrls() and all(u.isLocalFile() for u in source.urls()):
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if source.hasUrls() and all(u.isLocalFile() for u in source.urls()):
            self.filesDropped.emit([u.toLocalFile() for u in source.urls()])
            return
        if not self._rich and source.hasText():
            self.textCursor().insertText(source.text().replace("\r\n", "\n"))
            return
        super().insertFromMimeData(source)

    # --------------------------------------------------------- helpers
    def _blocks_in_selection(self):
        c = self.textCursor()
        doc = self.document()
        start, end = c.selectionStart(), c.selectionEnd()
        first = doc.findBlock(start)
        last = doc.findBlock(end)
        if end > start and end == last.position():
            last = last.previous()
        b = first
        while b.isValid() and b.blockNumber() <= last.blockNumber():
            yield b
            b = b.next()

    def goto_line(self, line: int):
        block = self.document().findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            block = self.document().lastBlock()
        c = QTextCursor(block)
        self.setTextCursor(c)
        vb = self.verticalScrollBar()
        vb.setValue(vb.value() + self.cursorRect().center().y() - self.viewport().height() // 2)

    def selected_text(self):
        return self.textCursor().selectedText().replace(" ", "\n").replace(" ", "\n")

    def transform(self, func, whole_if_none=True):
        """Replace selection (or whole document) by func(text). One undo step."""
        c = self.textCursor()
        if not c.hasSelection():
            if not whole_if_none:
                return False
            c.select(QTextCursor.Document)
        text = c.selectedText().replace(" ", "\n").replace(" ", "\n")
        new = func(text)
        if new == text:
            return False
        c.beginEditBlock()
        c.insertText(new)
        c.endEditBlock()
        return True

    # ------------------------------------------------------- line tools
    def duplicate_line(self):
        c = self.textCursor()
        c.beginEditBlock()
        if c.hasSelection():
            text = c.selectedText()
            end = c.selectionEnd()
            c.setPosition(end)
            c.insertText(text)
        else:
            block = c.block()
            c.movePosition(QTextCursor.EndOfBlock)
            c.insertText("\n" + block.text())
        c.endEditBlock()
        self.setTextCursor(c)

    def delete_line(self):
        c = self.textCursor()
        blocks = list(self._blocks_in_selection())
        c.beginEditBlock()
        c.setPosition(blocks[0].position())
        last = blocks[-1]
        end = last.position() + last.length() - 1
        if last.next().isValid():
            end += 1
            c.setPosition(end, QTextCursor.KeepAnchor)
        elif blocks[0].previous().isValid():
            c.setPosition(blocks[0].position() - 1)
            c.setPosition(end, QTextCursor.KeepAnchor)
        else:
            c.setPosition(end, QTextCursor.KeepAnchor)
        c.removeSelectedText()
        c.endEditBlock()
        self.setTextCursor(c)

    def move_lines(self, direction: int):
        blocks = list(self._blocks_in_selection())
        first, last = blocks[0], blocks[-1]
        neighbour = first.previous() if direction < 0 else last.next()
        if not neighbour.isValid():
            return
        doc = self.document()
        a = first.position()
        b = last.position() + last.length() - 1
        text = doc.toPlainText()[a:b]
        c = QTextCursor(doc)
        c.beginEditBlock()
        ntext = neighbour.text()
        if direction < 0:
            c.setPosition(neighbour.position())
            c.setPosition(b, QTextCursor.KeepAnchor)
            c.insertText(text + "\n" + ntext)
            new_start = neighbour.position()
        else:
            c.setPosition(a)
            c.setPosition(neighbour.position() + len(ntext), QTextCursor.KeepAnchor)
            c.insertText(ntext + "\n" + text)
            new_start = a + len(ntext) + 1
        c.endEditBlock()
        sel = QTextCursor(doc)
        sel.setPosition(new_start)
        if len(blocks) > 1 or self.textCursor().hasSelection():
            sel.setPosition(new_start + len(text), QTextCursor.KeepAnchor)
        self.setTextCursor(sel)

    def join_lines(self):
        def f(t):
            return " ".join(part.strip() for part in t.split("\n") if part.strip())
        c = self.textCursor()
        if not c.hasSelection():
            # join current line with the next one
            blk = c.block()
            if not blk.next().isValid():
                return
            c.beginEditBlock()
            c.setPosition(blk.position() + len(blk.text()))
            c.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor)
            c.insertText(" ")
            c.endEditBlock()
            return
        self.transform(f, whole_if_none=False)

    def change_indent(self, delta: int):
        c = self.textCursor()
        blocks = list(self._blocks_in_selection())
        c.beginEditBlock()
        for b in blocks:
            bc = QTextCursor(b)
            if self._rich:
                bf = bc.blockFormat()
                bf.setIndent(max(0, bf.indent() + delta))
                bc.setBlockFormat(bf)
            elif delta > 0:
                bc.insertText(INDENT)
            else:
                text = b.text()
                n = 0
                while n < len(INDENT) and n < len(text) and text[n] == " ":
                    n += 1
                if n == 0 and text.startswith("\t"):
                    n = 1
                bc.setPosition(b.position() + n, QTextCursor.KeepAnchor)
                bc.removeSelectedText()
        c.endEditBlock()

    # -------------------------------------------------------- direction
    def set_direction(self, mode: str):
        """mode: 'ltr', 'rtl' or 'auto' for every paragraph in the selection."""
        c = self.textCursor()
        c.beginEditBlock()
        for b in self._blocks_in_selection():
            bc = QTextCursor(b)
            bf = bc.blockFormat()
            bf.clearProperty(QTextFormat.LayoutDirection)
            bf.clearProperty(QTextFormat.BlockAlignment)
            if mode == "ltr":
                bf.setLayoutDirection(Qt.LeftToRight)
                bf.setAlignment(Qt.AlignLeft | Qt.AlignAbsolute)
            elif mode == "rtl":
                bf.setLayoutDirection(Qt.RightToLeft)
                bf.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
            bc.setBlockFormat(bf)
        c.endEditBlock()

    def set_alignment_abs(self, alignment):
        """Alignment that really means left/right even in RTL paragraphs."""
        c = self.textCursor()
        c.beginEditBlock()
        for b in self._blocks_in_selection():
            bc = QTextCursor(b)
            bf = bc.blockFormat()
            bf.setAlignment(alignment | Qt.AlignAbsolute if alignment in (Qt.AlignLeft, Qt.AlignRight) else alignment)
            bc.setBlockFormat(bf)
        c.endEditBlock()

    def toggle_list(self, style):
        c = self.textCursor()
        c.beginEditBlock()
        cur = c.currentList()
        if cur is not None and cur.format().style() == style:
            for b in list(self._blocks_in_selection()):
                lst = b.textList()
                if lst:
                    lst.remove(b)
                    bc = QTextCursor(b)
                    bf = bc.blockFormat()
                    bf.setIndent(0)
                    bc.setBlockFormat(bf)
        else:
            fmt = QTextListFormat()
            fmt.setStyle(style)
            fmt.setIndent(1)
            c.createList(fmt)
        c.endEditBlock()

    def clear_formatting(self):
        c = self.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.Document)
        c.beginEditBlock()
        c.setCharFormat(QTextCharFormat())
        c.endEditBlock()
