"""Drawn boundaries and circles as planar rings, with scanline cell selection. Stdlib only."""
from __future__ import annotations

import json
import math
from pathlib import Path

MAX_VERTICES = 1000
MAX_FILE_BYTES = 2_000_000


class BoundaryError(ValueError):
    """The supplied point, radius or boundary cannot be used."""


def check_nz(lon, lat):
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise BoundaryError("Longitude and latitude must be finite numbers")
    if not ((165 <= lon <= 180 or -180 <= lon <= -175) and -53 <= lat <= -33):
        hint = "; longitude and latitude look swapped" if -53 <= lon <= -33 else ""
        raise BoundaryError(f"{lon}, {lat} is not a WGS84 longitude, latitude in New Zealand{hint}")


def load(path):
    """Return the polygons of one GeoJSON Polygon or MultiPolygon as lon/lat rings."""
    try:
        if Path(path).stat().st_size > MAX_FILE_BYTES:
            raise BoundaryError("Boundary file is larger than 2 MB")
        doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise BoundaryError(f"Could not read the boundary file: {exc.strerror}") from exc
    except ValueError as exc:
        if isinstance(exc, BoundaryError):
            raise
        raise BoundaryError("Boundary file is not valid JSON") from exc
    if isinstance(doc, dict) and doc.get("type") == "FeatureCollection":
        features = doc.get("features")
        if not isinstance(features, list) or len(features) != 1:
            raise BoundaryError("Boundary file must hold exactly one feature; use one file per paddock")
        doc = features[0]
    if isinstance(doc, dict) and doc.get("type") == "Feature":
        doc = doc.get("geometry")
    if not isinstance(doc, dict) or doc.get("type") not in ("Polygon", "MultiPolygon"):
        raise BoundaryError("Boundary must be a GeoJSON Polygon or MultiPolygon")
    polygons = [doc.get("coordinates")] if doc["type"] == "Polygon" else doc.get("coordinates")
    try:
        polygons = [[[(float(p[0]), float(p[1])) for p in ring] for ring in rings] for rings in polygons]
    except (TypeError, ValueError, IndexError, KeyError) as exc:
        raise BoundaryError("Boundary coordinates are malformed") from exc
    if not polygons or any(not rings for rings in polygons):
        raise BoundaryError("Boundary is empty")
    if sum(len(ring) for rings in polygons for ring in rings) > MAX_VERTICES:
        raise BoundaryError(f"Boundary has more than {MAX_VERTICES} vertices; simplify it")
    for rings in polygons:
        for ring in rings:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise BoundaryError("Each boundary ring needs at least four positions and must be closed")
            for lon, lat in ring:
                check_nz(lon, lat)
    return polygons


def circle(x, y, radius, steps=72):
    ring = [(x + radius * math.cos(2 * math.pi * i / steps),
             y + radius * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
    return [[ring + ring[:1]]]


def centroid(polygons):
    points = [p for rings in polygons for p in rings[0][:-1]]
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def _ring_area(ring):
    ox, oy = ring[0]  # a local origin keeps precision with large grid coordinates
    return abs(sum((a[0] - ox) * (b[1] - oy) - (b[0] - ox) * (a[1] - oy) for a, b in zip(ring, ring[1:]))) / 2


def area(polygons):
    return sum(_ring_area(rings[0]) - sum(_ring_area(hole) for hole in rings[1:]) for rings in polygons)


def bounds(polygons):
    points = [p for rings in polygons for ring in rings for p in ring]
    return (min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points))


def check_simple(polygons):
    """Reject crossing edges, whose inside would be ambiguous."""
    edges = [e for rings in polygons for ring in rings for e in zip(ring, ring[1:]) if e[0] != e[1]]
    side = lambda a, b, p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i + 1:]:
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                raise BoundaryError("Boundary edges cross each other; redraw it without overlaps")
    if area(polygons) <= 0:
        raise BoundaryError("Boundary has no area")


def spans(polygons, y):
    """Inside x-intervals on the horizontal line y (even-odd rule, holes excluded)."""
    xs = sorted(p[0] + (y - p[1]) * (q[0] - p[0]) / (q[1] - p[1])
                for rings in polygons for ring in rings for p, q in zip(ring, ring[1:])
                if (p[1] > y) != (q[1] > y))
    return list(zip(xs[::2], xs[1::2]))


def cells(polygons, size):
    """Yield (row, first column, end column) for grid cells whose centre is inside."""
    _, y0, _, y1 = bounds(polygons)
    for row in range(math.floor(y0 / size), math.floor(y1 / size) + 1):
        for a, b in spans(polygons, (row + .5) * size):
            first, end = math.ceil(a / size - .5), math.ceil(b / size - .5)
            if end > first:
                yield row, first, end


def whole_cells(polygons, size):
    """The (column, row) of grid cells that lie entirely inside: no edge passes through them."""
    cut = set()
    for a, b in (e for rings in polygons for ring in rings for e in zip(ring, ring[1:])):
        (x0, y0), (x1, y1) = sorted((a, b), key=lambda p: p[1])
        for row in range(math.floor(y0 / size), math.ceil(y1 / size)):
            left, right = x0, x1
            if y1 > y0:  # the part of the edge inside this row
                left, right = (x0 + (min(max(y, y0), y1) - y0) * (x1 - x0) / (y1 - y0) for y in (row * size, (row + 1) * size))
            left, right = sorted((left, right))
            cut.update((col, row) for col in range(math.floor(left / size), math.ceil(right / size)))
    return [(col, row) for row, first, end in cells(polygons, size) for col in range(first, end) if (col, row) not in cut]
