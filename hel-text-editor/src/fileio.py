"""Reading and writing documents.  Pure I/O: decides format by extension/content."""
import os
import shutil
import tempfile
from dataclasses import dataclass

from . import text_tools as tt
from .rtf import document_to_rtf, is_rtf, rtf_to_document

RICH_EXTS = {".rtf", ".html", ".htm"}
MARKDOWN_EXTS = {".md", ".markdown"}
MAX_SIZE = 100 * 1024 * 1024


class FileError(Exception):
    pass


@dataclass
class LoadInfo:
    encoding: str = "utf-8"
    eol: str = "\n"
    rich: bool = False


def ext_of(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def is_rich_path(path: str) -> bool:
    return ext_of(path) in RICH_EXTS


def load_into(editor, path: str) -> LoadInfo:
    """Read `path` into `editor` (a QTextEdit). Raises FileError."""
    try:
        size = os.path.getsize(path)
        if size > MAX_SIZE:
            raise FileError("File is too large (%d MB)." % (size // 1048576))
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise FileError(str(exc.strerror or exc))
    if tt.looks_binary(data):
        raise FileError("This looks like a binary file, not text.")

    text, encoding = tt.decode_bytes(data)
    info = LoadInfo(encoding=encoding, eol=tt.detect_eol(text))
    text = tt.normalize_eol(text)
    ext = ext_of(path)

    if ext == ".rtf":
        if is_rtf(text):
            rtf_to_document(text, editor.document())
            info.rich = True
        elif tt.looks_like_html(text):  # files written by the old 1.x editor
            editor.setHtml(text)
            info.rich = True
        else:
            editor.setPlainText(text)
    elif ext in (".html", ".htm"):
        editor.setHtml(text)
        info.rich = True
    else:
        editor.setPlainText(text)
    return info


def _encode(text: str, encoding: str, eol: str) -> bytes:
    text = text.replace("\n", eol) if eol != "\n" else text
    if encoding == "utf-8-sig":
        return text.encode("utf-8-sig")
    if encoding == "utf-16":
        return text.encode("utf-16")
    try:
        return text.encode(encoding)
    except UnicodeEncodeError:
        raise FileError("Some characters can't be saved as %s. Choose UTF-8 in the Encoding menu." % encoding)


def render(editor, path: str, encoding="utf-8", eol="\n") -> bytes:
    ext = ext_of(path)
    doc = editor.document()
    if ext == ".rtf":
        return _encode(document_to_rtf(doc), "ascii", "\n")
    if ext in (".html", ".htm"):
        return doc.toHtml().encode("utf-8")
    if ext in MARKDOWN_EXTS and editor.rich:
        return _encode(doc.toMarkdown(), encoding, eol)
    return _encode(editor.toPlainText(), encoding, eol)


def write_atomic(path: str, data: bytes) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    try:
        fd, tmp = tempfile.mkstemp(prefix=".hel-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            if os.path.exists(path):
                shutil.copymode(path, tmp)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except OSError as exc:
        raise FileError(str(exc.strerror or exc))


def save_from(editor, path: str, encoding="utf-8", eol="\n") -> None:
    write_atomic(path, render(editor, path, encoding, eol))
