#!/usr/bin/env python3
"""Read positioned words and drawn lines from a published PDF, using only the standard library.

Covers what the source's documents use: Flate streams, object streams, simple and Type0 fonts
with ToUnicode maps. Anything it cannot read raises PdfError or becomes U+FFFD, never a guess.
"""
from __future__ import annotations

import re
import zlib

WHITE, DELIM = b"\x00\t\n\x0c\r ", b"()<>[]{}/%"
TOKEN = re.compile(rb"[^\x00\t\n\x0c\r ()<>\[\]{}/%]+")
SPACE = re.compile(rb"(?:[\x00\t\n\x0c\r ]+|%[^\r\n]*)*")
MAX_STREAM = 40_000_000
NAMED = {"space": " ", "nbspace": " ", "hyphen": "-", "endash": "–", "emdash": "—", "quoteright": "’", "quoteleft": "‘",
         "quotedblleft": "“", "quotedblright": "”", "bullet": "•", "fi": "fi", "fl": "fl", "ff": "ff", "ffi": "ffi",
         "macron": "¯", "amacron": "ā", "emacron": "ē", "imacron": "ī", "omacron": "ō", "umacron": "ū",
         "Amacron": "Ā", "Emacron": "Ē", "Imacron": "Ī", "Omacron": "Ō", "Umacron": "Ū"}


class PdfError(ValueError):
    pass


class Name(str):
    pass


class Op(str):
    pass


class Ref(int):
    pass


class Stream:
    def __init__(self, meta, raw):
        self.meta, self.raw = meta, raw


class Lexer:
    def __init__(self, data, pos=0):
        self.data, self.pos = data, pos

    def next(self):
        data = self.data
        self.pos = SPACE.match(data, self.pos).end()
        if self.pos >= len(data):
            return None
        byte = data[self.pos]
        match = TOKEN.match(data, self.pos)
        if match:
            self.pos, word = match.end(), match[0]
            try:
                return float(word) if b"." in word else int(word)
            except ValueError:
                return {b"true": True, b"false": False}.get(word, Op(word.decode("latin1")))
        if byte == 0x2F:
            match = TOKEN.match(data, self.pos + 1)
            word = match[0] if match else b""
            self.pos += 1 + len(word)
            return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), word).decode("latin1"))
        if data[self.pos:self.pos + 2] == b"<<":
            self.pos += 2
            out = {}
            while True:
                key = self.value()
                if key is None or key == ">>":
                    return out
                out[str(key)] = self.value()
        if data[self.pos:self.pos + 2] == b">>":
            self.pos += 2
            return Op(">>")
        if byte == 0x5B:
            self.pos += 1
            items = []
            while True:
                item = self.value()
                if item is None or (isinstance(item, Op) and item == "]"):
                    return items
                items.append(item)
        if byte == 0x28:
            return self.literal()
        if byte == 0x3C:
            end = data.find(b">", self.pos)
            if end < 0:
                raise PdfError("unterminated string")
            digits = re.sub(rb"[^0-9A-Fa-f]", b"", data[self.pos:end]).decode()
            self.pos = end + 1
            return bytes.fromhex(digits + "0" * (len(digits) % 2))
        self.pos += 1
        return Op(chr(byte))

    REFERENCE = re.compile(rb"\s+\d+\s+R(?![A-Za-z0-9])")

    def value(self):
        item = self.next()
        if type(item) is int:
            match = self.REFERENCE.match(self.data, self.pos)
            if match:
                self.pos = match.end()
                return Ref(item)
        return item

    ESCAPES = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}

    def literal(self):
        data, out, level = self.data, bytearray(), 1
        self.pos += 1
        while self.pos < len(data):
            byte = data[self.pos]
            self.pos += 1
            if byte == 0x5C:
                match = re.compile(rb"[0-7]{1,3}").match(data, self.pos)
                if match:
                    out.append(int(match[0], 8) & 255)
                    self.pos = match.end()
                    continue
                code = data[self.pos]
                self.pos += 1
                if code == 13 and data[self.pos:self.pos + 1] == b"\n":
                    self.pos += 1
                if code not in (10, 13):
                    out.append(self.ESCAPES.get(code, code))
                continue
            level += (byte == 0x28) - (byte == 0x29)
            if not level:
                return bytes(out)
            out.append(byte)
        raise PdfError("unterminated string")


def inflate(data, params):
    try:
        worker = zlib.decompressobj()
        out = worker.decompress(data, MAX_STREAM)
    except zlib.error as exc:
        raise PdfError(f"damaged PDF stream: {exc}") from None
    if worker.unconsumed_tail or not worker.eof:
        raise PdfError("PDF stream is truncated or too large")
    if params.get("Predictor", 1) < 10:
        return out
    width, step = params.get("Columns", 1), max(1, params.get("Colors", 1))
    width *= step
    rows, above = bytearray(), bytearray(width)
    for start in range(0, len(out), width + 1):
        kind, row = out[start], bytearray(out[start + 1:start + 1 + width])
        for i in range(len(row)):
            left, corner = (row[i - step], above[i - step]) if i >= step else (0, 0)
            if kind == 1:
                row[i] = (row[i] + left) & 255
            elif kind == 2:
                row[i] = (row[i] + above[i]) & 255
            elif kind == 3:
                row[i] = (row[i] + (left + above[i]) // 2) & 255
            elif kind == 4:
                guess = left + above[i] - corner
                row[i] = (row[i] + min((abs(guess - left), 0, left), (abs(guess - above[i]), 1, above[i]),
                                       (abs(guess - corner), 2, corner))[2]) & 255
        rows += row
        above = row
    return bytes(rows)


class Document:
    def __init__(self, data):
        if not data.lstrip().startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            raise PdfError("not a complete PDF")
        self.objects, self.root = {}, None
        packed, pos = [], 0
        pattern = re.compile(rb"(?<![0-9])(\d+)\s+\d+\s+obj\b|\btrailer\b")
        while match := pattern.search(data, pos):
            lexer = Lexer(data, match.end())
            value = lexer.value()
            pos = max(lexer.pos, match.end())
            if match[1] is None:
                self.trailer(value)
                continue
            if isinstance(value, dict) and (start := re.compile(rb"\s*stream(\r\n|\n|\r)").match(data, pos)):
                size = value.get("Length")
                end = start.end() + size if type(size) is int else -1
                if end < 0 or not re.compile(rb"\s*endstream").match(data, end):
                    end = data.find(b"endstream", start.end())
                    if end < 0:
                        raise PdfError("the PDF is truncated")
                value, pos = Stream(value, data[start.end():end]), end
                if value.meta.get("Type") == "XRef":
                    self.trailer(value.meta)
                elif value.meta.get("Type") == "ObjStm":
                    packed.append(value)
            self.objects[int(match[1])] = value
        for stream in packed:
            body, first = self.bytes(stream), self.get(stream.meta["First"])
            index = Lexer(body)
            pairs = [(index.next(), index.next()) for _ in range(self.get(stream.meta["N"]))]
            for number, offset in pairs:
                self.objects.setdefault(number, Lexer(body, first + offset).value())
        if self.root is None:
            raise PdfError("the PDF has no catalogue")
        self.fonts = {}

    def trailer(self, meta):
        if isinstance(meta, dict):
            if "Encrypt" in meta:
                raise PdfError("the PDF is encrypted")
            self.root = meta.get("Root", self.root)

    def get(self, value):
        for _ in range(20):
            if not isinstance(value, Ref):
                return value
            value = self.objects.get(int(value))
        raise PdfError("circular PDF reference")

    def bytes(self, stream):
        filters, params = self.get(stream.meta.get("Filter")), self.get(stream.meta.get("DecodeParms"))
        filters = filters if isinstance(filters, list) else [filters] if filters else []
        params = params if isinstance(params, list) else [params] * len(filters)
        data = stream.raw
        for name, options in zip(filters, params):
            if name != "FlateDecode":
                raise PdfError(f"unsupported PDF filter {name}")
            data = inflate(data, self.get(options) or {})
        return data

    def pages(self):
        found = []

        def walk(node, inherited, depth):
            node = self.get(node)
            if not isinstance(node, dict) or depth > 30:
                raise PdfError("damaged page tree")
            keep = {**inherited, **{k: node[k] for k in ("Resources", "MediaBox") if k in node}}
            if "Kids" in node:
                for kid in self.get(node["Kids"]):
                    walk(kid, keep, depth + 1)
            else:
                found.append({**keep, **node})
        walk(self.get(self.root)["Pages"], {}, 0)
        return found

    def font(self, ref):
        key = int(ref) if isinstance(ref, Ref) else id(ref)
        if key not in self.fonts:
            self.fonts[key] = Font(self, self.get(ref))
        return self.fonts[key]


class Font:
    def __init__(self, doc, meta):
        self.wide = meta.get("Subtype") == "Type0"
        self.map, self.widths, self.default = {}, {}, 0.5
        encoding = doc.get(meta.get("Encoding"))
        if self.wide:
            child = doc.get(doc.get(meta["DescendantFonts"])[0])
            self.default = doc.get(child.get("DW", 1000)) / 1000
            items, i = doc.get(child.get("W")) or [], 0
            while i < len(items):
                second = doc.get(items[i + 1])
                if isinstance(second, list):
                    self.widths.update((items[i] + n, doc.get(w) / 1000) for n, w in enumerate(second))
                    i += 2
                else:
                    self.widths.update((c, items[i + 2] / 1000) for c in range(items[i], second + 1))
                    i += 3
        else:
            first = doc.get(meta.get("FirstChar", 0))
            scale = 1000 if meta.get("Subtype") != "Type3" else 1 / (doc.get(meta["FontMatrix"])[0] or .001)
            self.widths = {first + n: doc.get(w) / scale for n, w in enumerate(doc.get(meta.get("Widths")) or [])}
            base = encoding.get("BaseEncoding") if isinstance(encoding, dict) else encoding
            table = "mac_roman" if base == "MacRomanEncoding" else "cp1252"
            if base or not isinstance(encoding, dict):
                self.map = {c: bytes([c]).decode(table, "replace") for c in range(32, 256)}
            else:
                self.map = {c: chr(c) for c in range(32, 127)}
            if isinstance(encoding, dict):
                code = 0
                for item in doc.get(encoding.get("Differences")) or []:
                    if isinstance(item, Name):
                        glyph = re.fullmatch(r"uni([0-9A-Fa-f]{4})", item)
                        named = NAMED.get(item) or (chr(int(glyph[1], 16)) if glyph else None)
                        if named or len(item) == 1:
                            self.map[code] = named or str(item)
                        elif code not in self.map:
                            self.map[code] = "\ufffd"
                        code += 1
                    else:
                        code = item
        unicode_map = doc.get(meta.get("ToUnicode"))
        if isinstance(unicode_map, Stream):
            self.read_map(doc.bytes(unicode_map))

    def read_map(self, data):
        def text(raw):
            return raw.decode("utf-16-be", "replace") if len(raw) > 1 else raw.decode("latin1")
        lexer, stack = Lexer(data), []
        while (item := lexer.next()) is not None:
            if not isinstance(item, Op):
                stack.append(item)
                continue
            if item == "endbfchar":
                for code, value in zip(stack[::2], stack[1::2]):
                    self.map[int.from_bytes(code, "big")] = text(value)
            elif item == "endbfrange":
                for low, high, value in zip(stack[::3], stack[1::3], stack[2::3]):
                    low, high = int.from_bytes(low, "big"), int.from_bytes(high, "big")
                    if high - low > 65535:
                        raise PdfError("damaged character map")
                    for n in range(high - low + 1):
                        if isinstance(value, list):
                            self.map[low + n] = text(value[n]) if n < len(value) else "\ufffd"
                        else:
                            last = int.from_bytes(value[-2:], "big") + n
                            self.map[low + n] = text(value[:-2] + (last & 65535).to_bytes(2, "big"))
            stack = []

    def codes(self, raw):
        return [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw) - 1, 2)] if self.wide else raw


def times(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


class Page:
    """Glyphs as (x, y, x end, size, text) and drawn boxes as (x0, y0, x1, y1), y measured upwards."""

    def __init__(self, doc, meta):
        self.doc, self.glyphs, self.boxes = doc, [], []
        content = doc.get(meta.get("Contents"))
        streams = content if isinstance(content, list) else [content] if content else []
        body = b"\n".join(doc.bytes(doc.get(s)) for s in streams)
        self.run(body, doc.get(meta.get("Resources")) or {}, (1, 0, 0, 1, 0, 0), 0)

    def run(self, body, resources, ctm, depth):
        doc, lexer, stack, saved = self.doc, Lexer(body), [], []
        fonts, forms = doc.get(resources.get("Font")) or {}, doc.get(resources.get("XObject")) or {}
        font, size, chars, words, scale, leading, rise = None, 0, 0, 0, 1, 0, 0
        tm = line = (1, 0, 0, 1, 0, 0)
        path, point = [], None

        def show(raw):
            nonlocal tm
            if font is None:
                raise PdfError("text without a font")
            for code in font.codes(raw):
                width = font.widths.get(code, font.default)
                at = times((size * scale, 0, 0, size, 0, rise), times(tm, ctm))
                self.glyphs.append((at[4], at[5], at[4] + at[0] * width, abs(at[3]) or abs(at[1]), font.map.get(code, "\ufffd")))
                step = (width * size + chars + (words if code == 32 and not font.wide else 0)) * scale
                tm = times((1, 0, 0, 1, step, 0), tm)

        while (item := lexer.next()) is not None:
            if not isinstance(item, Op):
                stack.append(item)
                continue
            op, a = str(item), stack
            stack = []
            if op == "Tj" or op == "'":
                if op == "'":
                    tm = line = times((1, 0, 0, 1, 0, -leading), line)
                show(a[-1])
            elif op == "TJ":
                for part in a[-1]:
                    if isinstance(part, bytes):
                        show(part)
                    else:
                        tm = times((1, 0, 0, 1, -part / 1000 * size * scale, 0), tm)
            elif op == "Tf":
                font, size = doc.font(fonts[a[0]]), a[1]
            elif op == "Tm":
                tm = line = tuple(a)
            elif op in ("Td", "TD"):
                if op == "TD":
                    leading = -a[1]
                tm = line = times((1, 0, 0, 1, a[0], a[1]), line)
            elif op == "T*":
                tm = line = times((1, 0, 0, 1, 0, -leading), line)
            elif op == "BT":
                tm = line = (1, 0, 0, 1, 0, 0)
            elif op == "Tc":
                chars = a[0]
            elif op == "Tw":
                words = a[0]
            elif op == "Tz":
                scale = a[0] / 100
            elif op == "TL":
                leading = a[0]
            elif op == "Ts":
                rise = a[0]
            elif op == "q":
                saved.append((ctm, font, size, chars, words, scale, leading, rise))
            elif op == "Q" and saved:
                ctm, font, size, chars, words, scale, leading, rise = saved.pop()
            elif op == "cm":
                ctm = times(tuple(a), ctm)
            elif op == "re":
                path.append((a[0], a[1], a[0] + a[2], a[1] + a[3]))
            elif op == "m":
                point = a[-2:]
            elif op == "l" and point:
                path.append((*point, *a[-2:]))
                point = a[-2:]
            elif op in ("f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "n"):
                if op != "n":
                    for x0, y0, x1, y1 in path:
                        p, q = times((1, 0, 0, 1, x0, y0), ctm), times((1, 0, 0, 1, x1, y1), ctm)
                        self.boxes.append((min(p[4], q[4]), min(p[5], q[5]), max(p[4], q[4]), max(p[5], q[5])))
                path, point = [], None
            elif op == "Do" and depth < 8:
                form = doc.get(forms.get(a[0]))
                if isinstance(form, Stream) and form.meta.get("Subtype") == "Form":
                    matrix = tuple(doc.get(form.meta.get("Matrix")) or (1, 0, 0, 1, 0, 0))
                    self.run(doc.bytes(form), doc.get(form.meta.get("Resources")) or resources, times(matrix, ctm), depth + 1)
            elif op == "BI":
                end = re.compile(rb"\sEI(?=\s)").search(body, lexer.pos)
                if not end:
                    raise PdfError("damaged inline image")
                lexer.pos = end.end()

    def lines(self, x0=float("-inf"), x1=float("inf"), y0=float("-inf"), y1=float("inf"), slack=2.5):
        """Text lines from top to bottom as (y, x, text), for glyphs that start inside the box."""
        rows = []
        for glyph in sorted((g for g in self.glyphs if x0 <= g[0] < x1 and y0 <= g[1] < y1), key=lambda g: -g[1]):
            if rows and rows[-1][0] - glyph[1] <= slack:
                rows[-1][1].append(glyph)
            else:
                rows.append((glyph[1], [glyph]))
        out = []
        for y, glyphs in rows:
            glyphs.sort(key=lambda g: g[0])
            text, end = "", None
            for x, _, stop, size, char in glyphs:
                if end is not None and x - end > size * .18 and not text.endswith(" ") and char != " ":
                    text += " "
                text += char
                end = max(stop, end or stop)
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                out.append((y, next(g[0] for g in glyphs if g[4].strip()), text))
        return out
