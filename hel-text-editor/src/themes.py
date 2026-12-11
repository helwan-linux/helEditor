"""Light / Dark / Sepia themes built on the Fusion style."""
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication

THEMES = ("Light", "Dark", "Sepia")


def _palette(window, base, text, alt, button, highlight, link="#2a7ae2", disabled="#888888"):
    p = QPalette()
    p.setColor(QPalette.Window, QColor(window))
    p.setColor(QPalette.WindowText, QColor(text))
    p.setColor(QPalette.Base, QColor(base))
    p.setColor(QPalette.AlternateBase, QColor(alt))
    p.setColor(QPalette.ToolTipBase, QColor(base))
    p.setColor(QPalette.ToolTipText, QColor(text))
    p.setColor(QPalette.Text, QColor(text))
    p.setColor(QPalette.Button, QColor(button))
    p.setColor(QPalette.ButtonText, QColor(text))
    p.setColor(QPalette.BrightText, QColor("#ff5555"))
    p.setColor(QPalette.Link, QColor(link))
    p.setColor(QPalette.Highlight, QColor(highlight))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    p.setColor(QPalette.PlaceholderText, QColor(disabled))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(disabled))
    return p


def apply_theme(app: QApplication, name: str) -> None:
    app.setStyle("Fusion")
    if name == "Dark":
        pal = _palette("#2b2d31", "#1e1f22", "#e3e5e8", "#26282c", "#383a40", "#3b78d8", link="#6ea8ff")
    elif name == "Sepia":
        pal = _palette("#e9dfc8", "#f4ecd8", "#4a3b2a", "#eee4cc", "#ddd0b3", "#a0723a", link="#8a5a1f", disabled="#9a8a70")
    else:
        pal = _palette("#f0f0f2", "#ffffff", "#1f2328", "#f6f8fa", "#e4e6ea", "#2a7ae2")
    app.setPalette(pal)
    app.setStyleSheet("""
        QToolBar { spacing: 3px; padding: 2px; border: none; }
        QToolButton { padding: 3px; border-radius: 4px; }
        QToolButton:checked { background: palette(highlight); }
        QTabBar::tab { padding: 5px 12px; }
        QStatusBar::item { border: none; }
        QLineEdit:focus { border: 1px solid palette(highlight); }
    """)


def is_dark(name: str) -> bool:
    return name == "Dark"
