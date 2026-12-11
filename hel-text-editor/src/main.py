"""Helwan Text Editor entry point:  python3 main.py [file ...]"""
import os
import sys

# Allow running as a plain script (python3 /opt/hel-text-editor/src/main.py)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from src.app_info import APP_ID, APP_NAME, ORG_NAME, VERSION
from src.main_window import MainWindow


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName(ORG_NAME)
    app.setDesktopFileName("hel-text-editor")

    window = MainWindow(files=[a for a in argv[1:] if not a.startswith("-")])
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
