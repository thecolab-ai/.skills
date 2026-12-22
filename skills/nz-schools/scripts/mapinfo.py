"""Minimal reader for region objects in a native MapInfo table (.DAT, .ID, .MAP).

Only what the Ministry's enrolment-zone table uses is implemented: region objects,
the integer/char/date column types and the New Zealand Transverse Mercator grid.
Anything else raises MapInfoError, so a changed file stops the command instead of
giving a wrong answer.
"""
from __future__ import annotations

import math
import re
import struct
from datetime import date
from typing import Any, Iterator

MAGIC = 42424242
OBJECT_BLOCK, COORD_BLOCK = 2, 3
OBJECT_HEADER, COORD_HEADER = 20, 8
# Region type code -> (compressed coordinates, 32-bit point counts for large shapes).
REGION_TYPES = {0x0D: (True, False), 0x0E: (False, False), 0x2E: (True, True), 0x2F: (False, True)}
NZTM = (173.0, 0.0, 0.9996, 1_600_000.0, 10_000_000.0)
TRANSVERSE_MERCATOR, METRES = 8, 7

Ring = list[tuple[int, int]]


class MapInfoError(ValueError):
    """The table is damaged or uses a feature this reader does not support."""


def _unpack(layout: str, data: bytes, offset: int) -> tuple:
    if offset < 0:
        raise MapInfoError("negative offset in the zone file")
    try:
        return struct.unpack_from("<" + layout, data, offset)
    except struct.error as exc:
        raise MapInfoError("the zone file is truncated") from exc


def parse_tab(text: str) -> list[tuple[str, str, int]]:
    """Column definitions from the .TAB file as (name, type, byte width)."""
    if not re.search(r"Type\s+NATIVE\b", text):
        raise MapInfoError("the zone table is not in native MapInfo format")
    count = re.search(r"^\s*Fields\s+(\d+)\s*$", text, re.M)
    columns = []
    for name, kind, width in re.findall(r"^\s*(\w+)\s+(Integer|Date|Char)\s*(?:\((\d+)\))?[^;\n]*;", text, re.M):
        if kind == "Char" and not width:
            raise MapInfoError(f"column {name} has no width")
        columns.append((name, kind, int(width) if kind == "Char" else 4))
    if not count or int(count.group(1)) != len(columns):
        raise MapInfoError("the zone table has columns of an unsupported type")
    return columns


def _value(kind: str, raw: bytes) -> Any:
    if kind == "Integer":
        return struct.unpack("<i", raw)[0]
    if kind == "Char":
        return raw.split(b"\0")[0].decode("cp1252", "replace").strip()
    year, month, day = struct.unpack("<HBB", raw)
    if not (year or month or day):
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError as exc:
        raise MapInfoError("the zone table holds an impossible date") from exc


def read_records(columns: list[tuple[str, str, int]], dat: bytes) -> list[dict[str, Any] | None]:
    """All rows of the .DAT file. Deleted rows are None, to keep row numbers."""
    count, start, size = _unpack("IHH", dat, 4)
    if size != 1 + sum(width for _name, _kind, width in columns) or start + count * size > len(dat):
        raise MapInfoError("the zone table's row layout does not match its column list")
    rows: list[dict[str, Any] | None] = []
    for number in range(count):
        at = start + number * size
        if dat[at : at + 1] == b"*":
            rows.append(None)
            continue
        at += 1
        row = {}
        for name, kind, width in columns:
            row[name] = _value(kind, dat[at : at + width])
            at += width
        rows.append(row)
    return rows


class RegionMap:
    """Region geometry from a .MAP file, in whole file units."""

    def __init__(self, data: bytes, ids: bytes):
        self.data, self.ids = data, ids
        magic, _version, self.block = _unpack("ihH", data, 0x100)
        if magic != MAGIC:
            raise MapInfoError("the zone geometry is not a MapInfo .MAP file")
        if self.block < 512 or self.block % 512:
            raise MapInfoError("the zone geometry has an unsupported block size")
        self.quadrant = _unpack("B", data, 0x161)[0]
        projection, _datum, units = _unpack("3B", data, 0x16D)
        self.x_scale, self.y_scale, self.x_shift, self.y_shift = _unpack("4d", data, 0x170)
        if (projection, units) != (TRANSVERSE_MERCATOR, METRES) or _unpack("5d", data, 0x190) != NZTM:
            raise MapInfoError("the zone geometry is not on the NZTM2000 grid")
        if self.quadrant != 1 or not self.x_scale or not self.y_scale:
            raise MapInfoError("the zone geometry uses an unsupported coordinate origin")

    def to_units(self, easting: float, northing: float) -> tuple[float, float]:
        return easting * self.x_scale + self.x_shift, northing * self.y_scale + self.y_shift

    def _object(self, number: int) -> tuple[int, int, int, bool, bool, tuple[int, int], tuple[int, int, int, int]] | None:
        """(coordinate pointer, byte size, ring count, compressed, large, origin, bounds), or None without geometry."""
        pointer = _unpack("i", self.ids, number * 4)[0]
        if pointer == 0:
            return None
        block = pointer - pointer % self.block
        if _unpack("H", self.data, block)[0] != OBJECT_BLOCK:
            raise MapInfoError("a zone points outside the object blocks")
        kind, object_id, coords, size = _unpack("Biii", self.data, pointer)
        if kind not in REGION_TYPES:
            raise MapInfoError(f"unsupported map object type 0x{kind:02x}")
        if object_id != number + 1:
            raise MapInfoError("zone geometry and zone records are out of step")
        compressed, large = REGION_TYPES[kind]
        at = pointer + 13
        sections = _unpack("H", self.data, at)[0]
        at += 2
        if not sections:
            raise MapInfoError("a zone has no polygons")
        if compressed:
            at += 4
            origin = _unpack("2i", self.data, at)
            a, b, c, d = _unpack("4h", self.data, at + 8)
            bounds = (a + origin[0], b + origin[1], c + origin[0], d + origin[1])
        else:
            origin = (0, 0)
            bounds = _unpack("4i", self.data, at + 8)
        bounds = (min(bounds[0], bounds[2]), min(bounds[1], bounds[3]), max(bounds[0], bounds[2]), max(bounds[1], bounds[3]))
        return coords, size & 0x7FFFFFFF, sections, compressed, large, origin, bounds

    def _coordinates(self, pointer: int, size: int) -> bytes:
        """Read `size` bytes that may run through a chain of coordinate blocks."""
        out = bytearray()
        block = pointer - pointer % self.block
        at = pointer - block
        for _ in range(len(self.data) // self.block + 1):
            kind, used, following = _unpack("HHi", self.data, block)
            if kind != COORD_BLOCK or at < COORD_HEADER:
                raise MapInfoError("a zone points outside the coordinate blocks")
            out += self.data[block + at : block + COORD_HEADER + used]
            if len(out) >= size:
                return bytes(out[:size])
            if following <= 0:
                break
            block, at = following, COORD_HEADER
        raise MapInfoError("a zone's coordinates are cut short")

    def polygons(self, number: int) -> Iterator[tuple[Ring, list[Ring]]]:
        """Yield (outer ring, holes) for a record's region."""
        found = self._object(number)
        if found is None:
            return
        pointer, size, sections, compressed, large, origin, bounds = found
        raw = self._coordinates(pointer, size)
        points_layout, point_size = ("h", 4) if compressed else ("i", 8)
        head = ("i" if large else "H") + "H4" + points_layout + "i"
        head_size = struct.calcsize("<" + head)
        # Offsets count uncompressed points after headers of this nominal size. A
        # large header is written as 26 bytes but counted as 28.
        nominal_head = 28 if large else 24
        rings: list[tuple[Ring, int]] = []
        for section in range(sections):
            fields = _unpack(head, raw, section * head_size)
            count, holes, offset = fields[0], fields[1], fields[-1]
            first = (offset - nominal_head * sections) / 8
            if count < 3 or holes < 0 or first < 0 or first != int(first):
                raise MapInfoError("a zone has an unreadable polygon header")
            start = sections * head_size + int(first) * point_size
            flat = _unpack(f"{count * 2}{points_layout}", raw, start)
            ring = [(x + origin[0], y + origin[1]) for x, y in zip(flat[::2], flat[1::2])]
            if any(not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]) for x, y in ring):
                raise MapInfoError("a zone's points fall outside its own bounds")
            rings.append((ring, holes))
        at = 0
        while at < len(rings):
            outer, holes = rings[at]
            if at + holes >= len(rings):
                raise MapInfoError("a zone's hole count does not match its polygons")
            yield outer, [ring for ring, _none in rings[at + 1 : at + 1 + holes]]
            at += 1 + holes

    def has_geometry(self, number: int) -> bool:
        return self._object(number) is not None

    def near(self, number: int, x: float, y: float, metres: float) -> bool:
        """Whether a point is in the region's bounding box, widened by a margin."""
        found = self._object(number)
        if found is None:
            return False
        left, low, right, high = found[6]
        dx, dy = metres * self.x_scale, metres * self.y_scale
        return left - dx <= x <= right + dx and low - dy <= y <= high + dy

    def contains(self, number: int, x: float, y: float) -> bool:
        if not self.near(number, x, y, 0):
            return False
        return any(in_ring(outer, x, y) and not any(in_ring(hole, x, y) for hole in holes) for outer, holes in self.polygons(number))

    def edge_distance_m(self, number: int, x: float, y: float) -> float:
        """Metres from a point to the nearest edge of the region."""
        best = math.inf
        px, py = x / self.x_scale, y / self.y_scale
        for outer, holes in self.polygons(number):
            for ring in (outer, *holes):
                previous = ring[-1]
                for current in ring:
                    ax, ay = previous[0] / self.x_scale, previous[1] / self.y_scale
                    dx, dy = current[0] / self.x_scale - ax, current[1] / self.y_scale - ay
                    length = dx * dx + dy * dy
                    t = 0.0 if not length else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
                    best = min(best, math.hypot(px - ax - t * dx, py - ay - t * dy))
                    previous = current
        return best


def in_ring(ring: Ring, x: float, y: float) -> bool:
    inside = False
    x1, y1 = ring[-1]
    for x2, y2 in ring:
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
        x1, y1 = x2, y2
    return inside


def to_nztm(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 degrees to NZTM2000 metres (GRS80, LINZ transverse Mercator series)."""
    a, f = 6378137.0, 1 / 298.257222101
    lon0, _lat0, k0, false_e, false_n = NZTM
    e2 = 2 * f - f * f
    e4, e6 = e2 * e2, e2 * e2 * e2
    phi = math.radians(lat)
    s, c = math.sin(phi), math.cos(phi)
    m = a * (
        (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
        - 3 / 8 * (e2 + e4 / 4 + 15 * e6 / 128) * math.sin(2 * phi)
        + 15 / 256 * (e4 + 3 * e6 / 4) * math.sin(4 * phi)
        - 35 * e6 / 3072 * math.sin(6 * phi)
    )
    rho = a * (1 - e2) / (1 - e2 * s * s) ** 1.5
    nu = a / math.sqrt(1 - e2 * s * s)
    psi, t = nu / rho, math.tan(phi)
    w = math.radians(lon - lon0)
    wc = w * c
    north = w * w / 2 * nu * s * c * (
        1
        + wc**2 / 12 * (4 * psi**2 + psi - t**2)
        + wc**4 / 360 * (8 * psi**4 * (11 - 24 * t**2) - 28 * psi**3 * (1 - 6 * t**2) + psi**2 * (1 - 32 * t**2) - 2 * psi * t**2 + t**4)
        + wc**6 / 20160 * (1385 - 3111 * t**2 + 543 * t**4 - t**6)
    )
    east = nu * wc * (
        1
        + wc**2 / 6 * (psi - t**2)
        + wc**4 / 120 * (4 * psi**3 * (1 - 6 * t**2) + psi**2 * (1 + 8 * t**2) - 2 * psi * t**2 + t**4)
        + wc**6 / 5040 * (61 - 479 * t**2 + 179 * t**4 - t**6)
    )
    return false_e + k0 * east, false_n + k0 * (m + north)
