"""Read LINZ LERC-compressed elevation COGs by HTTP range, and derive slope. Stdlib only."""
from __future__ import annotations

import math
import pathlib
import struct
import sys
from contextlib import contextmanager

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

import boundary  # noqa: E402

HEADER_BYTES = 32768
# LINZ elevation files use 512-pixel tiles. Anything over 1024 is refused before a
# tile's cells are allocated.
MAX_TILE_SIDE = 1024
CELL_SIZES = (1, 5, 10)
MARGIN = 20  # metres of real terrain kept around the area so edge cells have neighbours
FLAT_BELOW = 2.0
SECTORS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
METHOD = ("LINZ 1 m elevation cells averaged into square blocks of 1, 5 and 10 m (1 m is unsmoothed), then "
          "Horn 3x3 slope on each block grid. A block missing any 1 m cell is left out. Cells count when "
          "their centre is inside the area. Aspect uses the 10 m blocks; bearings are from NZTM grid north, which can be a few degrees off true north.")


class RasterError(Exception):
    def __init__(self, message, code=6, retry_after=None, url=None):
        super().__init__(message)
        self.code, self.retry_after, self.url = code, nzfetch.wait_with(code, retry_after), url


@contextmanager
def names_file(url):
    """Make a failure while reading an elevation file name that file."""
    try:
        yield
    except RasterError as exc:
        exc.url = exc.url or url
        raise


def fetch_range(url, start, length):
    host = url.split("/")[2]
    try:
        body, _, _ = nzfetch.fetch_bytes(url, headers={"Range": f"bytes={start}-{start + length - 1}"},
                                         timeout=20, expect_json=False, browser_headers=False,
                                         allowed_hosts={host}, max_bytes=length)
    except nzfetch.RateLimited as exc:
        raise RasterError(f"network error: rate limited reading {url}", 4, exc.retry_after, url) from exc
    except nzfetch.Blocked as exc:
        raise RasterError(f"network error: blocked reading {url}", 4, exc.retry_after, url=url) from exc
    except nzfetch.ResponseTooLarge as exc:
        raise RasterError(f"Source ignored the byte range request: {url}", 6, exc.retry_after, url) from exc
    except nzfetch.FetchError as exc:
        raise RasterError(f"network error: could not read {url}: {exc}", 5, exc.retry_after, url) from exc
    return body


def exact_range(url, start, length):
    body = fetch_range(url, start, length)
    if len(body) != length:
        raise RasterError(f"network error: truncated range from {url}", 5, url=url)
    return body


def _bits(data, pos, count, width):
    mask, out = (1 << width) - 1, []
    for i in range(0, count, 8):
        start = pos + i * width // 8
        word = int.from_bytes(data[start:start + width], "little")
        for _ in range(min(8, count - i)):
            out.append(word & mask)
            word >>= width
    return out, pos + (count * width + 7) // 8


def _unstuff(data, pos, expected):
    """Decode one bit-stuffed block of `expected` values; with expected None, only skip it.

    The count is checked before anything is allocated: a corrupt block can claim billions."""
    head = data[pos]
    size = {0: 4, 1: 2, 2: 1}[head >> 6]
    width = head & 31
    count = int.from_bytes(data[pos + 1:pos + 1 + size], "little")
    pos += 1 + size
    if expected is not None and count != expected:
        raise RasterError("Source schema error: LERC block has the wrong cell count")
    if not head & 32:
        if expected is None:
            return None, count, pos + (count * width + 7) // 8
        values, pos = _bits(data, pos, count, width) if width else ([0] * count, pos)
        return values, count, pos
    entries = data[pos] - 1
    if expected is None:
        pos += 1 + (entries * width + 7) // 8
        return None, count, pos + (count * entries.bit_length() + 7) // 8
    table, pos = _bits(data, pos + 1, entries, width)
    index, pos = _bits(data, pos, count, entries.bit_length())
    table = [0, *table]
    return [table[i] for i in index], count, pos


def decode_lerc2(data, size, window=None):
    """Decode a single-band float32 LERC2 tile to size*size values, None where invalid.

    window is (row0, row1, col0, col1), end exclusive. Blocks outside it are skipped and stay None."""
    if not 0 < size <= MAX_TILE_SIDE:
        raise RasterError(f"Elevation tiles of {size} pixels are larger than LINZ uses", 7)
    try:
        return _decode_lerc2(data, size, window or (0, size, 0, size))
    except (struct.error, IndexError, KeyError) as exc:
        raise RasterError("Source schema error: corrupt LERC elevation tile") from exc


def _decode_lerc2(data, size, window):
    if data[:6] != b"Lerc2 ":
        raise RasterError("Elevation tile is not LERC2", 7)
    version = struct.unpack_from("<i", data, 6)[0]
    if not 3 <= version <= 5:
        raise RasterError(f"LERC2 version {version} is not supported", 7)
    pos = 14
    fields = list(struct.unpack_from(f"<{7 if version >= 4 else 6}i", data, pos))
    pos += 4 * len(fields)
    if version < 4:
        fields.insert(2, 1)
    rows, cols, depth, _, micro, blob, kind = fields
    if (rows, cols, depth, kind) != (size, size, 1, 6) or micro <= 0:
        raise RasterError("LERC tile is not a single-band float32 tile of the declared size", 7)
    if blob != len(data):
        raise RasterError("Source schema error: LERC tile length does not match its header")
    max_error, low, high = struct.unpack_from("<3d", data, pos)
    pos += 24
    mask_bytes = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    total = size * size
    mask = None
    if mask_bytes:
        raw, at, mask_size = bytearray(), pos, (total + 7) // 8
        while True:
            run = struct.unpack_from("<h", data, at)[0]
            at += 2
            if run == -32768:
                break
            if len(raw) + abs(run) > mask_size:
                raise RasterError("Source schema error: LERC validity mask is longer than the tile")
            if run > 0:
                raw += data[at:at + run]
                at += run
            else:
                raw += data[at:at + 1] * -run
                at += 1
        if len(raw) * 8 < total:
            raise RasterError("Source schema error: LERC validity mask is short")
        mask = [raw[i >> 3] >> (7 - (i & 7)) & 1 for i in range(total)]
        pos += mask_bytes
    elif fields[3] == 0:
        return [None] * total
    elif fields[3] != total:
        raise RasterError("Source schema error: LERC tile lacks its validity mask")
    if low == high:
        return [low if mask is None or mask[i] else None for i in range(total)]
    if version >= 4:
        pos += 8
    out = [None] * total
    if data[pos]:
        if mask is not None:
            valid = [i for i in range(total) if mask[i]]
        else:
            valid = range(total)
        for i, value in zip(valid, struct.unpack_from(f"<{len(valid)}f", data, pos + 1)):
            out[i] = value
        return out
    pos += 1
    pattern = 14 if version >= 5 else 15
    row0, row1, col0, col1 = window
    for top in range(0, size, micro):
        for left in range(0, size, micro):
            flags = data[pos]
            pos += 1
            if (flags >> 2) & pattern != (left >> 3) & pattern:
                raise RasterError("Source schema error: LERC block integrity check failed")
            wanted = top < row1 and top + micro > row0 and left < col1 and left + micro > col0
            cells = []
            mode = flags & 3
            if wanted or mode == 0:
                cells = [r * size + c for r in range(top, min(top + micro, size))
                         for c in range(left, min(left + micro, size)) if mask is None or mask[r * size + c]]
            if mode == 2:
                for i in cells:
                    out[i] = 0.0
            elif mode == 0:
                for i, value in zip(cells, struct.unpack_from(f"<{len(cells)}f", data, pos)):
                    out[i] = value
                pos += 4 * len(cells)
            else:
                code, width = {0: ("<f", 4), 1: ("<h", 2), 2: ("<B", 1)}[flags >> 6]
                offset = struct.unpack_from(code, data, pos)[0]
                pos += width
                if mode == 3:
                    for i in cells:
                        out[i] = offset
                else:
                    steps, count, pos = _unstuff(data, pos, len(cells) if wanted else None)
                    if wanted:
                        if count != len(cells) or len(steps) != count:
                            raise RasterError("Source schema error: LERC block has the wrong cell count")
                        for i, step in zip(cells, steps):
                            out[i] = min(offset + step * 2 * max_error, high)
    if pos != blob:
        raise RasterError("Source schema error: LERC tile did not decode to its declared length")
    return out


class Cog:
    """The full-resolution image of one LERC elevation COG."""

    def __init__(self, url):
        self.url = url
        with names_file(url):
            self._open(url)

    def _open(self, url):
        self.head = fetch_range(url, 0, HEADER_BYTES)
        if self.head[:4] != b"II*\0":
            raise RasterError("Elevation file is not a little-endian classic TIFF", 7)
        try:
            at = struct.unpack_from("<I", self.head, 4)[0]
            count = struct.unpack_from("<H", self.head, at)[0]
            self.tags = {}
            for i in range(count):
                tag, kind, number = struct.unpack_from("<HHI", self.head, at + 2 + 12 * i)
                self.tags[tag] = (kind, number, at + 10 + 12 * i)
            if self._tag(259)[0] != 34887:
                raise RasterError("Elevation file does not use LERC compression", 7)
            if (self._tag(258), self._tag(339), self._tag(277)) != ((32,), (3,), (1,)) or self._tag(50674)[1] != 0:
                raise RasterError("Elevation file uses an unsupported sample layout", 7)
            self.width, self.height = self._tag(256)[0], self._tag(257)[0]
            self.size = self._tag(322)[0]
            if self._tag(323)[0] != self.size:
                raise RasterError("Elevation file tiles are not square", 7)
            if not 16 <= self.size <= MAX_TILE_SIDE or self.size % 16:
                raise RasterError(f"Elevation file tiles of {self.size} pixels are not a size LINZ uses", 7)
            scale, tie = self._tag(33550), self._tag(33922)
            if scale[0] != scale[1] or tie[:2] != (0, 0):
                raise RasterError("Elevation file is not a north-up grid", 7)
            self.pixel, self.west, self.north = scale[0], tie[3], tie[4]
            self.nodata = float(self._tag(42113).strip(b"\0 ")) if 42113 in self.tags else None
            self.offsets, self.lengths = self._tag(324), self._tag(325)
        except (struct.error, KeyError, IndexError, ValueError) as exc:
            raise RasterError("Source schema error: unreadable elevation TIFF header") from exc
        self.across = math.ceil(self.width / self.size)
        self.cache = {}

    def _tag(self, tag):
        kind, number, slot = self.tags[tag]
        width = {2: 1, 3: 2, 4: 4, 12: 8}[kind]
        size = width * number
        at = slot if size <= 4 else struct.unpack_from("<I", self.head, slot)[0]
        data = self.head[at:at + size] if at + size <= len(self.head) else exact_range(self.url, at, size)
        return data if kind == 2 else struct.unpack(f"<{number}{ {3: 'H', 4: 'I', 12: 'd'}[kind] }", data)

    def rows(self, row0, row1, col0, col1):
        """Yield (row, col, values) runs inside the given window, clipped to the file."""
        row0, col0 = max(row0, 0), max(col0, 0)
        row1, col1 = min(row1, self.height), min(col1, self.width)
        if row0 >= row1 or col0 >= col1:
            return
        size = self.size
        for ty in range(row0 // size, (row1 - 1) // size + 1):
            for tx in range(col0 // size, (col1 - 1) // size + 1):
                index = ty * self.across + tx
                if not self.lengths[index]:
                    continue  # an unwritten tile is nodata
                r0, r1 = max(row0 - ty * size, 0), min(row1 - ty * size, size)
                c0, c1 = max(col0 - tx * size, 0), min(col1 - tx * size, size)
                data = exact_range(self.url, self.offsets[index], self.lengths[index])
                with names_file(self.url):
                    tile = decode_lerc2(data, size, (r0, r1, c0, c1))
                for r in range(r0, r1):
                    values = tile[r * size + c0:r * size + c1]
                    yield ty * size + r, tx * size + c0, [
                        None if v is None or v == self.nodata or v < -1000 else v for v in values]

    def value(self, east, north):
        col, row = math.floor((east - self.west) / self.pixel), math.floor((self.north - north) / self.pixel)
        for _, _, values in self.rows(row, row + 1, col, col + 1):
            return values[0]
        return None


def empty_grid(window):
    """window is (east0, north0, east1, north1) in whole metres. Row 0 is the southernmost metre."""
    return [[None] * (window[2] - window[0]) for _ in range(window[3] - window[1])]


def add_sheet(grid, window, cog):
    """Copy one 1 m sheet into the grid, so an area can span several sheets."""
    if cog.pixel != 1 or cog.west % 1 or cog.north % 1:
        raise RasterError("Source schema error: elevation sheet is not on the whole-metre 1 m grid")
    west, north = int(cog.west), int(cog.north)
    for row, col, values in cog.rows(north - window[3], north - window[1], window[0] - west, window[2] - west):
        target = grid[north - 1 - row - window[1]]
        start = west + col - window[0]
        target[start:start + len(values)] = values


def _blocks(grid, window, size):
    """Mean of each size x size block on the absolute grid, as {(block row): (first column, values)}."""
    first_col, end_col = -(-window[0] // size), window[2] // size
    out = {}
    for row in range(-(-window[1] // size), window[3] // size):
        lines = [grid[row * size + k - window[1]] for k in range(size)]
        if size == 1:
            out[row] = lines[0]
            continue
        values = []
        for col in range(first_col, end_col):
            at = col * size - window[0]
            block = [v for line in lines for v in line[at:at + size]]
            values.append(None if None in block else sum(block) / len(block))
        out[row] = values
    return first_col, out


def percentile(ordered, share):
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def terrain(grid, window, polygons, threshold):
    """Slope statistics per block size with how much of the area each covers, aspect and elevation range."""
    slopes, coverage, aspect, heights = {}, {}, None, []
    for size in CELL_SIZES:
        first_col, blocks = _blocks(grid, window, size)
        angles, gradients, wanted = [], [], 0
        for row, start, end in boundary.cells(polygons, size):
            wanted += end - start
            south, mid, north = blocks.get(row - 1), blocks.get(row), blocks.get(row + 1)
            if None in (south, mid, north):
                raise RasterError("Internal error: terrain margin is missing")
            for col in range(start - first_col, end - first_col):
                a, b, c = north[col - 1:col + 2]
                d, centre, f = mid[col - 1:col + 2]
                g, h, i = south[col - 1:col + 2]
                if size == 1 and centre is not None:
                    heights.append(centre)
                if None in (a, b, c, d, centre, f, g, h, i):
                    continue
                east = (c + 2 * f + i - a - 2 * d - g) / (8 * size)
                up = (a + 2 * b + c - g - 2 * h - i) / (8 * size)
                angles.append(math.degrees(math.atan(math.hypot(east, up))))
                if size == CELL_SIZES[-1]:
                    gradients.append((east, up))
        label = f"{size}m"
        coverage[label] = {"cells": len(angles), "cells_in_area": wanted}
        if angles:
            angles.sort()
            slopes[label] = {"cells": len(angles), "cells_in_area": wanted,
                             "mean": round(sum(angles) / len(angles), 2), "median": round(percentile(angles, .5), 2),
                             "p90": round(percentile(angles, .9), 2), "max": round(angles[-1], 2),
                             "share_over_threshold": round(sum(a > threshold for a in angles) / len(angles), 4)}
        else:
            slopes[label] = None
        if gradients:
            aspect = {**_aspect(gradients), "cells_in_area": wanted}
    return {"coverage": coverage, "slope_deg": slopes, "downslope_aspect": aspect,
            "elevation_m": {"min": round(min(heights), 2), "mean": round(sum(heights) / len(heights), 2),
                            "max": round(max(heights), 2)} if heights else None}


def _aspect(gradients):
    bearing = lambda east, up: math.degrees(math.atan2(-east, -up)) % 360
    counts, flat = dict.fromkeys(SECTORS, 0), 0
    for east, up in gradients:
        if math.degrees(math.atan(math.hypot(east, up))) < FLAT_BELOW:
            flat += 1
        else:
            counts[SECTORS[int((bearing(east, up) + 22.5) // 45) % 8]] += 1
    n = len(gradients)
    east, up = sum(g[0] for g in gradients) / n, sum(g[1] for g in gradients) / n
    tilt = math.degrees(math.atan(math.hypot(east, up)))
    overall = round(bearing(east, up)) % 360 if tilt >= .1 else None
    return {"cell_size": "10m", "cells": n, "overall_bearing_deg": overall,
            "overall_direction": SECTORS[int((overall + 22.5) // 45) % 8] if overall is not None else None,
            "overall_tilt_deg": round(tilt, 2),
            "share_by_direction": {k: round(v / n, 4) for k, v in counts.items()},
            "share_flat_under_2deg": round(flat / n, 4)}
