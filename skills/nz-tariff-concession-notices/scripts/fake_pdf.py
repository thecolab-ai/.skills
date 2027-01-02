"""A small PDF made from rows of text, for tests that must not carry the real document's contact details."""


def pdf(pages: list[list], width: int = 500) -> bytes:
    """Each page is a list of rows. A row is a string, or (x, text) pairs for a table row. ``width`` is each letter's, in thousandths."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding "
               b"/FirstChar 32 /LastChar 255 /Widths [" + b"%d " % width * 224 + b"] >>"]
    kids = []
    for page in pages:
        body, y = b"", 800
        for row in page:
            y -= 14
            for x, text in [(40, row)] if isinstance(row, str) else row:
                raw = text.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
                body += b"BT /F1 8 Tf 1 0 0 1 %d %d Tm (%s) Tj ET\n" % (x, y, raw)
        objects.append(b"<< /Length %d >>\nstream\n" % len(body) + body + b"endstream")
        kids.append(b"%d 0 R" % (len(objects) + 1))
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 820] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % len(objects))
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    out, places = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, item)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % at for at in places)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
