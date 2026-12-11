"""Icons drawn at runtime with QPainter (the bundled PNGs were empty)."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

SIZE = 24


def make_icon(kind: str, color: QColor, accent: QColor = None) -> QIcon:
    pm = QPixmap(SIZE * 2, SIZE * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    fn = _DRAW.get(kind)
    if fn:
        fn(p, color, accent or color)
    p.end()
    return QIcon(pm)


def _lines(p, rows, widths, x0=4, x1=20, align="l"):
    for y, w in zip(rows, widths):
        width = (x1 - x0) * w
        if align == "l":
            a = x0
        elif align == "r":
            a = x1 - width
        else:
            a = x0 + ((x1 - x0) - width) / 2
        p.drawLine(QPointF(a, y), QPointF(a + width, y))


def _new(p, c, a):
    path = QPainterPath()
    path.moveTo(6, 3); path.lineTo(14, 3); path.lineTo(19, 8); path.lineTo(19, 21); path.lineTo(6, 21); path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(14, 3), QPointF(14, 8)); p.drawLine(QPointF(14, 8), QPointF(19, 8))


def _open(p, c, a):
    path = QPainterPath()
    path.moveTo(3, 19); path.lineTo(3, 6); path.lineTo(9, 6); path.lineTo(11, 8); path.lineTo(19, 8); path.lineTo(19, 11)
    p.drawPath(path)
    p.drawPolyline(QPolygonF([QPointF(3, 19), QPointF(6, 11), QPointF(22, 11), QPointF(19, 19), QPointF(3, 19)]))


def _save(p, c, a):
    p.drawRoundedRect(QRectF(4, 4, 16, 16), 2, 2)
    p.drawRect(QRectF(8, 4, 8, 5))
    p.drawRect(QRectF(7, 13, 10, 7))


def _undo(p, c, a, flip=False):
    if flip:
        p.translate(SIZE, 0); p.scale(-1, 1)
    path = QPainterPath()
    path.moveTo(7, 9); path.cubicTo(18, 4, 21, 15, 12, 18)
    p.drawPath(path)
    p.drawPolyline(QPolygonF([QPointF(10, 5), QPointF(6, 9), QPointF(10, 13)]))


def _find(p, c, a):
    p.drawEllipse(QRectF(4, 4, 11, 11))
    p.drawLine(QPointF(13, 13), QPointF(20, 20))


def _replace(p, c, a):
    p.drawLine(QPointF(4, 8), QPointF(18, 8)); p.drawPolyline(QPolygonF([QPointF(15, 5), QPointF(18, 8), QPointF(15, 11)]))
    p.drawLine(QPointF(20, 16), QPointF(6, 16)); p.drawPolyline(QPolygonF([QPointF(9, 13), QPointF(6, 16), QPointF(9, 19)]))


def _alignl(p, c, a): _lines(p, (6, 10.5, 15, 19.5), (1, .6, 1, .5), align="l")
def _alignc(p, c, a): _lines(p, (6, 10.5, 15, 19.5), (1, .6, 1, .5), align="c")
def _alignr(p, c, a): _lines(p, (6, 10.5, 15, 19.5), (1, .6, 1, .5), align="r")
def _alignj(p, c, a): _lines(p, (6, 10.5, 15, 19.5), (1, 1, 1, 1))


def _bullets(p, c, a):
    p.setBrush(c)
    for y in (6, 12, 18):
        p.drawEllipse(QPointF(5, y), 1.4, 1.4)
        p.drawLine(QPointF(10, y), QPointF(20, y))


def _numbers(p, c, a):
    f = QFont(); f.setPixelSize(7); f.setBold(True); p.setFont(f)
    for i, y in enumerate((6, 12, 18)):
        p.drawText(QRectF(2, y - 4, 6, 8), Qt.AlignCenter, str(i + 1))
        p.drawLine(QPointF(10, y), QPointF(20, y))


def _indent(p, c, a, out=False):
    _lines(p, (5, 19), (1, 1))
    _lines(p, (10, 14), (.55, .55), x0=10)
    tri = [QPointF(4, 9), QPointF(4, 15), QPointF(8, 12)] if not out else [QPointF(8, 9), QPointF(8, 15), QPointF(4, 12)]
    p.setBrush(c); p.drawPolygon(QPolygonF(tri))


def _fontcolor(p, c, a):
    f = QFont(); f.setPixelSize(17); f.setBold(True); p.setFont(f)
    p.drawText(QRectF(0, 0, SIZE, 19), Qt.AlignCenter, "A")
    p.setPen(Qt.NoPen); p.setBrush(a); p.drawRoundedRect(QRectF(4, 19.5, 16, 3.5), 1, 1)


def _highlight(p, c, a):
    p.setPen(Qt.NoPen); p.setBrush(a); p.drawRoundedRect(QRectF(3, 17.5, 18, 5), 1, 1)
    p.setPen(QPen(c, 1.6)); p.setBrush(Qt.NoBrush)
    p.drawPolygon(QPolygonF([QPointF(7, 14), QPointF(15, 4), QPointF(19, 7), QPointF(11, 16)]))


def _ltr(p, c, a):
    f = QFont(); f.setPixelSize(12); f.setBold(True); p.setFont(f)
    p.drawText(QRectF(0, 3, SIZE, 12), Qt.AlignCenter, "LTR")
    p.drawLine(QPointF(4, 19), QPointF(20, 19)); p.drawPolyline(QPolygonF([QPointF(17, 16), QPointF(20, 19), QPointF(17, 22)]))


def _rtl(p, c, a):
    f = QFont(); f.setPixelSize(12); f.setBold(True); p.setFont(f)
    p.drawText(QRectF(0, 3, SIZE, 12), Qt.AlignCenter, "RTL")
    p.drawLine(QPointF(20, 19), QPointF(4, 19)); p.drawPolyline(QPolygonF([QPointF(7, 16), QPointF(4, 19), QPointF(7, 22)]))


def _print(p, c, a):
    p.drawRect(QRectF(7, 3, 10, 5)); p.drawRoundedRect(QRectF(3, 8, 18, 8), 2, 2); p.drawRect(QRectF(7, 13, 10, 8))


_DRAW = {
    "new": _new, "open": _open, "save": _save, "undo": _undo,
    "redo": lambda p, c, a: _undo(p, c, a, flip=True), "find": _find, "replace": _replace,
    "align-left": _alignl, "align-center": _alignc, "align-right": _alignr, "align-justify": _alignj,
    "bullets": _bullets, "numbers": _numbers, "indent": _indent,
    "outdent": lambda p, c, a: _indent(p, c, a, out=True), "font-color": _fontcolor,
    "highlight": _highlight, "ltr": _ltr, "rtl": _rtl, "print": _print,
}
