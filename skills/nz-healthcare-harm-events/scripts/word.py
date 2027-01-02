"""Read the paragraphs and tables of a Word document (stdlib only)."""
from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile

from reader import tidy

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MOST = 30_000_000


def _text(node) -> str:
    """Visible text. Deleted text, field codes and the fallback copy of drawings are left out."""
    if node.tag in (W + "del", W + "instrText", W + "delText") or node.tag.endswith("}Fallback"):
        return ""
    if node.tag == W + "t":
        return node.text or ""
    if node.tag in (W + "tab", W + "br", W + "cr"):
        return " "
    if node.tag == W + "noBreakHyphen":
        return "-"
    return "".join(_text(child) for child in node) + (" " if node.tag == W + "p" else "")


def _cells(row) -> list[tuple[str, int, str | None]]:
    out = []
    for cell in row.iter(W + "tc"):
        shape = cell.find(W + "tcPr")
        span = shape.find(W + "gridSpan") if shape is not None else None
        merge = shape.find(W + "vMerge") if shape is not None else None
        out.append((tidy(_text(cell)), int(span.get(W + "val", "1")) if span is not None else 1,
                    None if merge is None else merge.get(W + "val", "continue")))
    return out


def _grid(table) -> list[list[str]]:
    """Rows with merged cells repeated in every place they cover, so columns line up."""
    rows, above = [], {}
    for line in table.findall(W + "tr"):
        row, before = [], line.find(f"{W}trPr/{W}gridBefore")
        row += [""] * (int(before.get(W + "val", "0")) if before is not None else 0)
        for text, span, merge in _cells(line):
            if merge == "continue":
                text = above.get(len(row), "")
            for _ in range(span):
                if merge is None:
                    above.pop(len(row), None)
                else:
                    above[len(row)] = text
                row.append(text)
        rows.append(row)
    return rows


def blocks(body: bytes) -> list[tuple[str, object]]:
    """The document in order: ("text", paragraph) and ("table", rows)."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MOST:
                raise ValueError("The Word document is larger than expected.")
            data = archive.read(info)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"The download is not a readable Word document: {exc}") from exc
    if b"<!DOCTYPE" in data[:2000]:
        raise ValueError("The Word document has unexpected markup.")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"The Word document is damaged: {exc}") from exc
    out: list[tuple[str, object]] = []

    def visit(node):
        for child in node:
            if child.tag == W + "p":
                text = tidy(_text(child))
                if text:
                    out.append(("text", text))
            elif child.tag == W + "tbl":
                out.append(("table", _grid(child)))
            elif child.tag in (W + "sdt", W + "sdtContent", W + "ins"):
                visit(child)

    main = root.find(W + "body")
    visit(main if main is not None else root)
    if not out:
        raise ValueError("The Word document has no text.")
    return out
