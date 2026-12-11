import json
import os

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import QMessageBox

from src import fileio, text_tools as tt


def typed(ed, text):
    """Simulate the user typing (setPlainText alone resets the modified flag)."""
    ed.setPlainText(text)
    ed.document().setModified(True)


def write(path, data):
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode) as f:
        f.write(data)
    return str(path)


# ------------------------------------------------------------- files
def test_cp1256_roundtrip(win, tmp_path):
    p = write(tmp_path / "a.txt", "مرحبا يا عالم\nسطر ثاني\n".encode("cp1256"))
    ed = win.open_path(p)
    assert ed.encoding == "cp1256"
    assert ed.toPlainText().startswith("مرحبا يا عالم")
    ed.textCursor().insertText("x")
    assert win.save_tab(ed)
    assert open(p, "rb").read().decode("cp1256").startswith("xمرحبا")


def test_crlf_preserved(win, tmp_path):
    p = write(tmp_path / "w.txt", b"one\r\ntwo\r\n")
    ed = win.open_path(p)
    assert ed.eol == "\r\n" and "\r" not in ed.toPlainText()
    ed.textCursor().insertText("z")
    win.save_tab(ed)
    assert open(p, "rb").read() == b"zone\r\ntwo\r\n"


def test_binary_rejected(win, tmp_path):
    p = write(tmp_path / "b.bin", b"\x00\x01\x02" * 100)
    before = win.tabs.count()
    assert win.open_path(p) is None
    assert win.tabs.count() == before


def test_open_same_file_twice_reuses_tab(win, tmp_path):
    p = write(tmp_path / "s.txt", "hi")
    a = win.open_path(p)
    b = win.open_path(p)
    assert a is b


def test_blank_untitled_reused(win, tmp_path):
    p = write(tmp_path / "s.txt", "hi")
    n = win.tabs.count()
    win.open_path(p)
    assert win.tabs.count() == n


def test_rtf_roundtrip_through_editor(win, tmp_path):
    ed = win.new_tab(rich=True)
    ed.setPlainText("hello مرحبا")
    c = ed.textCursor(); c.select(QTextCursor.Document); ed.setTextCursor(c)
    win.set_bold(True)
    p = str(tmp_path / "doc.rtf")
    assert win._write(ed, p, convert_kind=True)
    assert open(p).read().startswith("{\\rtf1")
    ed2 = win.open_path(p)
    assert ed2.rich and ed2.toPlainText() == "hello مرحبا"
    assert ed2.document().begin().begin().fragment().charFormat().fontWeight() >= 75


def test_legacy_html_in_rtf_opens(win, tmp_path):
    p = write(tmp_path / "old.rtf", "<!DOCTYPE HTML><html><body><p><b>Old</b> file</p></body></html>")
    ed = win.open_path(p)
    assert ed.rich and ed.toPlainText().strip() == "Old file"


def test_save_rich_as_txt_converts_to_plain(win, tmp_path, monkeypatch):
    ed = win.new_tab(rich=True)
    ed.setPlainText("plain me")
    from PyQt5.QtWidgets import QFileDialog
    p = str(tmp_path / "x.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (p, "")))
    assert win.save_tab_as(ed)
    assert not ed.rich and open(p).read() == "plain me"


def test_atomic_write_keeps_mode(tmp_path):
    p = tmp_path / "m.txt"
    p.write_text("a"); os.chmod(p, 0o640)
    fileio.write_atomic(str(p), b"b")
    assert p.read_text() == "b" and (os.stat(p).st_mode & 0o777) == 0o640
    assert not [f for f in os.listdir(tmp_path) if f.startswith(".hel-")]


def test_save_unencodable_reports_error(win, tmp_path):
    p = write(tmp_path / "e.txt", "abc")
    ed = win.open_path(p)
    ed.encoding = "cp1252"
    typed(ed, "مرحبا")
    assert win.save_tab(ed) is False
    assert open(p).read() == "abc"       # original untouched


# ---------------------------------------------------- dirty / closing
def test_close_dirty_tab_discard_and_cancel(win):
    ed = win.new_tab()
    typed(ed, "data")
    n = win.tabs.count()
    win.exec_result = QMessageBox.Cancel
    assert win.close_tab(win.tabs.indexOf(ed)) is False and win.tabs.count() == n
    win.exec_result = QMessageBox.Discard
    assert win.close_tab(win.tabs.indexOf(ed)) is True and win.tabs.count() == n - 1


def test_close_last_tab_leaves_fresh_one(win):
    for e in win.editors():
        e.document().setModified(False)
    for _ in range(win.tabs.count()):
        win.close_tab(0)
    assert win.tabs.count() == 1 and win.ed.is_blank_untitled


def test_dirty_marker(win):
    ed = win.ed
    typed(ed, "x")
    assert win.tabs.tabText(win.tabs.indexOf(ed)).startswith("●")


def test_external_change_reload(win, tmp_path):
    p = write(tmp_path / "r.txt", "v1")
    ed = win.open_path(p)
    write(p, "version two")
    os.utime(p, (1, 2_000_000_000))
    win._file_changed(p)
    assert ed.toPlainText() == "version two"


# ------------------------------------------------------------ search
def test_find_replace_regex_groups(win):
    ed = win.ed
    ed.setPlainText("John Smith\nJane Doe")
    fb = win.find_bar
    fb.show()
    fb.regex_cb.setChecked(True)
    fb.find_edit.setText(r"(\w+) (\w+)")
    fb.replace_edit.setText(r"\2, \1")
    fb.replace_all()
    assert ed.toPlainText() == "Smith, John\nDoe, Jane"
    ed.undo()
    assert ed.toPlainText() == "John Smith\nJane Doe"      # single undo step


def test_find_next_wraps_and_selects(win):
    ed = win.ed
    ed.setPlainText("cat dog cat")
    fb = win.find_bar
    fb.show(); fb.find_edit.setText("cat")
    fb.refresh()
    fb.find_next(); assert ed.textCursor().selectionStart() == 0
    fb.find_next(); assert ed.textCursor().selectionStart() == 8
    fb.find_next(); assert ed.textCursor().selectionStart() == 0
    fb.find_prev(); assert ed.textCursor().selectionStart() == 8


def test_arabic_smart_search(win):
    ed = win.ed
    ed.setPlainText("أَحْمَد و احمد و إحمد")
    fb = win.find_bar
    fb.show(); fb.find_edit.setText("احمد"); fb.arabic_cb.setChecked(True)
    fb.refresh()
    assert len(fb._matches) == 3
    fb.arabic_cb.setChecked(False); fb.refresh()
    assert len(fb._matches) == 1


def test_whole_word_and_case(win):
    ed = win.ed
    ed.setPlainText("Cat concat cat")
    fb = win.find_bar
    fb.show(); fb.find_edit.setText("cat"); fb.word_cb.setChecked(True); fb.refresh()
    assert len(fb._matches) == 2
    fb.case_cb.setChecked(True); fb.refresh()
    assert len(fb._matches) == 1


def test_bad_regex_does_not_crash(win):
    fb = win.find_bar
    fb.show(); fb.regex_cb.setChecked(True); fb.find_edit.setText("(")
    fb.refresh(); fb.find_next(); fb.replace_all()


def test_replace_current(win):
    ed = win.ed
    ed.setPlainText("a1 a2 a3")
    fb = win.find_bar
    fb.show(); fb.find_edit.setText("a"); fb.replace_edit.setText("b"); fb.refresh()
    fb.find_next(); fb.replace_current(); fb.replace_current()
    assert ed.toPlainText() == "b1 b2 a3"


# ----------------------------------------------------------- editing
def test_line_operations(win):
    ed = win.new_tab(rich=False)
    ed.setPlainText("a\nb\nc")
    ed.goto_line(2); ed.duplicate_line()
    assert ed.toPlainText() == "a\nb\nb\nc"
    ed.goto_line(1); ed.move_lines(1)
    assert ed.toPlainText() == "b\na\nb\nc"
    ed.move_lines(-1)
    assert ed.toPlainText() == "a\nb\nb\nc"
    ed.goto_line(4); ed.delete_line()
    assert ed.toPlainText() == "a\nb\nb"
    ed.goto_line(1); ed.join_lines()
    assert ed.toPlainText() == "a b\nb"


def test_indent_unindent_plain(win):
    ed = win.new_tab(rich=False)
    ed.setPlainText("x\ny")
    ed.selectAll(); ed.change_indent(1)
    assert ed.toPlainText() == "    x\n    y"
    ed.selectAll(); ed.change_indent(-1)
    assert ed.toPlainText() == "x\ny"


def test_auto_indent_enter(win):
    from PyQt5.QtTest import QTest
    ed = win.new_tab(rich=False)
    ed.setPlainText("    foo")
    ed.moveCursor(QTextCursor.End)
    QTest.keyClick(ed, Qt.Key_Return)
    assert ed.toPlainText() == "    foo\n    "


def test_text_transforms(win):
    ed = win.ed
    ed.setPlainText("b\na\nb")
    win._transform(tt.unique_lines)
    win._transform(tt.sort_lines)
    assert ed.toPlainText() == "a\nb"
    ed.setPlainText("السَّلام ١٢")
    win._transform(tt.strip_tashkeel); win._transform(tt.to_western_digits)
    assert ed.toPlainText() == "السلام 12"


def test_lists_and_direction(win):
    ed = win.new_tab(rich=True)
    ed.setPlainText("one\ntwo")
    ed.selectAll()
    from PyQt5.QtGui import QTextListFormat
    ed.toggle_list(QTextListFormat.ListDisc)
    assert ed.document().firstBlock().textList() is not None
    ed.toggle_list(QTextListFormat.ListDisc)
    assert ed.document().firstBlock().textList() is None
    ed.set_direction("rtl")
    assert ed.document().firstBlock().blockFormat().layoutDirection() == Qt.RightToLeft
    ed.set_direction("auto")
    assert not ed.document().firstBlock().blockFormat().hasProperty(0x1040 if False else ed.document().firstBlock().blockFormat().LayoutDirection)


def test_rich_to_plain_toggle(win):
    ed = win.new_tab(rich=True)
    ed.setPlainText("keep text")
    win.toggle_rich_mode(False)
    assert not ed.rich and ed.toPlainText() == "keep text"
    assert win.a_bold.isEnabled()   # formatting stays available; it offers to switch back
    win.toggle_rich_mode(True)
    assert ed.rich and win.a_bold.isEnabled()


def test_goto_line_out_of_range_clamps(win):
    ed = win.ed
    ed.setPlainText("1\n2\n3")
    ed.goto_line(99)
    assert ed.textCursor().blockNumber() == 2


# ---------------------------------------------------------- recovery
def test_autosave_and_recovery(win, monkeypatch):
    ed = win.new_tab()
    typed(ed, "precious unsaved text")
    win._autosave()
    f = win._recovery_file(ed)
    assert os.path.exists(f)
    # pretend that file came from a crashed process
    dead = os.path.join(os.path.dirname(f), "999999-1.json")
    os.replace(f, dead)
    n = win.tabs.count()
    win._check_recovery()
    assert win.tabs.count() == n + 1
    assert "precious unsaved text" in win.ed.toPlainText()
    assert win.ed.document().isModified()
    assert not os.path.exists(dead)


def test_recovery_skips_live_processes(win):
    d = win._recovery_dir()
    other = os.path.join(d, "%d-77.json" % os.getppid())
    json.dump({"content": "x", "rich": False}, open(other, "w"))
    n = win.tabs.count()
    win._check_recovery()
    assert win.tabs.count() == n and os.path.exists(other)
    os.remove(other)


def test_saving_clears_recovery(win, tmp_path):
    ed = win.ed
    typed(ed, "zzz")
    win._autosave()
    assert os.path.exists(win._recovery_file(ed))
    win._write(ed, str(tmp_path / "ok.txt"))
    assert not os.path.exists(win._recovery_file(ed))


# ------------------------------------------------------------- output
def test_export_pdf(win, tmp_path, monkeypatch):
    from PyQt5.QtWidgets import QFileDialog
    ed = win.ed
    ed.setPlainText("PDF مرحبا\n" * 50)
    p = str(tmp_path / "o.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (p, "")))
    win.export_pdf()
    assert open(p, "rb").read(5) == b"%PDF-"


def test_preview_and_stats(win):
    ed = win.ed
    ed.setPlainText("# Title\n\nsome *text*")
    ed.set_rich(False)
    win.preview_dock.show()
    win._update_preview()
    assert "Title" in win.preview.toPlainText()
    win._update_stats()
    assert "words" in win.stats_label.text()


def test_zoom(win):
    win.change_zoom(2)
    assert win.zoom == 2
    win.change_zoom(0)
    assert win.zoom == 0


def test_themes_apply(win):
    for t in ("Dark", "Sepia", "Light"):
        win.set_theme(t)


def test_reopen_with_encoding(win, tmp_path):
    p = write(tmp_path / "z.txt", "مرحبا".encode("cp1256"))
    ed = win.open_path(p)
    win.reopen_with_encoding("cp1252")
    assert ed.encoding == "cp1252" and ed.toPlainText() != "مرحبا"
    win.reopen_with_encoding("cp1256")
    assert ed.toPlainText() == "مرحبا"


# ----------------------------------------- regression: printing / formatting
def test_print_preview_does_not_crash(win):
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication
    typed(win.ed, "hello مرحبا\n" * 200)
    QTimer.singleShot(800, lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().close())
    win.print_preview()
    assert win.ed.toPlainText().startswith("hello")


def test_format_enabled_on_opened_plain_file(win, tmp_path):
    p = write(tmp_path / "one.txt", "single line")
    ed = win.open_path(p)
    assert not ed.rich
    assert win.font_combo.isEnabled() and win.size_combo.isEnabled() and win.a_bold.isEnabled()


def test_font_size_on_plain_file_restyles_document(win, tmp_path):
    ed = win.open_path(write(tmp_path / "one.txt", "single line"))
    win.size_combo.setEditText("24")
    win.apply_font_size()
    assert ed.document().defaultFont().pointSizeF() == 24
    assert not ed.document().isModified()
    assert not ed.rich


def test_bold_on_plain_file_offers_rich(win, tmp_path):
    ed = win.open_path(write(tmp_path / "one.txt", "single line"))
    ed.selectAll()
    win.set_bold(True)
    assert ed.rich
    assert ed.document().begin().begin().fragment().charFormat().fontWeight() >= 75


def test_format_word_under_cursor_without_selection(win):
    ed = win.new_tab(rich=True)
    ed.setPlainText("alpha beta gamma")
    c = ed.textCursor(); c.setPosition(8); ed.setTextCursor(c)    # inside "beta"
    win.set_bold(True)
    c = ed.textCursor(); c.setPosition(7); c.setPosition(8, c.KeepAnchor)
    assert c.charFormat().fontWeight() >= 75
    c.setPosition(0); c.setPosition(1, c.KeepAnchor)
    assert c.charFormat().fontWeight() < 75
