"""Text lines of a PDF with the position of every word, for pages that can only be read by layout."""
from __future__ import annotations

from pdf_text import Document, PageReader


def lines(data: bytes, last_page: int | None = None) -> list[dict]:
    """Each line's page, type size, height on the page, text, and words as [left edge, text, right edge]."""
    doc, out = Document(data), []
    for page_number, page in enumerate(doc.pages(), 1):
        if last_page and page_number > last_page:
            break
        reader, rows = PageReader(doc, page), []
        reader.rows()
        glyphs = [g for i, g in enumerate(reader.glyphs) if g[0] == 0 and i not in reader.unseen]
        for glyph in sorted(glyphs, key=lambda g: (-g[2], g[1])):
            if rows and abs(rows[-1][0][2] - glyph[2]) < 3:
                rows[-1].append(glyph)
            else:
                rows.append([glyph])
        for row in rows:
            words, end = [], None
            for _, x, _, width, size, char in sorted(row, key=lambda g: g[1]):
                if not char.strip():
                    end = None
                    continue
                if end is None or x - end > size * 0.2:
                    words.append([x, char, x + width])
                else:
                    words[-1][1] += char
                    words[-1][2] = x + width
                end = x + width
            if words:
                out.append({"page": page_number, "size": max(g[4] for g in row if g[5].strip()), "y": row[0][2],
                            "words": words, "text": " ".join(w[1] for w in words)})
    return out
