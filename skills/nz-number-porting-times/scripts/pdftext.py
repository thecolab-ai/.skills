#!/usr/bin/env python3
"""Text and ruled lines, with their positions, from single pages of a PDF. Reads only the parts of the file it needs."""
from __future__ import annotations

import re
import zlib
from typing import Any, Callable

from support import changed

SPACE, DELIMITERS = b"\0\t\n\f\r ", b"()<>[]{}/%"
MOST = 30_000_000
LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " ", "\u00ad": "-"}


class Name(str):
    pass


class Ref(tuple):
    pass


class Operator(str):
    pass


class Lexer:
    """Values and operators of PDF syntax. References are only recognised when `refs` is set."""

    def __init__(self, data: bytes, pos: int = 0, refs: bool = True):
        self.data, self.pos, self.refs = data, pos, refs

    def skip(self) -> None:
        while self.pos < len(self.data):
            if self.data[self.pos] in SPACE:
                self.pos += 1
            elif self.data[self.pos] == 0x25:
                while self.pos < len(self.data) and self.data[self.pos] not in b"\r\n":
                    self.pos += 1
            else:
                return

    def next(self) -> Any:
        self.skip()
        data, at = self.data, self.pos
        if at >= len(data):
            raise EOFError
        char = data[at:at + 1]
        if data[at:at + 2] == b"<<":
            self.pos += 2
            items = self.until(b">>")
            return dict(zip(items[::2], items[1::2]))
        if char == b"[":
            self.pos += 1
            return self.until(b"]")
        if char == b"(":
            return self.literal()
        if char == b"<":
            end = data.index(b">", at)
            digits = re.sub(rb"\s", b"", data[at + 1:end])
            self.pos = end + 1
            return bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode("ascii"))
        end = at + 1
        while end < len(data) and data[end] not in SPACE and data[end] not in DELIMITERS:
            end += 1
        self.pos, word = end, data[at:end]
        if char == b"/":
            return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), word[1:]).decode("latin-1"))
        if re.fullmatch(rb"[-+]?\d+", word):
            if self.refs and (more := re.compile(rb"\s+(\d+)\s+R(?![A-Za-z0-9])").match(data, end)):
                self.pos = more.end()
                return Ref((int(word), int(more[1])))
            return int(word)
        if re.fullmatch(rb"[-+]?(\d+\.\d*|\.\d+)", word):
            return float(word)
        return {b"true": True, b"false": False, b"null": None}.get(word, Operator(word.decode("latin-1")))

    def until(self, close: bytes) -> list[Any]:
        items = []
        while True:
            self.skip()
            if self.data[self.pos:self.pos + len(close)] == close:
                self.pos += len(close)
                return items
            items.append(self.next())

    def literal(self) -> bytes:
        out, depth, data = bytearray(), 1, self.data
        self.pos += 1
        while depth:
            char = data[self.pos]
            self.pos += 1
            if char == 0x5C:
                char = data[self.pos]
                self.pos += 1
                if 0x30 <= char <= 0x37:
                    digits = re.compile(rb"[0-7]{1,3}").match(data, self.pos - 1)[0]
                    self.pos += len(digits) - 1
                    out.append(int(digits, 8) & 255)
                elif char in b"\r\n":
                    self.pos += char == 0x0D and data[self.pos] == 0x0A
                else:
                    out.append({0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}.get(char, char))
                continue
            depth += (char == 0x28) - (char == 0x29)
            if depth:
                out.append(char)
        return bytes(out)


def unpredict(data: bytes, params: dict[str, Any]) -> bytes:
    if params.get("Predictor", 1) < 10:
        return data
    size = max(1, params.get("Colors", 1) * params.get("BitsPerComponent", 8) // 8)
    width = params.get("Columns", 1) * size
    out, before = bytearray(), bytes(width)
    for at in range(0, len(data), width + 1):
        kind, row = data[at], bytearray(data[at + 1:at + 1 + width])
        for i in range(len(row)):
            left, up, corner = row[i - size] if i >= size else 0, before[i], before[i - size] if i >= size else 0
            near = min((abs(up - corner), 0, left), (abs(left - corner), 1, up), (abs(left + up - 2 * corner), 2, corner))[2]
            row[i] = (row[i] + (0, left, up, (left + up) // 2, near)[kind]) & 255
        out += row
        before = bytes(row).ljust(width, b"\0")
    return bytes(out)


class Pdf:
    """`read(start, length)` returns that part of the file, shorter at its end; `tail` is the last few kilobytes."""

    def __init__(self, read: Callable[[int, int], bytes], tail: bytes):
        self.read, self.where, self.loaded, self.streams, self.trailer = read, {}, {}, {}, {}
        found = re.findall(rb"startxref\s+(\d+)", tail)
        if not found:
            raise changed("the report is not a complete PDF")
        try:
            queue, seen = [int(found[-1])], set()
            while queue:
                offset = queue.pop(0)
                if offset not in seen:
                    seen.add(offset)
                    queue += self.table(offset)
            self.root = self.get(self.trailer["Root"])
            self.pages = self.get(self.root["Pages"])
            self.count = self.get(self.pages["Count"])
        except (ValueError, KeyError, IndexError, TypeError, EOFError, zlib.error, RecursionError) as exc:
            raise changed(f"the report's PDF cannot be read ({type(exc).__name__})") from exc

    def table(self, offset: int) -> list[int]:
        """Read one cross-reference table and return where the older ones are."""
        size = 65_536
        while True:
            data = self.read(offset, size)
            if not data.lstrip().startswith(b"xref"):
                _, info, start = self.object_at(offset)
                self.stream_table(info, self.stream(info, start))
                break
            end = data.find(b"trailer")
            try:
                if end < 0:
                    raise EOFError
                info = Lexer(data, end + 7).next()
                self.plain_table(data[:end])
                break
            except (EOFError, IndexError, ValueError):
                if len(data) < size or size > MOST:
                    raise
                size *= 4
        for key, value in info.items():
            self.trailer.setdefault(key, value)
        return [info[key] for key in ("XRefStm", "Prev") if key in info]

    def plain_table(self, data: bytes) -> None:
        words, at = data.split()[1:], 0
        while at < len(words):
            first, count = int(words[at]), int(words[at + 1])
            for i in range(count):
                offset, _, kind = words[at + 2 + 3 * i:at + 5 + 3 * i]
                if kind == b"n":
                    self.where.setdefault(first + i, (1, int(offset)))
                else:
                    self.where.setdefault(first + i, (0, 0))
            at += 2 + 3 * count

    def stream_table(self, info: dict[str, Any], body: bytes) -> None:
        widths = info["W"]
        index = info.get("Index", [0, info["Size"]])
        at = 0
        for first, count in zip(index[::2], index[1::2]):
            for number in range(first, first + count):
                fields = []
                for width in widths:
                    fields.append(int.from_bytes(body[at:at + width], "big") if width else None)
                    at += width
                kind = 1 if fields[0] is None else fields[0]
                self.where.setdefault(number, (kind, fields[1], fields[2] or 0))

    def object_at(self, offset: int) -> tuple[int, Any, int | None]:
        """(object number, value, where its stream starts). Streams are read only when asked for, as many are pictures."""
        size = 8_192
        while True:
            data = self.read(offset, size)
            head = re.compile(rb"\s*(\d+)\s+\d+\s+obj").match(data)
            if not head:
                raise ValueError("no object here")
            try:
                lexer = Lexer(data, head.end())
                value = lexer.next()
                lexer.skip()
                if len(data) == size and lexer.pos > size - 20:
                    raise EOFError
                break
            except (EOFError, IndexError, ValueError):
                if len(data) < size or size > MOST:
                    raise
                size *= 4
        start = re.compile(rb"stream\r?\n").match(data, lexer.pos)
        if not start or not isinstance(value, dict):
            return int(head[1]), value, None
        return int(head[1]), value, offset + start.end()

    def stream(self, info: dict[str, Any], start: int) -> bytes:
        length = self.get(info["Length"])
        if not 0 <= length <= MOST:
            raise ValueError("a stream is too large")
        raw = self.read(start, length)
        if len(raw) < length:
            raise ValueError("a stream is cut off")
        return self.decode(info, raw)

    def decode(self, info: dict[str, Any], raw: bytes) -> bytes:
        filters, params = self.get(info.get("Filter")) or [], self.get(info.get("DecodeParms")) or {}
        filters = filters if isinstance(filters, list) else [filters]
        params = params if isinstance(params, list) else [params]
        if any(name != "FlateDecode" for name in filters):
            raise ValueError("a stream has an unknown encoding")
        for i, _ in enumerate(filters):
            engine = zlib.decompressobj()
            raw = engine.decompress(raw, MOST)
            if engine.unconsumed_tail:
                raise ValueError("a stream is too large")
            raw = unpredict(raw, (self.get(params[i]) if i < len(params) else None) or {})
        return raw

    def load(self, number: int) -> tuple[Any, int | None]:
        if number not in self.loaded:
            kind, *place = self.where.get(number, (0,))
            if kind == 1:
                found, value, start = self.object_at(place[0])
                if found != number:
                    raise ValueError("an object is not where the file says")
                self.loaded[number] = (value, start)
            elif kind == 2:
                info, body = self.load(place[0])[0], self.packed(place[0])
                numbers = [int(word) for word in body[:self.get(info["First"])].split()]
                at = dict(zip(numbers[::2], numbers[1::2]))[number]
                self.loaded[number] = (Lexer(body, self.get(info["First"]) + at).next(), None)
            else:
                self.loaded[number] = (None, None)
        return self.loaded[number]

    def get(self, value: Any) -> Any:
        while isinstance(value, Ref):
            value = self.load(value[0])[0]
        return value

    def packed(self, number: int) -> bytes:
        """The contents of a stream object."""
        if number not in self.streams:
            info, start = self.load(number)
            self.streams[number] = b"" if start is None else self.stream(info, start)
        return self.streams[number]

    def body(self, value: Any) -> bytes:
        return self.packed(value[0]) if isinstance(value, Ref) else b""

    def page(self, index: int) -> dict[str, Any]:
        """The page dictionary, with what it inherits. Counts from 0 and visits only the branches on the way."""
        node, inherited = self.pages, {}
        while True:
            inherited.update({key: node[key] for key in ("Resources", "MediaBox", "Rotate") if key in node})
            if node.get("Type") == "Page" or "Kids" not in node:
                return {**inherited, **node}
            for kid in self.get(node["Kids"]):
                child = self.get(kid)
                size = self.get(child["Count"]) if "Kids" in child else 1
                if index < size:
                    node = child
                    break
                index -= size
            else:
                raise ValueError("a page is missing")

    def layout(self, index: int) -> tuple[list[dict[str, Any]], list[tuple[float, float, float, float]]]:
        """(lines of text, ruled lines and boxes) of a page. Positions are in points from the top left corner."""
        try:
            page = self.page(index)
            contents = page.get("Contents")
            parts = self.get(contents) if isinstance(self.get(contents), list) else [contents]
            painter = Painter(self)
            painter.run(b"\n".join(self.body(part) for part in parts), self.get(page.get("Resources")) or {}, (1, 0, 0, 1, 0, 0), 0)
            box = [self.get(v) for v in self.get(page["MediaBox"])]
        except (ValueError, KeyError, IndexError, TypeError, EOFError, zlib.error, RecursionError, StopIteration) as exc:
            raise changed(f"page {index + 1} of the report cannot be read ({type(exc).__name__}: {exc})") from exc
        top = box[3]
        glyphs = [(x0 - box[0], top - y, x1 - box[0], size, text) for x0, y, x1, size, text in painter.glyphs]
        rules = [(min(a, c) - box[0], top - max(b, d), max(a, c) - box[0], top - min(b, d)) for a, b, c, d in painter.rules]
        return words(glyphs, [r for r in rules if r[2] - r[0] < 3 and r[3] - r[1] > 5]), rules


def times(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


class Font:
    def __init__(self, pdf: Pdf, spec: dict[str, Any]):
        self.wide = spec.get("Subtype") == "Type0"
        self.widths: dict[int, float] = {}
        self.text: dict[int, str] = {}
        self.usual = 0.5
        if self.wide:
            child = pdf.get(pdf.get(spec["DescendantFonts"])[0])
            self.usual = pdf.get(child.get("DW", 1000)) / 1000
            items = [pdf.get(v) for v in pdf.get(child.get("W")) or []]
            while items:
                first, second = items.pop(0), items.pop(0)
                if isinstance(second, list):
                    self.widths.update({first + i: pdf.get(w) / 1000 for i, w in enumerate(second)})
                else:
                    self.widths.update(dict.fromkeys(range(first, second + 1), items.pop(0) / 1000))
        else:
            encoding = pdf.get(spec.get("Encoding"))
            base = encoding.get("BaseEncoding") if isinstance(encoding, dict) else encoding
            codec = "mac-roman" if base == "MacRomanEncoding" else "cp1252"
            self.text = {code: bytes([code]).decode(codec, "replace") for code in range(32, 256)}
            code = 0
            for item in (pdf.get(encoding.get("Differences")) or []) if isinstance(encoding, dict) else []:
                if isinstance(item, Name):
                    known = {"hyphen": "-", "endash": "\u2013", "quoteright": "\u2019", "fi": "fi", "fl": "fl", "space": " "}
                    self.text[code] = item if len(item) == 1 else known.get(item, "\ufffd")
                    code += 1
                else:
                    code = item
            first = pdf.get(spec.get("FirstChar", 0))
            self.widths = {first + i: pdf.get(w) / 1000 for i, w in enumerate(pdf.get(spec.get("Widths")) or [])}
        if "ToUnicode" in spec:
            self.read_map(pdf.body(spec["ToUnicode"]))

    def read_map(self, data: bytes) -> None:
        def word(raw: bytes) -> str:
            return raw.decode("utf-16-be", "replace")

        for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
            items = Lexer(b"[" + block + b"]", refs=False).next()
            self.text.update({int.from_bytes(code, "big"): word(raw) for code, raw in zip(items[::2], items[1::2])})
        for block in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
            items = Lexer(b"[" + block + b"]", refs=False).next()
            for low, high, target in zip(items[::3], items[1::3], items[2::3]):
                start = int.from_bytes(low, "big")
                for i in range(min(int.from_bytes(high, "big") - start, 65_535) + 1):
                    if isinstance(target, list):
                        self.text[start + i] = word(target[i])
                    else:
                        self.text[start + i] = word(target[:-2]) + chr(int.from_bytes(target[-2:], "big") + i)

    def read(self, raw: bytes) -> list[tuple[str, float, bool]]:
        codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw) - 1, 2)] if self.wide else list(raw)
        return [(self.text.get(code, "\ufffd"), self.widths.get(code, self.usual), code == 32 and not self.wide) for code in codes]


class Painter:
    """Follows a page's drawing operators and notes where text and straight lines go."""

    def __init__(self, pdf: Pdf):
        self.pdf, self.glyphs, self.rules, self.fonts = pdf, [], [], {}

    def run(self, content: bytes, resources: dict[str, Any], matrix: tuple, depth: int) -> None:
        get = self.pdf.get
        fonts, objects = get(resources.get("Font")) or {}, get(resources.get("XObject")) or {}
        state = {"ctm": matrix, "font": None, "size": 0.0, "char": 0.0, "word": 0.0, "scale": 1.0, "lead": 0.0, "rise": 0.0, "mode": 0}
        stack, args, path, point = [], [], [], (0.0, 0.0)
        tm = line = (1, 0, 0, 1, 0, 0)
        lexer = Lexer(content, refs=False)

        def show(raw: bytes) -> None:
            nonlocal tm
            for text, width, gap in state["font"].read(raw):
                full = times((state["size"] * state["scale"], 0, 0, state["size"], 0, state["rise"]), times(tm, state["ctm"]))
                move = width * state["size"] + state["char"] + (state["word"] if gap else 0)
                if state["mode"] != 3 and abs(full[1]) < 0.01:  # skip invisible and turned text
                    self.glyphs.append((full[4], full[5], full[4] + width * full[0], abs(full[3]), "".join(LIGATURES.get(c, c) for c in text)))
                tm = times((1, 0, 0, 1, move * state["scale"], 0), tm)

        while True:
            try:
                item = lexer.next()
            except EOFError:
                return
            if not isinstance(item, Operator):
                args.append(item)
                continue
            if item == "q":
                stack.append(dict(state))
            elif item == "Q" and stack:
                state = stack.pop()
            elif item == "cm":
                state["ctm"] = times(tuple(args[-6:]), state["ctm"])
            elif item == "BT":
                tm = line = (1, 0, 0, 1, 0, 0)
            elif item == "Tf":
                if args[-2] not in fonts:
                    raise ValueError("a font is missing")
                spec = fonts[args[-2]]
                key = tuple(spec) if isinstance(spec, Ref) else id(spec)
                if key not in self.fonts:
                    self.fonts[key] = Font(self.pdf, get(spec))
                state["font"], state["size"] = self.fonts[key], args[-1]
            elif item in ("Tc", "Tw", "TL", "Ts", "Tr"):
                state[{"Tc": "char", "Tw": "word", "TL": "lead", "Ts": "rise", "Tr": "mode"}[item]] = args[-1]
            elif item == "Tz":
                state["scale"] = args[-1] / 100
            elif item in ("Td", "TD"):
                state["lead"] = -args[-1] if item == "TD" else state["lead"]
                tm = line = times((1, 0, 0, 1, args[-2], args[-1]), line)
            elif item == "Tm":
                tm = line = tuple(args[-6:])
            elif item in ("T*", "'", '"'):
                if item == '"':
                    state["word"], state["char"] = args[-3], args[-2]
                tm = line = times((1, 0, 0, 1, 0, -state["lead"]), line)
                if item != "T*":
                    show(args[-1])
            elif item == "Tj":
                show(args[-1])
            elif item == "TJ":
                for piece in args[-1]:
                    if isinstance(piece, bytes):
                        show(piece)
                    else:
                        tm = times((1, 0, 0, 1, -piece / 1000 * state["size"] * state["scale"], 0), tm)
            elif item == "re":
                x, y, w, h = args[-4:]
                a, b = times((1, 0, 0, 1, x, y), state["ctm"])[4:], times((1, 0, 0, 1, x + w, y + h), state["ctm"])[4:]
                path.append((*a, *b))
            elif item in ("m", "l"):
                here = times((1, 0, 0, 1, *args[-2:]), state["ctm"])[4:]
                if item == "l":
                    path.append((*point, *here))
                point = here
            elif item in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*"):
                self.rules += path
                path = []
            elif item == "n":
                path = []
            elif item == "Do" and args and args[-1] in objects:
                form = objects[args[-1]]
                info = get(form)
                if info.get("Subtype") == "Form":
                    if depth > 8:
                        raise ValueError("drawings nested too deep")
                    self.run(self.pdf.body(form), get(info.get("Resources")) or resources, times(tuple(get(v) for v in get(info.get("Matrix", [1, 0, 0, 1, 0, 0]))), state["ctm"]), depth + 1)
            elif item == "ID":
                end = re.compile(rb"\sEI(?=\s)").search(content, lexer.pos)
                lexer.pos = end.end() if end else len(content)
            args = []


def words(glyphs: list[tuple], bars: tuple | list = ()) -> list[dict[str, Any]]:
    """Runs of text on one line without a wide gap or an upright rule between: {"x0", "x1", "y", "size", "text"}, from top to bottom."""
    out: list[dict[str, Any]] = []
    for x0, y, x1, size, text in sorted(glyphs, key=lambda g: (round(g[1]), g[0])):
        last = next((run for run in reversed(out[-40:]) if abs(run["y"] - y) < 0.35 * size and -0.6 * size < x0 - run["x1"] < 0.9 * size
                     and not any(run["x1"] < bar[2] + 1 and bar[0] - 1 < x0 and bar[1] < y < bar[3] + 1 for bar in bars)), None)
        if last is None:
            if text.strip():
                out.append({"x0": x0, "x1": x1, "y": y, "size": size, "text": text})
            continue
        if x0 - last["x1"] > 0.15 * size and not last["text"].endswith(" ") and text.strip():
            last["text"] += " "
        if text.strip() or not last["text"].endswith(" "):
            last["text"] += text
        if text.strip():
            last["x1"] = max(last["x1"], x1)
    for run in out:
        run["text"] = " ".join(run["text"].split())
    return sorted(out, key=lambda run: (round(run["y"]), run["x0"]))
