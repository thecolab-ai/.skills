#!/usr/bin/env python3
"""Read positioned text from a PDF label, or say that it cannot be read.

A small stdlib reader for the PDFs published on the ACVM register. It never
guesses: characters without a published Unicode mapping, scanned pages, OCR
layers and encrypted files are reported as unreadable instead of approximated.
"""
from __future__ import annotations

import re
import zlib
from typing import Any

MAX_STREAM = 40_000_000
MAX_PAGES = 200
UNMAPPED = "�"
# A gap this wide (in font sizes) means a separate column or table cell.
CELL_GAP = 1.6
CELL = " | "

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
            merged = {**inherited, **{k: page[k] for k in ("Resources",) if k in page}}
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


class PageReader:
    def __init__(self, doc: Document, page: dict):
        self.doc = doc
        self.glyphs: list[tuple] = []  # direction, x, y, width, size, text
        self.images = 0
        self.invisible = False
        self.layers = doc.hidden_layers()
        self.markup = any(doc.get(doc.map(a).get("Subtype")) in MARKUP for a in doc.list(page.get("Annots")))
        self.fonts: dict[int, Font] = {}
        contents = [doc.get(x) for x in doc.list(page.get("Contents"))]
        body = b"\n".join(doc.decode(x) for x in contents if isinstance(x, Stream))
        self.run(body, doc.map(page.get("Resources")), IDENTITY, 0)

    def font(self, resources: dict, name: str) -> Font | None:
        ref = self.doc.map(resources.get("Font")).get(name)
        key = ref[0] if isinstance(ref, Ref) else id(ref)
        if key not in self.fonts:
            spec = self.doc.map(ref)
            if not spec:
                return None
            self.fonts[key] = Font(self.doc, spec)
        return self.fonts[key]

    def run(self, body: bytes, resources: dict, ctm: tuple, depth: int) -> None:
        if depth > 12:
            raise PdfError("PDF forms are nested too deeply")
        lexer, stack, saved = Lexer(body), [], []
        marked: list = []  # one entry per open marked section: is its layer hidden?

        def hidden(target: Any) -> bool:
            """True if a layer, or every layer in a group, is switched off."""
            if isinstance(target, Ref) and target[0] in self.layers:
                return True
            members = self.doc.map(target).get("OCGs")
            group = [members] if isinstance(members, Ref) and not isinstance(self.doc.get(members), list) else self.doc.list(members)
            return bool(group) and all(isinstance(m, Ref) and m[0] in self.layers for m in group)
        state = {"ctm": ctm, "font": None, "size": 0.0, "Tc": 0.0, "Tw": 0.0, "Tz": 1.0, "TL": 0.0, "Ts": 0.0, "Tr": 0}
        tm = line = IDENTITY

        def show(raw: bytes) -> None:
            nonlocal tm
            unseen = any(marked)
            font, size = state["font"], state["size"]
            if font is None and unseen:
                return
            if font is None:
                self.glyphs.append((0, 0.0, 0.0, 0.0, 1.0, UNMAPPED))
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
                    x, y = ((x, y), (y, -x), (-x, -y), (-y, x))[way]
                    self.glyphs.append((way, x, y, (a * a + b * b) ** 0.5 * width, height, char))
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
                elif token == "BT":
                    tm = line = IDENTITY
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
                elif token == "Do":
                    form = self.doc.get(self.doc.map(resources.get("XObject")).get(args[-1]))
                    if isinstance(form, Stream) and not any(marked) and not hidden(form.meta.get("OC")):
                        if self.doc.get(form.meta.get("Subtype")) == "Form":
                            matrix = tuple(self.doc.get(x) for x in self.doc.list(form.meta.get("Matrix"))) or IDENTITY
                            inner = self.doc.map(form.meta.get("Resources")) or resources
                            self.run(self.doc.decode(form), inner, _times(matrix, state["ctm"]), depth + 1)
                        else:
                            self.images += 1
                elif token == "BI":
                    self.images += 1
                    end = re.compile(rb"\sEI(?=\s|$)").search(body, lexer.pos)
                    if not end:
                        raise PdfError("unterminated inline image")
                    lexer.pos = end.end()
            except (IndexError, TypeError, KeyError) as exc:
                raise PdfError(f"malformed PDF operator {token}") from exc

    def rows(self) -> list[dict]:
        """Rows top to bottom. Text in separate columns is kept apart by ` | `."""
        out: list[dict] = []
        for way in range(4):
            glyphs = [g for g in self.glyphs if g[0] == way]
            rows: list[list[tuple]] = []
            for glyph in sorted(glyphs, key=lambda g: (-g[2], g[1])):
                if rows and abs(rows[-1][0][2] - glyph[2]) <= 0.35 * min(rows[-1][0][4], glyph[4]):
                    rows[-1].append(glyph)
                else:
                    rows.append([glyph])
            for row in rows:
                row.sort(key=lambda g: g[1])
                text, end, last, spaced, start = "", None, None, False, 0.0
                for glyph in row:
                    _, x, y, width, size, char = glyph
                    if not char.strip():
                        spaced = True
                        continue
                    if last and char == last[5] and abs(x - last[1]) < 0.15 * size and abs(y - last[2]) < 0.15 * size:
                        continue  # the same glyph drawn twice for bold
                    if end is None:
                        start = x
                    else:
                        gap = (x - end) / max(size, 0.01)
                        text += CELL if gap > CELL_GAP else " " if spaced or gap > 0.13 else ""
                    text += char
                    end, last, spaced = x + width, glyph, False
                if last:
                    out.append({"text": text, "x": start, "size": last[4], "way": way})
        return out


def read_pdf(data: bytes) -> list[dict]:
    """Return one record per page: its number, text rows, and why it is unreadable, if it is."""
    try:
        doc = Document(data)
        pages = doc.pages()
    except (PdfError, RecursionError, IndexError, TypeError, AttributeError, KeyError, ValueError) as exc:
        raise PdfError(str(exc) if isinstance(exc, PdfError) else "the PDF structure is damaged") from exc
    out = []
    for number, page in enumerate(pages, 1):
        record: dict[str, Any] = {"page": number, "rows": [], "unreadable": None, "markup": False}
        try:
            reader = PageReader(doc, page)
            record["rows"], record["markup"] = reader.rows(), reader.markup
            letters = sum(len(g[5]) for g in reader.glyphs if g[5].strip())
            if reader.invisible:
                record["rows"] = []
                record["unreadable"] = "the text is a hidden OCR layer over a scanned image"
            elif letters and letters < 200 and reader.images:
                record["unreadable"] = "most of the page is a picture"
            elif not letters:
                record["unreadable"] = "the page has no text layer (scanned image or outlined artwork)"
        except (PdfError, RecursionError, IndexError, TypeError, AttributeError, KeyError, ValueError) as exc:
            record["rows"] = []
            record["unreadable"] = str(exc) if isinstance(exc, PdfError) else "the page structure is damaged"
        out.append(record)
    return out
