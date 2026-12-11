# Helwan Text Editor — محرر حلوان النصي

محرر نصوص سريع بتبويبات، مبني بـ Python + PyQt5، ومصمم من الأساس للعربي.
A fast tabbed rich/plain text editor with first-class Arabic support.

## Run
```bash
pip install PyQt5          # or: pacman -S python-pyqt5
python3 src/main.py [file ...]
```

## Features
- **Tabs**, session restore, drag & drop, recent files, unsaved-changes prompts
- **Rich text** (fonts, colours, highlight, lists, alignment) and **plain-text** mode with line numbers, auto-indent, Tab/Shift+Tab
- **Real file formats**: `.rtf` (read + write, Arabic-safe), `.html`, `.md`, `.txt`; PDF export, print & preview
- **Arabic first**: automatic RTL/LTR per paragraph, manual LTR/RTL, tashkeel-aware & alef/ya-insensitive search, remove tashkeel/tatweel, Arabic-Indic ⇄ Western digits
- **Encodings**: auto-detects UTF-8 / UTF-16 / **Windows-1256**; choose encoding & line endings (LF/CRLF); "Reopen with Encoding"
- **Find & Replace**: inline bar, regex with `\1` groups, whole word, match case, live highlight and count, single-step undo
- **Line tools**: duplicate, delete, move, join, sort, de-duplicate, trim, change case
- **Safety**: atomic saves, crash recovery (autosave), reload when a file changes on disk
- Live **preview** panel (Markdown / formatted), Light / Dark / Sepia themes, zoom, full screen

Press **F1** inside the app for the shortcut list.

## Tests
```bash
pip install pytest
python3 -m pytest tests
```

## Notes
- RTF: bullets/numbers are written as text, images are not supported.
- Files saved by v1.x as `.rtf` (which actually contained HTML) still open correctly.
