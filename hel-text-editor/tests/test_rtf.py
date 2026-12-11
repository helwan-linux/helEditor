import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QTextBlockFormat, QTextCursor, QTextDocument, QColor, QTextCharFormat
from PyQt5.QtWidgets import QApplication

from src.rtf import document_to_rtf, rtf_to_document, is_rtf

app = QApplication.instance() or QApplication([])


def build():
    doc = QTextDocument()
    c = QTextCursor(doc)
    f = QTextCharFormat(); f.setFontWeight(QFont.Bold); f.setForeground(QColor("#ff0000"))
    c.insertText("Hello {world} \\ ", f)
    c.insertText("plain ", QTextCharFormat())
    i = QTextCharFormat(); i.setFontItalic(True); i.setFontUnderline(True); i.setFontPointSize(20)
    c.insertText("italic", i)
    bf = QTextBlockFormat(); bf.setLayoutDirection(Qt.RightToLeft); bf.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
    c.insertBlock(bf)
    c.insertText("مرحباً بالعالم 😀 ١٢٣", QTextCharFormat())
    bf2 = QTextBlockFormat(); bf2.setAlignment(Qt.AlignHCenter)
    c.insertBlock(bf2)
    c.insertText("centered\tTab", QTextCharFormat())
    return doc


def test_roundtrip_text_and_format():
    doc = build()
    rtf = document_to_rtf(doc)
    assert is_rtf(rtf)
    assert rtf.isascii()
    out = QTextDocument()
    rtf_to_document(rtf, out)
    assert out.toPlainText() == doc.toPlainText()
    b0, b1, b2 = out.firstBlock(), out.firstBlock().next(), out.firstBlock().next().next()
    assert b1.blockFormat().layoutDirection() == Qt.RightToLeft
    assert b1.blockFormat().alignment() & Qt.AlignRight
    assert b2.blockFormat().alignment() & Qt.AlignHCenter
    frags = []
    it = b0.begin()
    while not it.atEnd():
        frags.append(it.fragment()); it += 1
    assert frags[0].charFormat().fontWeight() == QFont.Bold
    assert frags[0].charFormat().foreground().color().name() == "#ff0000"
    last = frags[-1].charFormat()
    assert last.fontItalic() and last.fontUnderline() and last.fontPointSize() == 20


def test_reads_foreign_rtf_with_hex_escapes():
    rtf = r"{\rtf1\ansi\ansicpg1256\deff0{\fonttbl{\f0 Arial;}}\pard \'e3\'d1\'cd\'c8\'c7\par second\par}"
    doc = QTextDocument()
    rtf_to_document(rtf, doc)
    assert doc.toPlainText() == "مرحبا\nsecond"
