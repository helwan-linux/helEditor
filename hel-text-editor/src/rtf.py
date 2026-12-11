"""A small but real RTF reader/writer for QTextDocument.

Supported: bold / italic / underline / strike, font family + size, text and
highlight colours, paragraph alignment, RTL paragraphs, unicode (Arabic!),
tabs and line breaks.  Lists are written as text bullets; images are not
supported.  Qt itself cannot read or write RTF, so this is done by hand.
"""
import re

from PyQt5.QtCore import Qt
from PyQt5.QtGui import (QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextFormat,
                         QTextCursor, QTextDocument, QTextListFormat)

# ------------------------------------------------------------------ writer


def _esc(text: str) -> str:
    out = []
    for ch in text:
        o = ord(ch)
        if ch in "\\{}":
            out.append("\\" + ch)
        elif ch == "\t":
            out.append("\\tab ")
        elif ch in "\u2028\n":
            out.append("\\line ")
        elif ch == "\ufffc" or o < 32:
            continue
        elif o < 128:
            out.append(ch)
        else:
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):
                unit = int.from_bytes(data[i:i + 2], "little")
                if unit >= 32768:
                    unit -= 65536
                out.append("\\u%d?" % unit)
    return "".join(out)


_BULLET_STYLES = (QTextListFormat.ListDisc, QTextListFormat.ListCircle, QTextListFormat.ListSquare)


def _list_prefix(block) -> str:
    lst = block.textList()
    if not lst:
        return ""
    if lst.format().style() in _BULLET_STYLES:
        return "\u2022\t"
    return "%d.\t" % (lst.itemNumber(block) + 1)


def document_to_rtf(doc: QTextDocument) -> str:
    fonts, colors = [], []

    def font_idx(name):
        name = (name or doc.defaultFont().family() or "Arial").replace(";", " ").replace("{", "").replace("}", "")
        if name not in fonts:
            fonts.append(name)
        return fonts.index(name)

    def color_idx(c: QColor):
        t = (c.red(), c.green(), c.blue())
        if t not in colors:
            colors.append(t)
        return colors.index(t) + 1

    default_pt = doc.defaultFont().pointSizeF()
    if default_pt <= 0:
        default_pt = 12.0
    font_idx(doc.defaultFont().family())

    body = []
    block = doc.begin()
    while block.isValid():
        bf = block.blockFormat()
        rtl = bf.layoutDirection() == Qt.RightToLeft
        if bf.layoutDirection() == Qt.LayoutDirectionAuto and block.text().strip():
            from .text_tools import detect_direction
            rtl = detect_direction(block.text()) == "rtl"
        al = bf.alignment()
        if al & Qt.AlignHCenter:
            q = "\\qc"
        elif al & Qt.AlignJustify:
            q = "\\qj"
        elif not bf.hasProperty(QTextFormat.BlockAlignment) or not (al & Qt.AlignAbsolute):
            # leading edge (Qt default) -> RTF \ql;  explicit trailing -> \qr
            q = "\\qr" if (al & Qt.AlignRight) else "\\ql"
        else:
            # absolute left/right; in RTL paragraphs RTF's \ql means the right side
            q = "\\qr" if bool(al & Qt.AlignRight) != rtl else "\\ql"
        body.append("\\pard" + ("\\rtlpar" if rtl else "\\ltrpar") + q + " ")
        prefix = _list_prefix(block)
        if prefix:
            body.append(_esc(prefix))
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                cf = frag.charFormat()
                size = cf.fontPointSize() or default_pt
                codes = ["\\f%d" % font_idx(cf.fontFamily() or None), "\\fs%d" % round(size * 2)]
                if cf.fontWeight() >= QFont.Bold:
                    codes.append("\\b")
                if cf.fontItalic():
                    codes.append("\\i")
                if cf.fontUnderline():
                    codes.append("\\ul")
                if cf.fontStrikeOut():
                    codes.append("\\strike")
                if cf.hasProperty(QTextCharFormat.ForegroundBrush) and cf.foreground().style() != Qt.NoBrush:
                    codes.append("\\cf%d" % color_idx(cf.foreground().color()))
                if cf.hasProperty(QTextCharFormat.BackgroundBrush) and cf.background().style() != Qt.NoBrush:
                    codes.append("\\highlight%d" % color_idx(cf.background().color()))
                if rtl:
                    codes.append("\\rtlch")
                text = _esc(frag.text())
                if text:
                    body.append("{" + "".join(codes) + " " + text + "}")
            it += 1
        body.append("\\par\n")
        block = block.next()

    head = ["{\\rtf1\\ansi\\ansicpg1252\\deff0\\uc1\n{\\fonttbl"]
    for i, name in enumerate(fonts):
        head.append("{\\f%d\\fnil %s;}" % (i, name))
    head.append("}\n{\\colortbl;")
    for r, g, b in colors:
        head.append("\\red%d\\green%d\\blue%d;" % (r, g, b))
    head.append("}\n")
    return "".join(head) + "".join(body) + "}"


# ------------------------------------------------------------------ reader
_TOKEN = re.compile(
    r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|([^\\{}\r\n]+)|[\r\n]+"
)
_SKIP_DEST = {
    "stylesheet", "info", "pict", "header", "footer", "headerl", "headerr", "footerl", "footerr",
    "listtable", "listoverridetable", "generator", "themedata", "colorschememapping", "latentstyles",
    "datastore", "rsidtbl", "xmlnstbl", "fldinst", "private", "object", "shpinst", "nonshppict",
    "revtbl", "pgptbl", "mmathPr", "filetbl", "userprops", "wgrffmtfilter", "factoidname",
}
_SPECIAL = {
    "emdash": "\u2014", "endash": "\u2013", "lquote": "\u2018", "rquote": "\u2019",
    "ldblquote": "\u201c", "rdblquote": "\u201d", "bullet": "\u2022", "tab": "\t",
    "line": "\u2028", "emspace": "\u2003", "enspace": "\u2002",
}


def is_rtf(text: str) -> bool:
    return text.lstrip().startswith("{\\rtf")


def rtf_to_document(rtf: str, doc: QTextDocument) -> None:
    doc.clear()
    cursor = QTextCursor(doc)
    fonts, colors = {}, []
    codepage = "cp1252"
    state = dict(b=False, i=False, ul=False, strike=False, f=None, fs=None, cf=0, hl=0,
                 skip=False, dest=None, uc=1)
    stack = []
    par = dict(align="l", rtl=False)
    cur_font = [0]
    rgb = [None, None, None]
    name_buf = [""]
    skip_chars = [0]
    pending = []  # text buffer (with possible surrogates)
    first_token_in_group = [False]

    def make_fmt():
        f = QTextCharFormat()
        f.setFontWeight(QFont.Bold if state["b"] else QFont.Normal)
        f.setFontItalic(state["i"])
        f.setFontUnderline(state["ul"])
        f.setFontStrikeOut(state["strike"])
        if state["f"] in fonts:
            f.setFontFamily(fonts[state["f"]])
        if state["fs"]:
            f.setFontPointSize(state["fs"] / 2.0)
        if state["cf"] and state["cf"] < len(colors) and colors[state["cf"]]:
            f.setForeground(QColor(*colors[state["cf"]]))
        if state["hl"] and state["hl"] < len(colors) and colors[state["hl"]]:
            f.setBackground(QColor(*colors[state["hl"]]))
        return f

    def flush():
        if not pending:
            return
        text = "".join(pending)
        pending.clear()
        text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
        cursor.insertText(text, make_fmt())

    def add_text(s):
        if state["skip"]:
            return
        if state["dest"] == "fonttbl":
            parts = s.split(";")
            for k, part in enumerate(parts):
                name_buf[0] += part
                if k < len(parts) - 1:
                    fonts[cur_font[0]] = name_buf[0].strip()
                    name_buf[0] = ""
            return
        if state["dest"] == "colortbl":
            for ch in s:
                if ch == ";":
                    colors.append(tuple(rgb) if None not in rgb else None)
                    rgb[:] = [None, None, None]
            return
        if skip_chars[0]:
            n = min(skip_chars[0], len(s))
            skip_chars[0] -= n
            s = s[n:]
        if s:
            pending.append(s)

    def end_paragraph():
        flush()
        bf = QTextBlockFormat()
        bf.setLayoutDirection(Qt.RightToLeft if par["rtl"] else Qt.LeftToRight)
        a = par["align"]
        if a == "c":
            bf.setAlignment(Qt.AlignHCenter)
        elif a == "j":
            bf.setAlignment(Qt.AlignJustify | Qt.AlignAbsolute)
        else:
            # in an RTL paragraph RTF's \ql means "leading edge" (the right side)
            right = (a == "r") != par["rtl"]
            bf.setAlignment((Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignAbsolute)
        cursor.setBlockFormat(bf)

    pdepth = 0
    for m in _TOKEN.finditer(rtf):
        word, num, hexv, sym, brace, text = m.groups()
        if brace == "{":
            flush()
            stack.append((dict(state), pdepth))
            first_token_in_group[0] = True
            continue
        if brace == "}":
            flush()
            if stack:
                state.clear()
                state.update(stack.pop()[0])
            continue
        if text is not None:
            first_token_in_group[0] = False
            add_text(text)
            continue
        if hexv is not None:
            first_token_in_group[0] = False
            if skip_chars[0]:
                skip_chars[0] -= 1
            elif not state["skip"] and state["dest"] is None:
                try:
                    pending.append(bytes([int(hexv, 16)]).decode(codepage, "replace"))
                except LookupError:
                    pending.append(bytes([int(hexv, 16)]).decode("cp1252", "replace"))
            continue
        if sym is not None:
            if sym == "*" and first_token_in_group[0]:
                state["skip"] = True
            elif sym in "\\{}":
                add_text(sym)
            elif sym == "~":
                add_text("\u00a0")
            elif sym == "_":
                add_text("\u2011")
            first_token_in_group[0] = False
            continue
        if word is None:
            continue  # newline between tokens
        # ---- control word
        was_first = first_token_in_group[0]
        first_token_in_group[0] = False
        n = int(num) if num is not None else None
        if word in _SKIP_DEST and was_first:
            state["skip"] = True
        elif word == "fonttbl":
            state["dest"] = "fonttbl"
        elif word == "colortbl":
            state["dest"] = "colortbl"
        elif state["dest"] == "fonttbl" and word == "f":
            cur_font[0] = n or 0
        elif state["dest"] == "colortbl" and word in ("red", "green", "blue"):
            rgb["rgb".index(word[0])] = n
        elif state["skip"]:
            pass
        elif word == "ansicpg" and n:
            codepage = "cp%d" % n
        elif word == "uc":
            state["uc"] = n if n is not None else 1
        elif word == "u" and n is not None:
            pending.append(chr(n + 65536 if n < 0 else n))
            skip_chars[0] = state["uc"]
        elif word == "par":
            end_paragraph()
            cursor.insertBlock()
        elif word == "pard":
            par["align"], par["rtl"] = "l", False
        elif word == "plain":
            state.update(b=False, i=False, ul=False, strike=False, fs=None, cf=0, hl=0)
        elif word in ("ql", "qr", "qc", "qj"):
            par["align"] = word[1]
        elif word == "rtlpar":
            par["rtl"] = True
        elif word == "ltrpar":
            par["rtl"] = False
        elif word == "b":
            flush(); state["b"] = n != 0
        elif word == "i":
            flush(); state["i"] = n != 0
        elif word in ("ul", "uld", "uldb"):
            flush(); state["ul"] = n != 0
        elif word == "ulnone":
            flush(); state["ul"] = False
        elif word == "strike":
            flush(); state["strike"] = n != 0
        elif word == "f":
            flush(); state["f"] = n
        elif word == "fs":
            flush(); state["fs"] = n
        elif word == "cf":
            flush(); state["cf"] = n or 0
        elif word in ("highlight", "cb"):
            flush(); state["hl"] = n or 0
        elif word in _SPECIAL:
            add_text(_SPECIAL[word])
    end_paragraph()
    # the loop leaves one trailing empty block created by the final \par
    last = doc.lastBlock()
    if last.isValid() and not last.text() and doc.blockCount() > 1:
        c = QTextCursor(last)
        c.movePosition(QTextCursor.PreviousCharacter)
        c.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        c.removeSelectedText()
