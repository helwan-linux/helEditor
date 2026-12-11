import os
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="heltest-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(_tmp, "cfg")
os.environ["XDG_DATA_HOME"] = os.path.join(_tmp, "data")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from PyQt5.QtWidgets import QApplication, QMessageBox

_app = QApplication.instance() or QApplication([])


@pytest.fixture
def win(monkeypatch):
    import shutil
    from PyQt5.QtCore import QSettings
    from src.app_info import APP_ID, ORG_NAME
    from src.main_window import MainWindow
    QSettings(ORG_NAME, APP_ID).clear()
    shutil.rmtree(os.environ["XDG_DATA_HOME"], ignore_errors=True)
    answers = {"question": QMessageBox.Yes}
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: answers["question"]))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    w = MainWindow()
    w.answers = answers
    w.exec_result = QMessageBox.Discard
    monkeypatch.setattr(QMessageBox, "exec_", lambda self: w.exec_result)
    w.show()
    yield w
    for e in w.editors():
        e.document().setModified(False)
    w.close()
