#!/usr/bin/env python3
"""Read positioned text from a PDF label, or say that it cannot be read.

A small stdlib reader for the PDFs published on the ACVM register. It never
guesses: characters without a published Unicode mapping, scanned pages, OCR
layers and encrypted files are reported as unreadable instead of approximated.
Text counts as visible only when that can be shown. Each row says why if any of
its letters are clipped, painted over, too faint or the colour of their background.
"""
from __future__ import annotations

import re
import zlib
from typing import Any, Callable

MAX_STREAM = 40_000_000
MAX_PAGES = 200
UNMAPPED = "�"
# A gap this wide (in font sizes) means a separate column or table cell.
CELL_GAP = 1.6
CELL = " | "
OVERPRINT = 0.1  # share of a letter that another letter in a different colour may cover
CROWDED = 0.3  # the same for letters of one colour, which often touch when set tightly
MOSTLY_CLEAR = 0.2  # share of a letter that a see-through picture may cover
SQUARE = 50  # page squares used to find the text under a shape

WHITESPACE = b"\x00\t\n\x0c\r "
DELIMITERS = b"()<>[]{}/%"
GLYPHS = {
    **{c: c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"},
    "space": " ", "nbspace": " ", "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "period": ".", "comma": ",",
    "colon": ":", "semicolon": ";", "hyphen": "-", "minus": "−", "endash": "–", "emdash": "—",
    "parenleft": "(", "parenright": ")", "bracketleft": "[", "bracketright": "]", "slash": "/",
    "percent": "%", "ampersand": "&", "at": "@", "plus": "+", "equal": "=", "asterisk": "*",
    "quotesingle": "'", "quotedbl": '"', "quoteleft": "‘", "quoteright": "’",
    "quotedblleft": "“", "quotedblright": "”", "bullet": "•", "degree": "°",
    "less": "<", "greater": ">", "lessequal": "≤", "greaterequal": "≥", "question": "?",
    "exclam": "!", "numbersign": "#", "dollar": "$", "underscore": "_", "bar": "|", "asciitilde": "~",
    "registered": "®", "trademark": "™", "copyright": "©", "fi": "fi", "fl": "fl",
    "ff": "ff", "ffi": "ffi", "ffl": "ffl", "mu": "µ", "multiply": "×", "ellipsis": "…",
    "onehalf": "½", "onequarter": "¼", "threequarters": "¾", "eacute": "é",
    "twosuperior": "²", "threesuperior": "³", "onesuperior": "¹", "periodcentered": "·",
    "backslash": "\\", "asciicircum": "^", "grave": "`", "braceleft": "{", "braceright": "}",
}


class PdfError(ValueError):
    """The PDF cannot be read safely."""


class Name(str):
    pass


class Ref(tuple):
    pass


class Op(str):
    pass


class Stream:
    def __init__(self, meta: dict, raw: bytes, complete: bool = False):
        # complete: the bytes match the published /Length exactly.
        self.meta, self.raw, self.complete = meta, raw, complete


class Lexer:
    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def skip(self) -> None:
        data, size = self.data, len(self.data)
        while self.pos < size:
            byte = data[self.pos]
            if byte in WHITESPACE:
                self.pos += 1
            elif byte == 0x25:
                while self.pos < size and data[self.pos] not in b"\r\n":
                    self.pos += 1
            else:
                return

    def next(self, depth: int = 0) -> Any:
        """Return the next object. Operators and closing brackets are `Op`."""
        if depth > 60:
            raise PdfError("PDF objects are nested too deeply")
        self.skip()
        data = self.data
        if self.pos >= len(data):
            return None
        two = data[self.pos:self.pos + 2]
        byte = data[self.pos:self.pos + 1]
        if two == b"<<":
            self.pos += 2
            result: dict[str, Any] = {}
            while True:
                key = self.next(depth + 1)
                if key is None or (isinstance(key, Op) and key == ">>"):
                    return result
                value = self.value(depth + 1)
                if isinstance(value, Op) and value == ">>":
                    return result
                result[str(key)] = value
        if two == b">>":
            self.pos += 2
            return Op(">>")
        if byte == b"[":
            self.pos += 1
            items: list[Any] = []
            while True:
                item = self.value(depth + 1)
                if item is None or (isinstance(item, Op) and item == "]"):
                    return items
                items.append(item)
        if byte in (b"]", b"{", b"}", b")"):
            self.pos += 1
            return Op(byte.decode())
        if byte == b"(":
            return self.literal()
        if byte == b"<":
            end = data.find(b">", self.pos)
            if end < 0:
                raise PdfError("unterminated hexadecimal string")
            digits = re.sub(rb"[^0-9A-Fa-f]", b"", data[self.pos + 1:end]).decode()
            self.pos = end + 1
            return bytes.fromhex(digits + "0" * (len(digits) % 2))
        if byte == b">":
            self.pos += 1
            return Op(">")
        start = self.pos
        self.pos += 1
        while self.pos < len(data) and data[self.pos] not in WHITESPACE and data[self.pos] not in DELIMITERS:
            self.pos += 1
        word = data[start:self.pos]
        if byte == b"/":
            return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), word[1:]).decode("latin1"))
        if re.fullmatch(rb"[+-]?\d+", word):
            return int(word)
        if re.fullmatch(rb"[+-]?(?:\d+\.\d*|\.\d+)", word):
            return float(word)
        return {b"true": True, b"false": False}.get(word, Op(word.decode("latin1")))

    def value(self, depth: int = 0) -> Any:
        """Like next(), but joins `12 0 R` into a reference."""
        item = self.next(depth)
        if type(item) is int and item >= 0:
            saved = self.pos
            match = re.compile(rb"\s+(\d+)\s+R(?![A-Za-z0-9])").match(self.data, saved)
            if match:
                self.pos = match.end()
                return Ref((item, int(match[1])))
        return item

    def literal(self) -> bytes:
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
                escaped = data[self.pos:self.pos + 1]
                self.pos += 1
                if escaped == b"\r" and data[self.pos:self.pos + 1] == b"\n":
                    self.pos += 1
                out += {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
                        b"\r": b"", b"\n": b""}.get(escaped, escaped)
            elif byte == 0x28:
                level += 1
                out.append(byte)
            elif byte == 0x29:
                level -= 1
                if not level:
                    return bytes(out)
                out.append(byte)
            else:
                out.append(byte)
        raise PdfError("unterminated string")


def _predict(data: bytes, params: dict) -> bytes:
    predictor = params.get("Predictor", 1)
    if predictor == 1:
        return data
    if predictor < 10:
        raise PdfError("unsupported stream predictor")
    size = max(1, params.get("Colors", 1) * params.get("BitsPerComponent", 8) // 8)
    width = (params.get("Columns", 1) * params.get("Colors", 1) * params.get("BitsPerComponent", 8) + 7) // 8
    out, previous = bytearray(), bytearray(width)
    for start in range(0, len(data), width + 1):
        kind, row = data[start], bytearray(data[start + 1:start + 1 + width])
        for i in range(len(row)):
            left = row[i - size] if i >= size else 0
            up, corner = previous[i], previous[i - size] if i >= size else 0
            if kind == 1:
                row[i] = (row[i] + left) & 255
            elif kind == 2:
                row[i] = (row[i] + up) & 255
            elif kind == 3:
                row[i] = (row[i] + (left + up) // 2) & 255
            elif kind == 4:
                guess = left + up - corner
                near = min((abs(guess - left), 0, left), (abs(guess - up), 1, up), (abs(guess - corner), 2, corner))[2]
                row[i] = (row[i] + near) & 255
        out += row
        previous = row + bytearray(width - len(row))
    return bytes(out)


class Document:
    def __init__(self, data: bytes):
        if not data.lstrip()[:5] == b"%PDF-":
            raise PdfError("the file is not a PDF")
        self.objects: dict[int, Any] = {}
        self.root: Any = None
        self._scan(data)
        if self.root is None:
            raise PdfError("the PDF has no document catalogue")

    def _scan(self, data: bytes) -> None:
        # Walk objects in file order so a later (incremental) revision wins.
        pattern = re.compile(rb"(?<![0-9])(\d+)\s+(\d+)\s+obj\b|\btrailer\b")
        packed: list[tuple[int, Stream]] = []
        order: dict[int, int] = {}
        pos = 0
        while True:
            match = pattern.search(data, pos)
            if not match:
                break
            lexer = Lexer(data, match.end())
            value = lexer.value()
            pos = max(lexer.pos, match.end())
            if match[1] is None:
                self._trailer(value)
                continue
            if isinstance(value, dict):
                start = re.compile(rb"\s*stream(\r\n|\n|\r)").match(data, lexer.pos)
                if start:
                    length = value.get("Length")
                    end = start.end() + length if type(length) is int else -1
                    exact = end >= 0 and bool(re.compile(rb"\s*endstream").match(data, end))
                    if not exact:
                        end = data.find(b"endstream", start.end())
                        if end < 0:
                            raise PdfError("the PDF is truncated")
                    value = Stream(value, data[start.end():end], exact)
                    pos = end
                    if value.meta.get("Type") == "XRef":
                        self._trailer(value.meta)
                    if value.meta.get("Type") == "ObjStm":
                        packed.append((match.start(), value))
            self.objects[int(match[1])] = value
            order[int(match[1])] = match.start()
        for where, stream in packed:
            body = self.decode(stream)
            first, count = self.get(stream.meta.get("First")), self.get(stream.meta.get("N"))
            header = [int(x) for x in body[:first].split()[:2 * count]]
            for number, offset in zip(header[::2], header[1::2]):
                if order.get(number, -1) <= where:
                    self.objects[number] = Lexer(body, first + offset).value()
                    order[number] = where

    def _trailer(self, value: Any) -> None:
        if isinstance(value, dict):
            if "Encrypt" in value:
                raise PdfError("the PDF is encrypted")
            if "Root" in value:
                self.root = value["Root"]

    def get(self, value: Any) -> Any:
        for _ in range(20):
            if not isinstance(value, Ref):
                return value
            value = self.objects.get(value[0])
        raise PdfError("circular PDF reference")

    def map(self, value: Any) -> dict:
        value = self.get(value)
        value = value.meta if isinstance(value, Stream) else value
        return value if isinstance(value, dict) else {}

    def list(self, value: Any) -> list:
        value = self.get(value)
        return value if isinstance(value, list) else [] if value is None or isinstance(value, Op) else [value]

    def decode(self, stream: Stream) -> bytes:
        data = stream.raw
        params = self.list(stream.meta.get("DecodeParms"))
        for index, name in enumerate(self.list(stream.meta.get("Filter"))):
            name = self.get(name)
            if name in ("FlateDecode", "Fl"):
                decoder = zlib.decompressobj()
                try:
                    data = decoder.decompress(data, MAX_STREAM)
                except zlib.error as exc:
                    raise PdfError("a PDF stream is damaged") from exc
                if decoder.unconsumed_tail:
                    raise PdfError("a PDF stream is too large")
                if not decoder.eof and not stream.complete:
                    raise PdfError("a PDF stream is truncated")
                data = _predict(data, {k: self.get(v) for k, v in self.map(params[index] if index < len(params) else None).items()})
            else:
                raise PdfError(f"unsupported PDF filter {name}")
        return data

    def pages(self) -> list[dict]:
        found: list[dict] = []
        seen: set[int] = set()

        def walk(node: Any, inherited: dict) -> None:
            if isinstance(node, Ref):
                if node[0] in seen:
                    raise PdfError("the PDF page tree repeats a page")
                seen.add(node[0])
            page = self.map(node)
            merged = {**inherited, **{k: page[k] for k in ("Resources", "MediaBox", "CropBox") if k in page}}
            if "Kids" in page:
                for kid in self.list(page["Kids"]):
                    walk(kid, merged)
            elif page:
                found.append({**merged, **page})
            else:
                raise PdfError("a PDF page is missing")
            if len(found) > MAX_PAGES:
                raise PdfError(f"the PDF has more than {MAX_PAGES} pages")

        walk(self.map(self.root).get("Pages"), {})
        if not found:
            raise PdfError("the PDF has no pages")
        return found


    def hidden_layers(self) -> set:
        """Object numbers of layers that a PDF viewer leaves out by default."""
        settings = self.map(self.map(self.map(self.root).get("OCProperties")).get("D"))
        if self.get(settings.get("BaseState")) == "OFF":
            raise PdfError("the PDF hides its layers by default")
        return {ref[0] for ref in self.list(settings.get("OFF")) if isinstance(ref, Ref)}


MARKUP = {"FreeText", "Line", "Square", "Circle", "Polygon", "PolyLine", "Highlight", "Underline", "Squiggly", "StrikeOut", "Stamp", "Caret", "Ink", "Redact"}


class Font:
    def __init__(self, doc: Document, spec: dict):
        self.wide = doc.get(spec.get("Subtype")) == "Type0"
        self.map: dict[int, str] = {}
        self.widths: dict[int, float] = {}
        self.default = 0.5
        unicode_map = doc.get(spec.get("ToUnicode"))
        if self.wide:
            child = doc.map(doc.list(spec.get("DescendantFonts"))[0]) if doc.list(spec.get("DescendantFonts")) else {}
            if doc.get(spec.get("Encoding")) != "Identity-H":
                unicode_map = None  # code widths are unknown, so the text is unreadable
            self.default = doc.get(child.get("DW", 1000)) / 1000
            entries = [doc.get(x) for x in doc.list(child.get("W"))]
            i = 0
            while i + 1 < len(entries):
                if isinstance(entries[i + 1], list):
                    for k, width in enumerate(entries[i + 1]):
                        self.widths[entries[i] + k] = doc.get(width) / 1000
                    i += 2
                else:
                    if i + 2 >= len(entries):
                        break
                    for code in range(entries[i], min(entries[i + 1], entries[i] + 65535) + 1):
                        self.widths[code] = entries[i + 2] / 1000
                    i += 3
        else:
            scale = 0.001
            if doc.get(spec.get("Subtype")) == "Type3":
                scale = abs(doc.get(doc.list(spec.get("FontMatrix"))[0])) if spec.get("FontMatrix") else 0.001
            first = doc.get(spec.get("FirstChar")) or 0
            for k, width in enumerate(doc.list(spec.get("Widths"))):
                self.widths[first + k] = doc.get(width) * scale
            self._simple(doc, spec)
        if isinstance(unicode_map, Stream):
            self._cmap(doc.decode(unicode_map))

    def _simple(self, doc: Document, spec: dict) -> None:
        encoding = doc.get(spec.get("Encoding"))
        base = encoding if isinstance(encoding, Name) else doc.get(encoding.get("BaseEncoding")) if isinstance(encoding, dict) else None
        flags = doc.get(doc.map(spec.get("FontDescriptor")).get("Flags")) or 0
        codec = {"WinAnsiEncoding": "cp1252", "MacRomanEncoding": "mac_roman"}.get(base)
        if codec:
            for code in range(32, 256):
                try:
                    self.map[code] = bytes([code]).decode(codec)
                except UnicodeDecodeError:
                    pass
            self.map[0xA0], self.map[0xAD] = (" ", "-") if codec == "cp1252" else (self.map[0xA0], self.map[0xAD])
        elif not flags & 4:
            # Standard encoding and ASCII agree on these codes.
            self.map = {code: chr(code) for code in range(32, 127) if code not in (39, 96)}
        if isinstance(encoding, dict):
            code = 0
            for item in doc.list(encoding.get("Differences")):
                item = doc.get(item)
                if type(item) is int:
                    code = item
                elif isinstance(item, Name):
                    match = re.fullmatch(r"(?:uni|u)([0-9A-F]{4,6})", item)
                    glyph = chr(int(match[1], 16)) if match else GLYPHS.get(item)
                    self.map.pop(code, None)
                    if glyph:
                        self.map[code] = glyph
                    code += 1

    def _cmap(self, data: bytes) -> None:
        lexer, stack = Lexer(data), []

        def text(raw: bytes) -> str:
            return raw.decode("utf-16-be", "replace")

        while (token := lexer.next()) is not None:
            if not isinstance(token, Op):
                stack.append(token)
                continue
            if token == "endbfchar":
                for code, target in zip(stack[::2], stack[1::2]):
                    if isinstance(code, bytes) and isinstance(target, bytes):
                        self.map[int.from_bytes(code, "big")] = text(target)
            elif token == "endbfrange":
                for low, high, target in zip(stack[::3], stack[1::3], stack[2::3]):
                    if not isinstance(low, bytes) or not isinstance(high, bytes):
                        continue
                    a, b = int.from_bytes(low, "big"), int.from_bytes(high, "big")
                    for offset, code in enumerate(range(a, min(b, a + 65535) + 1)):
                        if isinstance(target, list):
                            if offset < len(target) and isinstance(target[offset], bytes):
                                self.map[code] = text(target[offset])
                        elif isinstance(target, bytes) and target:
                            final = int.from_bytes(target[-2:], "big") + offset
                            self.map[code] = text(target[:-2] + (final & 0xFFFF).to_bytes(2, "big"))
            stack = []

    def read(self, raw: bytes) -> list[tuple[str, float, bool]]:
        codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)] if self.wide else list(raw)
        out = []
        for code in codes:
            char = self.map.get(code, UNMAPPED)
            if not char or any(ord(c) < 32 and c not in "\t\r\n" or 0xE000 <= ord(c) <= 0xF8FF for c in char):
                char = UNMAPPED
            out.append((re.sub(r"[\t\r\n ]", " ", char), self.widths.get(code, self.default), not self.wide and code == 32))
        return out


def _times(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
LETTER = (0, 0, 612, 792)  # what viewers assume when a page states no size
WHITE = (1.0, 1.0, 1.0)
INSIDE, OUTSIDE, UNSURE = "inside", "outside", "unsure"


class Shape:
    """A filled or clipping area on the page. Answers whether a box is inside it, outside it, or unsure."""

    def __init__(self, paths: list[list[tuple]], even_odd: bool = False):
        # Each path is a list of steps; a step is its end point, or the three points of a curve.
        self.even_odd = even_odd
        self.edges: list[tuple] = []  # start, end, and the box that holds the whole step
        for path in paths:
            here = path[0][-1]
            for step in [*path[1:], (path[0][-1],)]:
                points = [here, *step]
                xs, ys = [p[0] for p in points], [p[1] for p in points]
                self.edges.append((here, step[-1], (min(xs), min(ys), max(xs), max(ys)), len(step) > 1))
                here = step[-1]
        boxes = [e[2] for e in self.edges]
        self.box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None
        corners = {(x, y) for x in (self.box[0], self.box[2]) for y in (self.box[1], self.box[3])} if self.box else set()
        self.rectangle = len(paths) == 1 and len(paths[0]) in (4, 5) and {e[0] for e in self.edges} == corners and all(
            a[0] == b[0] or a[1] == b[1] for a, b, _, _ in self.edges)

    def holds(self, box: tuple) -> str:
        if self.box is None:
            return UNSURE
        if apart(box, self.box):
            return OUTSIDE
        if self.rectangle:
            return INSIDE if within(box, self.box) else UNSURE
        x, y, winding = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, 0
        for a, b, around, curved in self.edges:
            if not apart(box, around) and (curved or crosses(a, b, box)):
                return UNSURE
            # A curve stays inside `around`, clear of the box, so its chord winds the same way.
            if (a[1] <= y) != (b[1] <= y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                winding += 1 if b[1] > a[1] else -1
        return INSIDE if (winding % 2 if self.even_odd else winding) else OUTSIDE


NOWHERE_SURE = Shape([])  # a clip that cannot be worked out


def apart(a: tuple, b: tuple) -> bool:
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def within(a: tuple, b: tuple) -> bool:
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def crosses(a: tuple, b: tuple, box: tuple) -> bool:
    """Does the line from a to b pass through the box?"""
    low, high = 0.0, 1.0
    for start, step, least, most in ((a[0], b[0] - a[0], box[0], box[2]), (a[1], b[1] - a[1], box[1], box[3])):
        if not step:
            if not least < start < most:
                return False
            continue
        one, two = sorted(((least - start) / step, (most - start) / step))
        low, high = max(low, one), min(high, two)
    return low < high


def place(point: tuple, ctm: tuple) -> tuple:
    return (point[0] * ctm[0] + point[1] * ctm[2] + ctm[4], point[0] * ctm[1] + point[1] * ctm[3] + ctm[5])


def quad(box: Any, ctm: tuple) -> list[tuple]:
    x0, y0, x1, y1 = box
    return [(place(p, ctm),) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def share(box: tuple, other: tuple) -> float:
    """How much of the box the other box covers, from 0 to 1."""
    wide, high = min(box[2], other[2]) - max(box[0], other[0]), min(box[3], other[3]) - max(box[1], other[1])
    return wide * high / ((box[2] - box[0]) * (box[3] - box[1])) if wide > 0 and high > 0 else 0.0


def ruled(shape: Shape, margin: float, box: tuple) -> bool:
    """Does one straight stroke of a thick line cover the whole box?"""
    for a, b, _, curved in shape.edges:
        long = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        if curved or not long:
            continue
        x, y = (a[1] - b[1]) / long * margin, (b[0] - a[0]) / long * margin
        if Shape([[((a[0] + x, a[1] + y),), ((b[0] + x, b[1] + y),), ((b[0] - x, b[1] - y),), ((a[0] - x, a[1] - y),)]]).holds(box) == INSIDE:
            return True
    return False


def alike(one: Any, two: Any) -> bool:
    """Are two colours too close to tell apart? An unknown colour is never alike."""
    if isinstance(one, tuple) and isinstance(two, tuple):
        return max(abs(a - b) for a, b in zip(one, two)) < 0.12
    return one is not None and one == two


def inline_image(body: bytes, lexer: Lexer) -> tuple[Stream, int]:
    """An image written straight into the page, with its short names spelled out, and where it ends."""
    names = {"W": "Width", "H": "Height", "BPC": "BitsPerComponent", "D": "Decode", "IM": "ImageMask", "F": "Filter", "DP": "DecodeParms"}
    meta: dict[str, Any] = {}
    while not isinstance(key := lexer.next(), Op):
        if key is None:
            raise PdfError("unterminated inline image")
        meta[names.get(key, key)] = lexer.next()
    if key != "ID":
        raise PdfError("an inline image cannot be read")
    start, wide, high = lexer.pos + 1, meta.get("Width"), meta.get("Height")
    ending = re.compile(rb"\s*EI(?=\s|$)")
    if meta.get("ImageMask") is True and "Filter" not in meta and type(wide) is int and type(high) is int:
        # The size is known, so bytes that happen to spell EI cannot end it early.
        size = (wide + 7) // 8 * high
        end = ending.match(body, start + size)
        if end:
            return Stream(meta, body[start:start + size], True), end.end()
    end = re.compile(rb"\sEI(?=\s|$)").search(body, lexer.pos)
    if not end:
        raise PdfError("unterminated inline image")
    return Stream(meta, body[start:end.start()]), end.end()


PICTURE = 250  # square points: two or three small words, such as "MILK: 35 DAYS"
STAMP = 50000  # square points, about 10% of an A4 page
# How MPI's approval stamp is stored: the kind of picture and its width in pixels. It is always a little taller than wide.
STAMP_FILES = {("DCTDecode", 1000), ("JPXDecode", 600), ("JPXDecode", 434)}


class PageReader:
    def __init__(self, doc: Document, page: dict):
        self.doc = doc
        self.glyphs: list[tuple] = []  # direction, x, y, width, size, text
        self.boxes: list[tuple] = []  # the part of the page each glyph's strokes fill
        self.inks: list[Any] = []  # the colour of each glyph
        self.unseen: dict[int, str] = {}  # glyphs a reader may not see as text, and why
        self.nearby: dict[tuple, list[int]] = {}  # glyph numbers by page square
        self.paint: list[tuple] = []  # shape, clips, colour, stroke radius or None, solid opaque paint, see-through test
        self.images = 0
        self.pictures: list[tuple] = []  # the area of each picture that shows, in square points, and whether it is stored as MPI's stamp is
        self.invisible = False
        self.layers = doc.hidden_layers()
        notes = [doc.map(a) for a in doc.list(page.get("Annots"))]
        # Anything with its own appearance is drawn over the page too. A form field may be drawn without one.
        notes = [a for a in notes if doc.get(a.get("Subtype")) != "Popup" and (doc.get(a.get("Subtype")) in {*MARKUP, "Widget"} or "AP" in a)]
        self.markup = bool(notes)
        self.fonts: dict[int, Font] = {}
        contents = [doc.get(x) for x in doc.list(page.get("Contents"))]
        body = b"\n".join(doc.decode(x) for x in contents if isinstance(x, Stream))
        clips: tuple = ()
        for box in (page.get("MediaBox", LETTER), page.get("CropBox")):
            box = [doc.get(x) for x in doc.list(box)] if box is not LETTER else box
            if box:
                if len(box) != 4 or not all(type(x) in (int, float) for x in box):
                    raise PdfError("the page size cannot be read")
                clips = self.clip(clips, Shape([quad(box, IDENTITY)]))
        self.run(body, doc.map(page.get("Resources")), {
            "ctm": IDENTITY, "font": None, "size": 0.0, "Tc": 0.0, "Tw": 0.0, "Tz": 1.0, "TL": 0.0, "Ts": 0.0, "Tr": 0,
            "clips": clips, "w": 1.0, "fill": (0.0, 0.0, 0.0), "stroke": (0.0, 0.0, 0.0), "fill space": None, "stroke space": None,
            "ca": 1.0, "CA": 1.0, "mask": False, "blend": False, "group": (1.0, False, False), "solid stroke": True}, 0)
        for note in notes:
            self.annotate(note)

    def has_pictures(self) -> bool:
        """Do pictures, other than MPI's approval stamp, cover enough of the page to hold a few words?"""
        # The stamp is small and added to the page last. Any other picture there may hold label text.
        stamp = bool(self.pictures) and self.pictures[-1][1] and self.pictures[-1][0] < STAMP
        return sum(area for area, _ in (self.pictures[:-1] if stamp else self.pictures)) >= PICTURE

    def like_the_stamp(self, image: Any) -> bool:
        """Is this picture see-through, and of the kind and size in pixels that MPI's approval stamp is saved in?"""
        if not isinstance(image, Stream) or "SMask" not in image.meta:
            return False
        kinds = [self.doc.get(x) for x in self.doc.list(image.meta.get("Filter"))]
        width, height = self.doc.get(image.meta.get("Width")), self.doc.get(image.meta.get("Height"))
        return (len(kinds) == 1 and type(width) is int and type(height) is int
                and (str(kinds[0]), width) in STAMP_FILES and width < height <= 1.35 * width)

    def annotate(self, note: dict) -> None:
        """A comment may cross out, cover or replace the words under it, so none of those are trusted."""
        for key in ("Rect", "QuadPoints"):
            values = [self.doc.get(x) for x in self.doc.list(note.get(key))]
            if (key == "Rect" and len(values) != 4) or len(values) % 4 or not all(type(v) in (int, float) for v in values):
                raise PdfError("the page has a comment or form field whose place cannot be read")
            for start in range(0, len(values), 8):
                xs, ys = values[start:start + 8:2], values[start + 1:start + 8:2]
                area = (min(xs), min(ys), max(xs), max(ys))
                if area[0] < area[2] and area[1] < area[3]:
                    self.cover(Shape([quad(area, IDENTITY)]), (), None, opaque=False, why="under a comment or form field")

    @staticmethod
    def clip(clips: tuple, shape: Shape) -> tuple:
        """Clips only ever shrink, so rectangles collapse into one."""
        if shape.rectangle and clips and clips[-1].rectangle:
            a, b = clips[-1].box, shape.box
            both = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
            if both[0] < both[2] and both[1] < both[3]:
                return (*clips[:-1], Shape([quad(both, IDENTITY)]))
        return (*clips, shape)

    def colour(self, space: Any, values: list) -> Any:
        """Red, green and blue, or a name for an ink that cannot be converted, or None if unknown."""
        space = self.doc.get(space)
        parts = [self.doc.get(x) for x in space] if isinstance(space, list) else [space]
        kind = parts[0] if parts else None
        if kind == "ICCBased" and len(parts) > 1:
            kind = {1: "DeviceGray", 3: "DeviceRGB", 4: "DeviceCMYK"}.get(self.doc.get(self.doc.map(parts[1]).get("N")))
        if not values or not all(type(v) in (int, float) for v in values):
            return None
        if kind in ("DeviceGray", "CalGray", "G") and len(values) == 1:
            return (float(values[0]),) * 3
        if kind in ("DeviceRGB", "CalRGB", "RGB") and len(values) == 3:
            return tuple(map(float, values))
        if kind in ("DeviceCMYK", "CMYK") and len(values) == 4:
            return tuple(max(0.0, 1 - v - values[3]) for v in values[:3])
        if kind in ("Separation", "DeviceN"):
            return WHITE if not any(values) else f"{parts[1]} {values}"
        return None

    def see_through(self, image: Any, ctm: tuple, stencil: bool = False) -> Callable[[tuple], bool] | None:
        """For a stencil: is it quite clear over this box? For a soft mask, such as MPI's approval stamp: nearly clear?"""
        mask = image if stencil else self.doc.get(image.meta.get("SMask")) if isinstance(image, Stream) else None
        size = ctm[0] * ctm[3] - ctm[1] * ctm[2]
        if not isinstance(mask, Stream) or not size:
            return None
        decode = [self.doc.get(x) for x in self.doc.list(mask.meta.get("Decode"))]
        if (decode not in ([], [0, 1], [1, 0])) if stencil else (decode or self.doc.get(mask.meta.get("BitsPerComponent")) != 8):
            return None
        wide, high = self.doc.get(mask.meta.get("Width")), self.doc.get(mask.meta.get("Height"))
        limit = 0 if stencil else MOSTLY_CLEAR * 255
        try:
            alpha = self.doc.decode(mask)
        except PdfError:
            return None
        if type(wide) is not int or type(high) is not int or wide < 1 or high < 1:
            return None
        if stencil:
            line = (wide + 7) // 8
            if len(alpha) < line * high or wide * high > MAX_STREAM:
                return None
            # One bit a dot, each row starting on a whole byte. A 0 is painted unless Decode is [1 0].
            spread = [bytes(255 * ((byte >> bit & 1) == (decode == [1, 0])) for bit in range(7, -1, -1)) for byte in range(256)]
            alpha = b"".join(b"".join(spread[byte] for byte in alpha[r * line:(r + 1) * line])[:wide] for r in range(high))
        if wide * high > len(alpha):
            return None

        def clear(box: tuple) -> bool:
            corners = [(x - ctm[4], y - ctm[5]) for x in (box[0], box[2]) for y in (box[1], box[3])]
            across = [(x * ctm[3] - y * ctm[2]) / size * wide for x, y in corners]
            down = [(1 - (y * ctm[0] - x * ctm[1]) / size) * high for x, y in corners]
            left, right = max(0, int(min(across))), min(wide, int(max(across)) + 1)
            top, bottom = max(0, int(min(down))), min(high, int(max(down)) + 1)
            dots = (right - left) * (bottom - top)
            return right <= left or bottom <= top or sum(sum(alpha[r * wide + left:r * wide + right]) for r in range(top, bottom)) <= limit * dots
        return clear

    def cover(self, shape: Shape, clips: tuple, colour: Any, margin: float = 0.0, outline: bool = False,
              clear: Callable[[tuple], bool] | None = None, *, opaque: bool, why: str = "painted over") -> None:
        """Something is painted: glyphs already under it may no longer be readable."""
        area = shape.box
        for other in clips:
            if area and other.box:
                area = (max(area[0], other.box[0]), max(area[1], other.box[1]), min(area[2], other.box[2]), min(area[3], other.box[3]))
        if not area or area[0] - margin > area[2] + margin or area[1] - margin > area[3] + margin:
            return
        squares = [int(v // SQUARE) for v in (area[0] - margin, area[1] - margin, area[2] + margin, area[3] + margin)]
        if (squares[2] - squares[0] + 1) * (squares[3] - squares[1] + 1) > len(self.nearby):
            near = list(self.nearby.values())
        else:
            near = [self.nearby.get((x, y), []) for x in range(squares[0], squares[2] + 1) for y in range(squares[1], squares[3] + 1)]
        for number in {n for group in near for n in group}:
            if number in self.unseen:
                continue
            box = self.boxes[number]
            wide = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
            if apart(wide, area):
                continue
            hit = self.touches(shape, box, margin) if outline else shape.holds(box) != OUTSIDE
            if hit and all(c.holds(box) != OUTSIDE for c in clips) and not (clear and clear(box)):
                self.unseen[number] = why
        self.paint.append((shape, clips, colour, margin if outline else None, opaque, clear))

    @staticmethod
    def touches(shape: Shape, box: tuple, margin: float) -> bool:
        """Does a line drawn along the shape's edges reach the box?"""
        wide = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
        return any(not apart(wide, e[2]) and (e[3] or crosses(e[0], e[1], wide)) for e in shape.edges)

    def overprint(self, box: tuple, squares: set, state: dict) -> None:
        """The newest glyph may cover older ones, or be lost among older letters of its own colour."""
        number = len(self.glyphs) - 1
        way, x, y, _, size, char = self.glyphs[number]
        for other in {n for square in squares for n in self.nearby.get(square, ())}:
            under = self.boxes[other]
            if apart(box, under) or self.unseen.get(other, "overprinted") != "overprinted":
                continue
            old, same = self.glyphs[other], alike(self.inks[number], self.inks[other])
            if same and (way, char) == (old[0], old[5]) and abs(x - old[1]) < 0.15 * size and abs(y - old[2]) < 0.15 * size:
                continue  # the same letter drawn twice for bold
            alpha = self.strength(state, "ca" if state["Tr"] % 4 != 1 else "CA")
            if (alpha is not None and alpha < 0.3) or any(c.holds(box) == OUTSIDE for c in state["clips"]):
                return  # this glyph leaves next to nothing on the page
            limit = CROWDED if same else OVERPRINT
            if share(under, box) > limit:
                self.unseen[other] = "overprinted"
            if same and share(box, under) > limit:
                self.unseen.setdefault(number, "overprinted")

    def backdrop(self, box: tuple, colour: Any) -> str | None:
        """Why this ink may be lost in what is behind the box, or None when it stands out."""
        def near(shape: Shape, margin: float) -> bool:
            edge = shape.box
            return bool(edge) and not apart(box, (edge[0] - margin, edge[1] - margin, edge[2] + margin, edge[3] + margin))

        # Light ink needs a known contrasting backdrop. Use RGB luma to include pale colours.
        light = isinstance(colour, tuple) and sum(c * w for c, w in zip(colour, (0.2126, 0.7152, 0.0722))) >= 0.75
        if not light and not any((c is None or alike(colour, c)) and near(s, m or 0) for s, _, c, m, _, _ in self.paint):
            return None
        for shape, clips, behind, margin, opaque, clear in reversed(self.paint):
            if not near(shape, margin or 0) or any(c.holds(box) == OUTSIDE for c in clips):
                continue
            if not self.touches(shape, box, margin) if margin is not None else shape.holds(box) == OUTSIDE:
                continue
            if clear and clear(box):
                continue
            # Any ink can vanish on a picture, shading or pattern, whose colours this reader does not know.
            if behind is None:
                return "over a picture"
            if alike(colour, behind) or (light and not isinstance(behind, tuple)):
                return "same colour"
            # Only opaque, known paint that fills the whole box hides what is further back.
            if opaque and (
                ruled(shape, margin, box) if margin is not None else shape.holds(box) == INSIDE
            ) and all(c.holds(box) == INSIDE for c in clips):
                return None
        return "same colour" if light else None

    @staticmethod
    def strength(state: dict, key: str) -> float | None:
        """How opaque paint is, including every group it is inside. None is unknown."""
        own, group = state[key], state["group"][0]
        return None if own is None or group is None else own * group

    def judge(self, box: tuple, height: float, state: dict) -> str | None:
        """Why a glyph may not be visible, or None when it is."""
        # A table cell can shave a sliver off its first letter, which can still be read.
        edge = min(0.1 * height, (box[2] - box[0]) / 5, (box[3] - box[1]) / 5)
        middle = (box[0] + edge, box[1] + edge, box[2] - edge, box[3] - edge)
        if not all(c.holds(middle) == INSIDE for c in state["clips"]):
            return "clipped"
        ink = {0: ["fill"], 1: ["stroke"], 2: ["fill", "stroke"]}.get(state["Tr"] % 4, [])
        ink = [i for i in ink if (self.strength(state, "ca" if i == "fill" else "CA") or 0) >= 0.3]
        if min(height, box[2] - box[0] + box[3] - box[1]) < 1 or state["mask"] or state["group"][1] or not ink:
            return "too faint"
        if state["blend"] or state["group"][2]:
            return "blended"
        lost = [self.backdrop(box, state[i]) for i in ink]
        return lost[0] if all(lost) else None

    def font(self, resources: dict, name: str) -> Font | None:
        ref = self.doc.map(resources.get("Font")).get(name)
        key = ref[0] if isinstance(ref, Ref) else id(ref)
        if key not in self.fonts:
            spec = self.doc.map(ref)
            if not spec:
                return None
            self.fonts[key] = Font(self.doc, spec)
        return self.fonts[key]

    def run(self, body: bytes, resources: dict, state: dict, depth: int) -> None:
        if depth > 12:
            raise PdfError("PDF forms are nested too deeply")
        lexer, stack, saved = Lexer(body), [], []
        marked: list = []  # one entry per open marked section: is its layer hidden?

        def hidden(target: Any) -> bool:
            """True if a layer, or every layer in a group, is switched off."""
            if isinstance(target, Ref) and target[0] in self.layers:
                return True
            rule = self.doc.map(target)
            if "VE" in rule or self.doc.get(rule.get("P", "AnyOn")) != "AnyOn":
                raise PdfError("the page has layers with rules this reader does not follow")
            members = rule.get("OCGs")
            group = [members] if isinstance(members, Ref) and not isinstance(self.doc.get(members), list) else self.doc.list(members)
            return bool(group) and all(isinstance(m, Ref) and m[0] in self.layers for m in group)
        tm = line = IDENTITY
        path: list[list[tuple]] = []
        clipping: str | None = None  # W or W*, waiting for the operator that ends the path
        text_clip = False

        def paint(shape: Shape, colour: Any, key: str, holes: bool = False, **options: Any) -> None:
            alpha = self.strength(state, key)
            blend, mask = state["blend"] or state["group"][2], state["mask"] or state["group"][1]
            if not any(marked) and alpha != 0:
                # This reader does not establish coverage within individual dashes.
                solid = not options.get("outline") or state["solid stroke"]
                # What a blended shape looks like depends on what is under it, so its colour is not known.
                self.cover(shape, state["clips"], None if blend else colour,
                           opaque=solid and alpha == 1 and not mask and not blend and not holes, **options)

        def picture(image: Any = None, stencil: bool = False) -> None:
            self.images += 1
            if not any(marked):
                ctm = state["ctm"]
                self.pictures.append((abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]), self.like_the_stamp(image)))
            # A stencil, such as a watermark's dots, is painted in the current fill colour and may leave holes.
            paint(Shape([quad((0, 0, 1, 1), state["ctm"])]), state["fill"] if stencil else None, "ca",
                  clear=self.see_through(image, state["ctm"], stencil), holes=stencil)

        def show(raw: bytes) -> None:
            nonlocal tm, text_clip
            unseen = any(marked)
            font, size = state["font"], state["size"]
            text_clip = text_clip or state["Tr"] >= 4
            if font is None and unseen:
                return
            if font is None:
                self.glyphs.append((0, 0.0, 0.0, 0.0, 1.0, UNMAPPED))
                self.boxes.append((0.0, 0.0, 0.0, 0.0))
                self.inks.append(None)
                return
            for char, width, is_space in font.read(raw):
                full = _times((size * state["Tz"], 0, 0, size, 0, state["Ts"]), _times(tm, state["ctm"]))
                advance = (width * size + state["Tc"] + (state["Tw"] if is_space else 0)) * state["Tz"]
                if unseen:
                    pass
                elif state["Tr"] in (3, 7):
                    self.invisible = self.invisible or bool(char.strip())
                else:
                    a, b, height = full[0], full[1], (full[2] ** 2 + full[3] ** 2) ** 0.5
                    if abs(a) >= abs(b):
                        way = 0 if a >= 0 else 2
                    else:
                        way = 1 if b > 0 else 3
                    x, y = full[4], full[5]
                    # Letters sit between the baseline and about two thirds of the font size.
                    corners = [place(p, full) for p in ((0.1 * width, 0.03), (0.9 * width, 0.03), (0.9 * width, 0.62), (0.1 * width, 0.62))]
                    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
                    box = (min(xs), min(ys), max(xs), max(ys))
                    x, y = ((x, y), (y, -x), (-x, -y), (-y, x))[way]
                    number = len(self.glyphs)
                    self.glyphs.append((way, x, y, (a * a + b * b) ** 0.5 * width, height, char))
                    self.boxes.append(box)
                    self.inks.append(state["stroke" if state["Tr"] % 4 == 1 else "fill"])
                    if char.strip():
                        why = self.judge(box, height, state)
                        if why:
                            self.unseen[number] = why
                        squares = {(int(px // SQUARE), int(py // SQUARE)) for px, py in corners}
                        self.overprint(box, squares, state)
                        for square in squares:
                            self.nearby.setdefault(square, []).append(number)
                tm = _times((1, 0, 0, 1, advance, 0), tm)

        while (token := lexer.next()) is not None:
            if not isinstance(token, Op):
                stack.append(token)
                continue
            args, stack = stack, []
            try:
                if token in ("BMC", "BDC"):
                    layer = args[-1] if token == "BDC" and args[0] == "OC" else None
                    marked.append(hidden(self.doc.map(resources.get("Properties")).get(layer)) if layer is not None else False)
                elif token == "EMC":
                    if marked:
                        marked.pop()
                elif token == "q":
                    saved.append(dict(state))
                elif token == "Q":
                    state = saved.pop() if saved else state
                elif token == "cm":
                    state["ctm"] = _times(tuple(args[-6:]), state["ctm"])
                elif token in ("m", "l"):
                    point = (place((args[-2], args[-1]), state["ctm"]),)
                    path.append([point]) if token == "m" or not path else path[-1].append(point)
                elif token in ("c", "v", "y"):
                    points = [place(p, state["ctm"]) for p in zip(args[::2], args[1::2])]
                    if not path or len(points) != (3 if token == "c" else 2):
                        raise PdfError("a PDF curve cannot be read")
                    points = points if token == "c" else [path[-1][-1][-1], *points] if token == "v" else [*points, points[-1]]
                    path[-1].append(tuple(points))
                elif token == "h":
                    if path:
                        path.append([path[-1][0]])
                elif token == "re":
                    x, y, wide, high = args[-4:]
                    path.append(quad((x, y, x + wide, y + high), state["ctm"]))
                elif token in ("W", "W*"):
                    clipping = str(token)
                elif token in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"):
                    drawn = [p for p in path if len(p) > 1]
                    if drawn and token != "n":
                        if token not in ("S", "s"):
                            paint(Shape(drawn, token.endswith("*")), state["fill"], "ca")
                        if token[0] in "SsBb":
                            a, b, c, d = state["ctm"][:4]
                            paint(Shape(drawn), state["stroke"], "CA", margin=state["w"] * abs(a * d - b * c) ** 0.5 / 2, outline=True)
                    if clipping:
                        state["clips"] = self.clip(state["clips"], Shape(drawn, clipping == "W*"))
                    path, clipping = [], None
                elif token == "sh":
                    shading = self.doc.get(self.doc.map(resources.get("Shading")).get(args[-1]))
                    box = self.doc.list((shading.meta if isinstance(shading, Stream) else self.doc.map(shading)).get("BBox"))
                    box = [self.doc.get(x) for x in box]
                    if len(box) == 4 and all(type(x) in (int, float) for x in box):
                        paint(Shape([quad(box, state["ctm"])]), None, "ca")
                    elif state["clips"]:
                        paint(state["clips"][-1], None, "ca")
                elif token == "w":
                    state["w"] = args[-1]
                elif token == "d":
                    state["solid stroke"] = args[-2] == []
                elif token in ("g", "rg", "k", "G", "RG", "K"):
                    kind = Name({"g": "DeviceGray", "rg": "DeviceRGB", "k": "DeviceCMYK"}[token.lower()])
                    name = "fill" if token.islower() else "stroke"
                    state[name], state[name + " space"] = self.colour(kind, args), kind
                elif token in ("cs", "CS"):
                    name = "fill" if token == "cs" else "stroke"
                    space = self.doc.map(resources.get("ColorSpace")).get(args[-1], args[-1])
                    # Every space here starts at black or full ink.
                    state[name], state[name + " space"] = (0.0, 0.0, 0.0), space
                elif token in ("sc", "scn", "SC", "SCN"):
                    name = "fill" if token.islower() else "stroke"
                    state[name] = self.colour(state[name + " space"], args)
                elif token == "BT":
                    tm = line = IDENTITY
                    text_clip = False
                elif token == "ET":
                    if text_clip:
                        state["clips"] = (*state["clips"], NOWHERE_SURE)
                elif token == "Tf":
                    state["font"], state["size"] = self.font(resources, args[-2]), args[-1]
                elif token in ("Tc", "Tw", "TL", "Ts", "Tr"):
                    state[str(token)] = args[-1]
                elif token == "Tz":
                    state["Tz"] = args[-1] / 100
                elif token in ("Td", "TD"):
                    if token == "TD":
                        state["TL"] = -args[-1]
                    tm = line = _times((1, 0, 0, 1, args[-2], args[-1]), line)
                elif token == "Tm":
                    tm = line = tuple(args[-6:])
                elif token == "T*":
                    tm = line = _times((1, 0, 0, 1, 0, -state["TL"]), line)
                elif token in ("Tj", "'", '"'):
                    if token == '"':
                        state["Tw"], state["Tc"] = args[-3], args[-2]
                    if token != "Tj":
                        tm = line = _times((1, 0, 0, 1, 0, -state["TL"]), line)
                    show(args[-1])
                elif token == "TJ":
                    for item in args[-1]:
                        if isinstance(item, bytes):
                            show(item)
                        else:
                            tm = _times((1, 0, 0, 1, -item / 1000 * state["size"] * state["Tz"], 0), tm)
                elif token == "gs":
                    entry = self.doc.map(self.doc.map(resources.get("ExtGState")).get(args[-1]))
                    if "Font" in entry:
                        raise PdfError("unsupported PDF font state")
                    for key in ("ca", "CA"):
                        if key in entry:
                            alpha = self.doc.get(entry[key])
                            state[key] = alpha if type(alpha) in (int, float) and 0 <= alpha <= 1 else None
                    if "LW" in entry:
                        state["w"] = float(self.doc.get(entry["LW"]))
                    if "D" in entry:
                        dash = self.doc.list(entry["D"])
                        state["solid stroke"] = len(dash) == 2 and self.doc.get(dash[0]) == []
                    if "BM" in entry:
                        modes = self.doc.get(entry["BM"])
                        modes = [self.doc.get(m) for m in modes] if isinstance(modes, list) else [modes]
                        state["blend"] = modes[:1] not in (["Normal"], ["Compatible"])
                    if "SMask" in entry:
                        state["mask"] = self.doc.get(entry["SMask"]) != "None"
                elif token == "Do":
                    form = self.doc.get(self.doc.map(resources.get("XObject")).get(args[-1]))
                    if isinstance(form, Stream) and not any(marked) and not hidden(form.meta.get("OC")):
                        if self.doc.get(form.meta.get("Subtype")) == "Form":
                            matrix = tuple(self.doc.get(x) for x in self.doc.list(form.meta.get("Matrix"))) or IDENTITY
                            inner = self.doc.map(form.meta.get("Resources")) or resources
                            ctm = _times(matrix, state["ctm"])
                            box = [self.doc.get(x) for x in self.doc.list(form.meta.get("BBox"))]
                            frame = Shape([quad(box, ctm)]) if len(box) == 4 else NOWHERE_SURE
                            within = {**state, "ctm": ctm, "clips": self.clip(state["clips"], frame)}
                            if self.doc.get(form.meta.get("Group")):
                                # A transparency group is drawn as one picture: how it is laid on the page applies to all of it,
                                # whatever its contents set for themselves.
                                within["group"] = (self.strength(state, "ca"), state["mask"] or state["group"][1], state["blend"] or state["group"][2])
                                within.update(ca=1.0, CA=1.0, mask=False, blend=False)
                            self.run(self.doc.decode(form), inner, within, depth + 1)
                        else:
                            picture(form, self.doc.get(form.meta.get("ImageMask")) is True)
                elif token == "BI":
                    image, lexer.pos = inline_image(body, lexer)
                    picture(image, image.meta.get("ImageMask") is True)
            except (IndexError, TypeError, KeyError, ValueError) as exc:
                if isinstance(exc, PdfError):
                    raise
                raise PdfError(f"malformed PDF operator {token}") from exc

    def rows(self) -> list[dict]:
        """Rows top to bottom. Text in separate columns is kept apart by ` | `."""
        out: list[dict] = []
        for way in range(4):
            glyphs = [(*g, self.unseen.get(i)) for i, g in enumerate(self.glyphs) if g[0] == way]
            rows: list[list[tuple]] = []
            for glyph in sorted(glyphs, key=lambda g: (-g[2], g[1])):
                if rows and abs(rows[-1][0][2] - glyph[2]) <= 0.35 * min(rows[-1][0][4], glyph[4]):
                    rows[-1].append(glyph)
                else:
                    rows.append([glyph])
            for row in rows:
                row.sort(key=lambda g: g[1])
                record = self.line(row)
                if record:
                    if record["hidden"]:
                        # Layers of letters can break up each other's words, so keep each layer on its own too.
                        layers = [self.line([g for g in row if g[6] == why]) for why in dict.fromkeys(g[6] for g in row)]
                        record["layers"] = [layer["text"] for layer in layers if layer]
                    out.append({**record, "way": way})
        return out

    @staticmethod
    def line(row: list[tuple]) -> dict | None:
        """Join one row of glyphs, sorted left to right. `cells` pairs each column's text with why it may be hidden."""
        cells: list[tuple[str, list]] = []
        words: list[list] = []  # left edge, right edge, text, left edge of each letter
        end, last, spaced, start = None, None, False, 0.0
        for glyph in row:
            _, x, y, width, size, char, why = glyph
            if not char.strip():
                spaced = True
                continue
            if last and char == last[5] and abs(x - last[1]) < 0.15 * size and abs(y - last[2]) < 0.15 * size:
                cells[-1][1][-1] = cells[-1][1][-1] and why
                continue  # the same glyph drawn twice for bold
            start = x if end is None else start
            gap = 0.0 if end is None else (x - end) / max(size, 0.01)
            if end is None or gap > CELL_GAP:
                cells.append(("", []))
                words.append([x, x, "", []])
            elif spaced or gap > 0.13:
                char = " " + char
                words.append([x, x, "", []])
            cells[-1] = (cells[-1][0] + char, [*cells[-1][1], why])
            end, last, spaced = x + width, glyph, False
            words[-1][1:] = [end, words[-1][2] + char.strip(), words[-1][3] + [x] * len(char.strip())]
        if not last:
            return None
        found = [(text, next(filter(None, whys), None)) for text, whys in cells]
        return {"text": CELL.join(text for text, _ in found), "x": start, "y": row[0][2], "size": last[4], "cells": found, "words": [tuple(word) for word in words], "hidden": next((why for _, why in found if why), None)}


def read_pdf(data: bytes) -> list[dict]:
    """Return one record per page: its number, text rows, and why it is unreadable, if it is."""
    try:
        doc = Document(data)
        pages = doc.pages()
    except (PdfError, RecursionError, IndexError, TypeError, AttributeError, KeyError, ValueError) as exc:
        raise PdfError(str(exc) if isinstance(exc, PdfError) else "the PDF structure is damaged") from exc
    out = []
    for number, page in enumerate(pages, 1):
        record: dict[str, Any] = {"page": number, "rows": [], "unreadable": None, "markup": False, "pictures": False}
        try:
            reader = PageReader(doc, page)
            record["rows"], record["markup"], record["pictures"] = reader.rows(), reader.markup, reader.has_pictures()
            letters = sum(len(g[5]) for i, g in enumerate(reader.glyphs) if g[5].strip() and i not in reader.unseen)
            if reader.invisible:
                record["rows"] = []
                record["unreadable"] = "the text is a hidden OCR layer over a scanned image"
            elif letters and letters < 200 and reader.images:
                record["unreadable"] = "most of the page is a picture"
            elif not letters:
                lost = next((reader.unseen[i] for i, g in enumerate(reader.glyphs) if g[5].strip() and i in reader.unseen), None)
                record["unreadable"] = f"none of the page's text could be confirmed as visible ({lost})" if lost else "the page has no text layer (scanned image or outlined artwork)"
        except (PdfError, RecursionError, IndexError, TypeError, AttributeError, KeyError, ValueError) as exc:
            record["rows"] = []
            record["unreadable"] = str(exc) if isinstance(exc, PdfError) else "the page structure is damaged"
        out.append(record)
    return out
