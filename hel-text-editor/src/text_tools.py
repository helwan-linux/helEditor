"""Pure text helpers (no Qt) so they are easy to test.

Includes Arabic-specific tools: tashkeel/tatweel removal, digit conversion,
direction detection and legacy-encoding detection (cp1256 files from Windows).
"""
import codecs
import math
import re
import unicodedata

TASHKEEL_RE = re.compile("[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
TATWEEL = "ـ"
ARABIC_RE = re.compile("[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")

_EASTERN = "٠١٢٣٤٥٦٧٨٩"
_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_TO_EASTERN = str.maketrans("0123456789", _EASTERN)
_TO_WESTERN = str.maketrans(_EASTERN + _PERSIAN, "0123456789" * 2)

# Character classes used by the "Arabic-smart" search
_EQUIV_GROUPS = ["اأإآٱ", "يى", "ؤو"]
TASHKEEL_CLASS = "[ؐ-ًؚ-ٰٟـ]*"


# ----------------------------------------------------------------- Arabic
def strip_tashkeel(text: str) -> str:
    return TASHKEEL_RE.sub("", text)


def strip_tatweel(text: str) -> str:
    return text.replace(TATWEEL, "")


def to_eastern_digits(text: str) -> str:
    return text.translate(_TO_EASTERN)


def to_western_digits(text: str) -> str:
    return text.translate(_TO_WESTERN)


def arabic_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return len(ARABIC_RE.findall(text)) / len(letters)


def detect_direction(text: str) -> str:
    """Direction of the first strong character: 'rtl', 'ltr' or '' (unknown)."""
    for ch in text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            return "rtl"
        if bidi == "L":
            return "ltr"
    return ""


def arabic_smart_pattern(needle: str) -> str:
    """Regex that matches `needle` ignoring diacritics, tatweel and alef/ya variants."""
    needle = strip_tatweel(strip_tashkeel(needle))
    parts = []
    for ch in needle:
        for group in _EQUIV_GROUPS:
            if ch in group:
                parts.append("[" + group + "]")
                break
        else:
            parts.append(re.escape(ch))
        parts.append(TASHKEEL_CLASS)
    return "".join(parts)


# --------------------------------------------------------------- encodings
def decode_bytes(data: bytes):
    """Decode file bytes; returns (text, encoding_name). Never raises."""
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    arabic = data.decode("cp1256", errors="replace")
    if arabic_ratio(arabic) > 0.3:
        return arabic, "cp1256"
    try:
        return data.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def looks_binary(data: bytes) -> bool:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return False
    return b"\x00" in data[:8192]


def detect_eol(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf and crlf >= lf and crlf >= cr:
        return "\r\n"
    if cr > lf:
        return "\r"
    return "\n"


def normalize_eol(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ------------------------------------------------------------------ stats
def stats(text: str) -> dict:
    words = len(text.split())
    return {
        "words": words,
        "chars": len(text),
        "chars_no_space": sum(1 for c in text if not c.isspace()),
        "lines": text.count("\n") + 1 if text else 0,
        "paragraphs": sum(1 for line in text.split("\n") if line.strip()),
        "reading_min": math.ceil(words / 200) if words else 0,
    }


# ------------------------------------------------------------ line tools
def _natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def sort_lines(text: str, reverse=False, case_sensitive=False, natural=True) -> str:
    lines = text.split("\n")
    if natural:
        key = (lambda s: _natural_key(s)) if not case_sensitive else (lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)])
    else:
        key = (lambda s: s) if case_sensitive else (lambda s: s.lower())
    return "\n".join(sorted(lines, key=key, reverse=reverse))


def unique_lines(text: str) -> str:
    seen, out = set(), []
    for line in text.split("\n"):
        if line not in seen:
            seen.add(line)
            out.append(line)
    return "\n".join(out)


def remove_blank_lines(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if line.strip())


def trim_trailing(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.split("\n"))


def collapse_spaces(text: str) -> str:
    return "\n".join(re.sub(r"[ \t]{2,}", " ", line) for line in text.split("\n"))


def reverse_lines(text: str) -> str:
    return "\n".join(reversed(text.split("\n")))


def title_case(text: str) -> str:
    return re.sub(r"\w+('\w+)?", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), text)


# -------------------------------------------------------------------- RTF
def looks_like_html(text: str) -> bool:
    head = text.lstrip()[:200].lower()
    return head.startswith(("<!doctype html", "<html", "<meta", "<head", "<body", "<p", "<div"))
