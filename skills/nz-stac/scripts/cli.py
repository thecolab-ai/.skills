#!/usr/bin/env python3
"""Bounded, keyless tile discovery from LINZ's static public STAC catalogues."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import shlex
import sys
from datetime import datetime, timezone
from functools import lru_cache
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import boundary  # noqa: E402
import dem  # noqa: E402

ROOTS = {
    "elevation": "https://nz-elevation.s3.ap-southeast-2.amazonaws.com/catalog.json",
    "imagery": "https://nz-imagery.s3.ap-southeast-2.amazonaws.com/catalog.json",
    "coastal": "https://nz-coastal.s3.ap-southeast-2.amazonaws.com/catalog.json",
}
HOSTS = {urlparse(url).hostname for url in ROOTS.values()}
PUBLISHER = "Toitū Te Whenua Land Information New Zealand"
MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_CANDIDATES = 100
NATIONAL_DEM = "elevation:new-zealand/new-zealand/dem_1m/2193"
NATIONAL_DATUM = "NZVD2016"  # LINZ dataset page for the national LiDAR 1 m DEM
SLOPE_MAX_HA = 100
SLOPE_MAX_WINDOW_HA = 300
MAX_SURVEY_TILES = 12
PAIR_MAX_CANDIDATES = 12
PAIR_MAX_BBOX_SPAN = 0.02
PAIR_MIN_AREA = 1e-14  # square degrees, excluding edge contact and rounding artefacts
IMAGERY_BASE = ROOTS["imagery"].removesuffix("catalog.json")
AERIAL_PATH = re.compile(r"[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_.-]*/(?:rgb|rgbnir)/2193")
CAPTURE_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})")
ERROR_TYPES = ("invalid_input", "missing_configuration", "blocked", "upstream_unavailable",
               "schema_failure", "unsupported_operation")


class SourceError(Exception):
    def __init__(self, message, code=6, retry_after=None, url=None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after
        self.url = url  # the file that failed, when one did


def safe_url(url):
    parsed = urlparse(url)
    if (parsed.scheme != "https" or parsed.hostname not in HOSTS
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or parsed.query or parsed.fragment):
        raise SourceError("Only public LINZ elevation, imagery, or coastal bucket HTTPS URLs are supported", 2)
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceError("network error: unexpected LINZ imagery redirect", 5)


@lru_cache(maxsize=128)
def fetch_json(url, *, direct=False):
    try:
        return _fetch_json(url, direct)
    except SourceError as exc:
        exc.url = exc.url or url
        raise


def _fetch_json(url, direct):
    safe_url(url)
    try:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "TheColab-nz-stac/1"})
        handlers = (ProxyHandler({}), NoRedirect()) if direct else (SafeRedirect(),)
        with build_opener(*handlers).open(request, timeout=10) as response:
            data = response.read(MAX_JSON_BYTES + 1)
        if len(data) > MAX_JSON_BYTES:
            raise SourceError("STAC metadata exceeds the 16 MiB limit; narrow the collection", 7)
        doc = json.loads(data)
        if not isinstance(doc, dict):
            raise SourceError("STAC response must be a JSON object")
        return doc
    except HTTPError as exc:
        code = 4 if exc.code in (403, 429) else 5
        if exc.code == 404:
            raise SourceError(f"Collection or tile was not found: {url}", 2) from exc
        raise SourceError(f"network error: HTTP {exc.code} from {url}", code, exc.headers.get("Retry-After")) from exc
    except (URLError, TimeoutError, OSError, IncompleteRead) as exc:
        raise SourceError(f"network error: could not retrieve {url}", 5) from exc
    except (ValueError, UnicodeError) as exc:
        raise SourceError(f"Source schema error: invalid STAC JSON from {url}") from exc


def source_metadata(url):
    return {"source_url": url, "publisher": PUBLISHER,
            "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}


def provenance(url, licence=None, latest=None):
    return {**source_metadata(url), "licence": licence, "latest_data": latest}


def links(doc, rel):
    if not isinstance(doc.get("links"), list):
        raise SourceError("Source schema error: missing STAC links")
    result = [link for link in doc["links"] if isinstance(link, dict) and link.get("rel") == rel]
    if any(not isinstance(link.get("href"), str) for link in result):
        raise SourceError("Source schema error: STAC link has no href")
    return result


def selector(url):
    for kind, root in ROOTS.items():
        base = root.removesuffix("catalog.json")
        if url.startswith(base) and url.endswith("/collection.json"):
            return kind + ":" + url[len(base):].removesuffix("/collection.json")
    raise SourceError("Use a collection selector from collections, or its collection.json HTTPS URL", 2)


def collection_url(value):
    if value.startswith("https://"):
        url = safe_url(value)
        selector(url)
        return url
    kind, sep, path = value.partition(":")
    if not sep or kind not in ROOTS or not path or ".." in path or path.startswith("/"):
        raise SourceError("Use elevation:<path>, imagery:<path>, or coastal:<path> from collections", 2)
    url = urljoin(ROOTS[kind], path.rstrip("/") + "/collection.json")
    safe_url(url)
    return url


def title_fields(title, url):
    path = urlparse(url).path
    years = re.search(r"\((\d{4}(?:-\d{4})?)\)", title)
    resolution = re.search(r"(?:^|[_/ ])(\d+(?:\.\d+)?)m(?:[/_ ]|$)", path + " " + title)
    product = "DEM" if "/dem_" in path else "DSM" if "/dsm_" in path else "infrared" if "/rgbnir/" in path else "RGB" if "/rgb/" in path else "unknown"
    return {"year": years.group(1) if years else None,
            "resolution_m": float(resolution.group(1)) if resolution else None, "product": product}


def collection_summary(doc, url):
    if doc.get("type") != "Collection" or not isinstance(doc.get("id"), str):
        raise SourceError("Source schema error: expected a STAC Collection with an id")
    fields = title_fields(doc.get("title", ""), url)
    interval = doc.get("extent", {}).get("temporal", {}).get("interval", [])
    latest = max((i[1] for i in interval if len(i) == 2 and i[1]), default=None)
    return {"collection": selector(url), "stac_id": doc["id"], "title": doc.get("title"),
            "description": doc.get("description"), "kind": selector(url).split(":")[0],
            "region": doc.get("linz:region"), **fields,
            "resolution_m": doc.get("gsd", fields["resolution_m"]),
            "extent": doc.get("extent"), "providers": doc.get("providers", []),
            "updated": doc.get("updated"), "tile_count": len(links(doc, "item")),
            **provenance(url, doc.get("license"), latest)}


def list_collections(kind, region=None, limit=100, offset=0):
    if region is not None and not region.strip():
        raise SourceError("--region was given an empty value: give a region or leave it out", 2)
    root = ROOTS[kind]
    doc = fetch_json(root)
    if doc.get("type") != "Catalog":
        raise SourceError("Source schema error: expected a STAC Catalog")
    records = []
    for link in links(doc, "child"):
        url = safe_url(urljoin(root, link["href"]))
        key = selector(url)
        area = key.split(":", 1)[1].split("/")[0]
        if region and area != region.lower().replace(" ", "-"):
            continue
        title = link.get("title", "")
        fields = title_fields(title, url)
        records.append({"collection": key, "kind": kind, "region": area, "title": title,
                        **fields, **provenance(url, latest=fields["year"])})
    return {"command": "collections", "kind": kind, "count": len(records[offset:offset + limit]),
            "matched": len(records), "offset": offset, "limit": limit,
            "truncated": offset + limit < len(records), "collections": records[offset:offset + limit],
            "metadata_basis": "Published catalogue titles and paths; info returns collection licence and capture interval",
            **provenance(root)}


def parse_bbox(value):
    try:
        values = [float(v) for v in value.split(",")]
        if len(values) != 4 or not all(math.isfinite(v) for v in values):
            raise ValueError
        x1, y1, x2, y2 = values
        if not (-180 <= x1 <= x2 <= 180 and -90 <= y1 <= y2 <= 90):
            raise ValueError
        return values
    except ValueError as exc:
        raise argparse.ArgumentTypeError("bbox must be minLon,minLat,maxLon,maxLat in WGS84; no antimeridian crossing") from exc


def nztm(lon, lat):
    """GRS80 transverse Mercator series, EPSG:2193; used only for candidate selection."""
    if not (165 <= lon <= 180 and -48 <= lat <= -33):
        raise SourceError("Tile-grid search supports mainland NZ (165..180 E, 48..33 S); Chatham Islands require another CRS", 7)
    a = 6378137.0
    f = 1 / 298.257222101
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi = math.radians(lat)
    dl = math.radians(lon - 173)
    sn, cs, tn = math.sin(phi), math.cos(phi), math.tan(phi)
    n = a / math.sqrt(1 - e2 * sn * sn)
    t, c, aa = tn * tn, ep2 * cs * cs, cs * dl
    m = a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
             + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
             - 35 * e2**3 / 3072 * math.sin(6 * phi))
    east = 1600000 + .9996 * n * (aa + (1 - t + c) * aa**3 / 6
                                   + (5 - 18 * t + t*t + 72*c - 58*ep2) * aa**5 / 120)
    north = 10000000 + .9996 * (m + n * tn * (aa*aa / 2
              + (5 - t + 9*c + 4*c*c) * aa**4 / 24
              + (61 - 58*t + t*t + 600*c - 330*ep2) * aa**6 / 720))
    return east, north


def grid_bounds(name):
    """LINZ Topo50 grid: sheet origin and row/column subtiles, in NZTM metres."""
    match = re.fullmatch(r"([A-Z]{2})(\d{2})(?:_(10000|5000|2000|1000|500)_(\d{4}|\d{6}))?", name)
    if not match:
        raise SourceError(f"Unsupported tile naming scheme: {name}; use a Topo50 NZTM collection", 7)
    row, col, scale, sub = match.groups()
    if row in ("BI", "BO", "CI") or not ("AS" <= row <= "CK"):
        raise SourceError(f"Unsupported mainland map sheet: {row}", 7)
    row_index = (ord(row[0]) - 65) * 26 + ord(row[1]) - ord("S")
    row_index -= sum(row > missing for missing in ("BI", "BO", "CI"))
    west, north = 988000 + int(col) * 24000, 6234000 - row_index * 36000
    width, height = 24000, 36000
    if scale:
        digits = 3 if scale == "500" else 2
        if len(sub) != 2 * digits:
            raise SourceError(f"Unsupported subtile name: {name}", 7)
        y, x = int(sub[:digits]), int(sub[digits:])
        width, height = 24000 * int(scale) / 50000, 36000 * int(scale) / 50000
        if not (1 <= x <= 50000 / int(scale) and 1 <= y <= 50000 / int(scale)):
            raise SourceError(f"Invalid subtile index: {name}")
        west += (x - 1) * width
        north -= (y - 1) * height
    return [west, north - height, west + width, north]


def intersects(a, b):
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def point_in_ring(point, ring):
    x, y = point
    inside = False
    for p, q in zip(ring, ring[1:]):
        cross = (x - p[0]) * (q[1] - p[1]) - (y - p[1]) * (q[0] - p[0])
        if abs(cross) < 1e-12 and min(p[0], q[0]) <= x <= max(p[0], q[0]) and min(p[1], q[1]) <= y <= max(p[1], q[1]):
            return True
        if (p[1] > y) != (q[1] > y) and x < (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]) + p[0]:
            inside = not inside
    return inside


def segment_hits_bbox(p, q, bbox):
    # Liang-Barsky clipping also handles a zero-area point bbox.
    low, high = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for direction, distance in ((-dx, p[0]-bbox[0]), (dx, bbox[2]-p[0]),
                                (-dy, p[1]-bbox[1]), (dy, bbox[3]-p[1])):
        if direction == 0:
            if distance < 0:
                return False
        elif direction < 0:
            low = max(low, distance / direction)
        else:
            high = min(high, distance / direction)
        if low > high:
            return False
    return True


def geometry_hits_bbox(geometry, bbox):
    kind = geometry.get("type")
    if kind not in ("Polygon", "MultiPolygon"):
        raise SourceError("Source schema error: tile footprint must be Polygon or MultiPolygon")
    polygons = [geometry["coordinates"]] if kind == "Polygon" else geometry["coordinates"]
    corners = [(bbox[x], bbox[y]) for x in (0, 2) for y in (1, 3)]
    for rings in polygons:
        if any(point_in_ring(c, rings[0]) and not any(point_in_ring(c, hole) for hole in rings[1:]) for c in corners):
            return True
        if any(segment_hits_bbox(p, q, bbox) for ring in rings for p, q in zip(ring, ring[1:])):
            return True
    return False


def candidate_links(doc, url, bbox):
    if not urlparse(url).path.endswith("/2193/collection.json"):
        raise SourceError("Tile-grid search requires an EPSG:2193 Topo50 collection", 7)
    # Sample edges as well as corners; 100 m padding conservatively covers series
    # approximation and curved WGS84 edges. Final filtering uses STAC geometry.
    points = []
    for i in range(21):
        x = bbox[0] + (bbox[2] - bbox[0]) * i / 20
        y = bbox[1] + (bbox[3] - bbox[1]) * i / 20
        points.extend((nztm(x, bbox[1]), nztm(x, bbox[3]), nztm(bbox[0], y), nztm(bbox[2], y)))
    projected = [min(p[0] for p in points)-100, min(p[1] for p in points)-100,
                 max(p[0] for p in points)+100, max(p[1] for p in points)+100]
    candidates = []
    for link in links(doc, "item"):
        item_url = safe_url(urljoin(url, link["href"]))
        name = urlparse(item_url).path.rsplit("/", 1)[-1].removesuffix(".json")
        if intersects(grid_bounds(name), projected):
            candidates.append(item_url)
    if len(candidates) > MAX_CANDIDATES:
        raise SourceError(f"bbox selects {len(candidates)} candidate tiles (maximum {MAX_CANDIDATES}); use a smaller bbox", 7)
    return candidates


def tile_record(item, url, summary):
    if item.get("type") != "Feature" or not item.get("id") or not item.get("geometry"):
        raise SourceError("Source schema error: expected a STAC tile Feature with id and footprint")
    props = item.get("properties", {})
    latest = props.get("end_datetime") or props.get("datetime") or summary["latest_data"]
    assets = []
    for key, asset in item.get("assets", {}).items():
        if "cloud-optimized" in asset.get("type", ""):
            cog_url = safe_url(urljoin(url, asset["href"]))
            assets.append({"key": key, "url": cog_url, "type": asset["type"],
                           **provenance(cog_url, summary["licence"], latest)})
    if not assets:
        raise SourceError("Source schema error: tile has no declared cloud-optimised GeoTIFF asset")
    return {"id": item["id"], "collection": summary["collection"], "bbox": item["bbox"],
            "geometry": item["geometry"], "cog_assets": assets,
            "product": summary["product"], "resolution_m": summary["resolution_m"],
            **provenance(url, summary["licence"], latest)}


def find_tiles(value, bbox, limit=20):
    url = collection_url(value)
    doc = fetch_json(url)
    summary = collection_summary(doc, url)
    candidates = candidate_links(doc, url, bbox)
    records, inspected = [], 0
    # A sheet is a rectangle in NZTM. Its longitude and latitude outline cuts straight across the slightly curved
    # edges, so a point a metre or two inside a seam can fall outside it. One centimetre allows for rounding.
    spot = nztm(*bbox[:2]) if tuple(bbox[:2]) == tuple(bbox[2:]) else None
    if spot:
        candidates = [link for link in candidates if intersects(
            grid_bounds(urlparse(link).path.rsplit("/", 1)[-1].removesuffix(".json")),
            [spot[0] - .01, spot[1] - .01, spot[0] + .01, spot[1] + .01])]
    # Stop after one extra match so truncated is accurate without downloading all metadata.
    for item_url in candidates:
        item = fetch_json(item_url)
        inspected += 1
        record = tile_record(item, item_url, summary)
        if spot or (intersects(record["bbox"], bbox) and geometry_hits_bbox(record["geometry"], bbox)):
            records.append(record)
            if len(records) > limit:
                break
    return {"command": "tiles", "collection": summary["collection"], "bbox": bbox,
            "count": min(len(records), limit), "limit": limit, "truncated": len(records) > limit,
            "candidates": len(candidates), "items_inspected": inspected,
            "tiles": records[:limit], **provenance(url, summary["licence"], summary["latest_data"])}


def aerial_collection_url(value):
    path = value.removeprefix(IMAGERY_BASE).removesuffix("/collection.json")
    if value.startswith("imagery:"):
        path = value.removeprefix("imagery:")
    url = IMAGERY_BASE + path + "/collection.json"
    if not AERIAL_PATH.fullmatch(path) or value not in ("imagery:" + path, url):
        raise SourceError("Use an EPSG:2193 RGB or RGB-NIR imagery selector or its collection.json HTTPS URL", 2)
    return url


def capture_window(start, end):
    """Keep the original timestamp strings and compare their actual instants."""
    if start is None or end is None:
        return None
    if not all(isinstance(v, str) and CAPTURE_TIMESTAMP.fullmatch(v) for v in (start, end)):
        raise SourceError("Source schema error: expected timezone-qualified STAC capture timestamps")
    dates = tuple(datetime.fromisoformat(v.replace("Z", "+00:00")) for v in (start, end))
    if dates[0] > dates[1]:
        raise SourceError("Source schema error: STAC capture range is reversed")
    return dates, start, end


def item_capture(properties, survey):
    instant = properties.get("datetime")
    start, end = properties.get("start_datetime"), properties.get("end_datetime")
    if instant is not None and (start is not None or end is not None):
        raise SourceError("Source schema error: conflicting item capture fields")
    if (start is None) != (end is None):
        raise SourceError("Source schema error: incomplete item capture interval")
    item = capture_window(instant, instant) if instant is not None else capture_window(start, end)
    return ("item", item) if item else ("survey", survey)


def side(a, b, point):
    return (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])


def convex_ring(geometry):
    # LINZ Topo50 imagery uses tile rectangles in its native grid. Support
    # convex WGS84 rings, and fail closed on other footprints.
    if geometry.get("type") != "Polygon" or len(geometry["coordinates"]) != 1:
        raise SourceError("Paired coverage requires single-ring convex tile footprints", 7)
    ring = geometry["coordinates"][0]
    if not 4 <= len(ring) <= 17 or ring[0] != ring[-1]:
        raise SourceError("Paired coverage requires closed tile rings with 3 to 16 vertices", 7)
    if any(len(p) != 2 or not (165 <= p[0] <= 180 and -48 <= p[1] <= -33) for p in ring):
        raise SourceError("Source schema error: invalid mainland WGS84 tile coordinates")
    vertices = [tuple(p) for p in ring[:-1]]
    if side(*vertices[:3]) < 0:
        vertices.reverse()
    for i, (a, b) in enumerate(zip(vertices, vertices[1:] + vertices[:1])):
        if any(side(a, b, p) <= 0 for j, p in enumerate(vertices)
               if j not in (i, (i + 1) % len(vertices))):
            raise SourceError("Paired coverage requires strictly convex tile footprints", 7)
    return vertices


def clip_polygon(vertices, boundary):
    """Clip a polygon to each inside half-plane of a convex CCW boundary."""
    for a, b in zip(boundary, boundary[1:] + boundary[:1]):
        if not vertices:
            break
        clipped = []
        prev = vertices[-1]
        previous_side = side(a, b, prev)
        for point in vertices:
            current_side = side(a, b, point)
            if (previous_side < 0 < current_side) or (current_side < 0 < previous_side):
                weight = previous_side / (previous_side - current_side)
                clipped.append(tuple(p + weight * (q - p) for p, q in zip(prev, point)))
            if current_side >= 0:
                clipped.append(point)
            prev, previous_side = point, current_side
        vertices = clipped
    return list(dict.fromkeys(vertices))


def polygon_area(ring):
    return sum(side(ring[0], a, b) for a, b in zip(ring[1:], ring[2:])) / 2


def survey_tiles(url, bbox, boundary):
    doc = fetch_json(url, direct=True)
    # The bucket also holds satellite data, so an RGB path alone is insufficient.
    if not re.search(r"\bAerial (?:Photos|Imagery)\b", doc.get("title", ""), re.IGNORECASE):
        raise SourceError("Paired coverage requires a collection titled as aerial photos or imagery", 7)
    summary = collection_summary(doc, url)
    intervals = doc.get("extent", {}).get("temporal", {}).get("interval", [])
    survey = capture_window(*intervals[0]) if len(intervals) == 1 else None
    try:
        candidates = candidate_links(doc, url, bbox)
    except SourceError as exc:
        if exc.code != 2:
            raise
        raise SourceError("Source schema error: unsafe LINZ imagery item link") from exc
    if len(candidates) > PAIR_MAX_CANDIDATES:
        raise SourceError(f"Paired coverage allows {PAIR_MAX_CANDIDATES} candidates per survey; use a smaller bbox", 7)
    directory = url.removesuffix("collection.json")
    if len(set(candidates)) != len(candidates):
        raise SourceError("Source schema error: duplicate STAC item links")
    for item_url in candidates:
        name = item_url.removeprefix(directory)
        if name == item_url or not re.fullmatch(r"[A-Z0-9_]+\.json", name):
            raise SourceError("Source schema error: expected same-collection LINZ item JSON links")

    tiles = []
    for item_url in candidates:
        try:
            item = fetch_json(item_url, direct=True)
        except SourceError as exc:
            if exc.code != 2:
                raise
            raise SourceError("network error: a linked LINZ imagery item was not found", 5, url=exc.url) from exc
        name = item_url.removeprefix(directory).removesuffix(".json")
        if item.get("collection") != summary["stac_id"] or item.get("id") != name:
            raise SourceError("Source schema error: imagery item identity does not match its link and collection")
        footprint = clip_polygon(convex_ring(item["geometry"]), boundary)
        if polygon_area(footprint) <= PAIR_MIN_AREA:
            continue
        tile = tile_record(item, item_url, summary)
        basis, capture = item_capture(item["properties"], survey)
        tile.pop("geometry")
        tile.pop("bbox")
        tile["collection_url"] = url
        tile["providers"] = summary["providers"]
        tile["capture"] = ({"basis": basis, "start": capture[1], "end": capture[2]} if capture else None)
        tile["latest_data"] = capture[2] if capture else None
        for asset in tile["cog_assets"]:
            asset["latest_data"] = tile["latest_data"]
        tiles.append((tile, footprint, capture[0] if capture else None))
    return summary, len(candidates), tiles


def paired_coverage(first, second, bbox_value, limit):
    left_url, right_url = aerial_collection_url(first), aerial_collection_url(second)
    if left_url.rsplit("/", 3)[0] == right_url.rsplit("/", 3)[0]:
        raise SourceError("Select two different imagery surveys", 2)
    try:
        bbox = parse_bbox(bbox_value)
    except argparse.ArgumentTypeError as exc:
        raise SourceError(str(exc), 2) from exc
    west, south, east, north = bbox
    if not (0 < east - west <= PAIR_MAX_BBOX_SPAN + 1e-12
            and 0 < north - south <= PAIR_MAX_BBOX_SPAN + 1e-12):
        raise SourceError(f"Paired coverage requires a non-empty bbox spanning at most {PAIR_MAX_BBOX_SPAN}° per axis", 2)
    if not (165 <= west < east <= 180 and -48 <= south < north <= -33):
        raise SourceError("Paired coverage supports mainland NZ bboxes (165..180 E, 48..33 S)", 7)
    boundary = [(west, south), (east, south), (east, north), (west, north)]
    left, left_count, left_tiles = survey_tiles(left_url, bbox, boundary)
    right, right_count, right_tiles = survey_tiles(right_url, bbox, boundary)
    if left["stac_id"] == right["stac_id"]:
        raise SourceError("Selectors identify the same STAC collection", 2)

    pairs, common, missing_dates, overlapping_dates = [], 0, 0, 0
    for first_tile, first_ring, first_dates in left_tiles:
        for second_tile, second_ring, second_dates in right_tiles:
            shared = clip_polygon(first_ring, second_ring)
            if polygon_area(shared) <= PAIR_MIN_AREA:
                continue
            common += 1
            if first_dates is None or second_dates is None:
                missing_dates += 1
            elif first_dates[1] < second_dates[0] or second_dates[1] < first_dates[0]:
                earlier, later = ((first_tile, second_tile) if first_dates[1] < second_dates[0]
                                  else (second_tile, first_tile))
                pairs.append({"earlier": earlier, "later": later,
                              "geometry": {"type": "Polygon", "coordinates": [shared + shared[:1]]}})
            else:
                overlapping_dates += 1
    collection_fields = ("collection", "stac_id", "title", "source_url", "publisher", "licence",
                         "retrieved_at", "providers", "product", "resolution_m", "latest_data")
    collections = [{key: entry[key] for key in collection_fields} for entry in (left, right)]
    meta = {**source_metadata(ROOTS["imagery"]), "bbox": bbox, "collections": collections,
            "items_inspected": [left_count, right_count], "candidate_limit_per_survey": PAIR_MAX_CANDIDATES,
            "limit": limit, "matched": len(pairs), "truncated": len(pairs) > limit,
            "common_footprint_pairs": common, "excluded_missing_capture": missing_dates,
            "excluded_overlapping_capture": overlapping_dates}
    return {"meta": meta, "results": pairs[:limit]}


def paired_geojson(result):
    features = [{"type": "Feature", "geometry": pair["geometry"],
                 "properties": {"earlier": pair["earlier"], "later": pair["later"]}}
                for pair in result["results"]]
    return {"type": "FeatureCollection", "features": features, "meta": result["meta"]}


def emit_source_error(args, exc):
    if args.command in ("pairs", "slope"):
        if args.json or getattr(args, "format", "json") == "geojson":
            error = {"code": exc.code, "type": ERROR_TYPES[exc.code - 2], "message": str(exc)}
            if exc.retry_after is not None:
                error["retry_after"] = exc.retry_after
            root = ROOTS["imagery" if args.command == "pairs" else "elevation"]
            print(json.dumps({"meta": {**source_metadata(root), "source_url": exc.url or root}, "results": [], "error": error}))
    elif args.json:
        about = provenance(ROOTS.get(getattr(args, "kind", "elevation"), ROOTS["elevation"]))
        print(json.dumps({"ok": False, "error": str(exc), "exit_code": exc.code,
                          "retry_after": exc.retry_after, **about, **({"source_url": exc.url} if exc.url else {})}))
    print(f"Error: {exc}" + (f" (retry after: {exc.retry_after})" if exc.retry_after else ""), file=sys.stderr)
    return exc.code


def survey_dates(item, bbox):
    """Capture dates of the source survey tiles LINZ lists under one national sheet, near a bbox."""
    base = ROOTS["elevation"].removesuffix("catalog.json")
    urls = set()
    for link in links(item, "derived_from"):
        path = link["href"].removeprefix("s3://nz-elevation/")
        name = path.rsplit("/", 1)[-1].removesuffix(".json")
        if path == link["href"]:
            raise SourceError("Source schema error: unexpected survey link in the national elevation sheet")
        if intersects(grid_bounds(name), bbox):
            urls.add(safe_url(base + path))
    surveys, complete = {}, len(urls) <= MAX_SURVEY_TILES and bool(urls)
    for url in sorted(urls)[:MAX_SURVEY_TILES]:
        try:
            props = fetch_json(url).get("properties", {})
        except SourceError as exc:
            if exc.code != 2:
                raise
            props = {}  # a linked survey tile that has gone leaves its dates unknown
        window = capture_window(props.get("start_datetime"), props.get("end_datetime"))
        if window is None:
            complete = False
        name = url.removeprefix(base).rsplit("/", 1)[0]
        entry = surveys.setdefault(name, {"survey": "elevation:" + name, "capture_start": None, "capture_end": None,
                                          "source_url": url.rsplit("/", 1)[0] + "/collection.json"})
        if window:
            entry["capture_start"] = min(filter(None, (entry["capture_start"], window[1])))
            entry["capture_end"] = max(filter(None, (entry["capture_end"], window[2])))
    return surveys, complete


def merge_surveys(parts):
    merged, complete = {}, bool(parts)
    for surveys, whole in parts:
        complete = complete and whole
        for name, entry in surveys.items():
            kept = merged.setdefault(name, dict(entry))
            for key, pick in (("capture_start", min), ("capture_end", max)):
                values = [v for v in (kept[key], entry[key]) if v]
                kept[key] = pick(values) if values else None
    return [merged[k] for k in sorted(merged)], complete


def tile_surveys(tile, east, north):
    """Surveys that may have supplied the cell at a point. Also stops the tile passing off a wider date as the cell's."""
    records = (tile, *tile["cog_assets"])
    for record in records:
        del record["latest_data"]
        record["sheet_latest_data"] = None
    item = fetch_json(tile["source_url"])
    props = item.get("properties", {})
    window = (capture_window(props.get("start_datetime"), props.get("end_datetime"))
              or capture_window(props.get("datetime"), props.get("datetime")))
    mosaic = tile["collection"] == NATIONAL_DEM or bool(links(item, "derived_from"))
    for record in records:
        del record["sheet_latest_data"]
        record["sheet_latest_data" if mosaic else "latest_data"] = window[2] if window else None
    if mosaic:
        return survey_dates(item, (east, north, east, north))
    entry = {"survey": tile["collection"], "capture_start": window[1] if window else None,
             "capture_end": window[2] if window else None, "source_url": tile["source_url"].rsplit("/", 1)[0] + "/collection.json"}
    return {tile["collection"]: entry}, window is not None


def local_capture(status, surveys, complete):
    """What is known of when the ground at the point was surveyed: (certain, newest date, note)."""
    if status in ("no_tile", "nodata"):
        return False, None, "This collection has no height at this point, so there is no capture date for one."
    newest = max((s["capture_end"] for s in surveys if s["capture_end"]), default=None)
    if status == "sampling_required":
        return False, newest, "The cell still needs sampling before its capture date can be assigned."
    if len(surveys) == 1 and complete:
        return True, newest, f"The one survey here was captured {surveys[0]['capture_start']} to {newest}."
    reasons = []
    if len(surveys) > 1:
        reasons.append(f"{len(surveys)} surveys cover this point and LINZ does not say which one supplied the height")
    if not complete:
        reasons.append("the source survey list or its dates are incomplete")
    return False, newest, (f"Capture date uncertain: {'; '.join(reasons)}. "
                           + (f"The newest known survey here ended {newest}, but the height may be from another." if newest else "No survey date is known here."))


def point_result(value, lon, lat):
    if not math.isfinite(lon) or not math.isfinite(lat):
        raise SourceError("Longitude and latitude must be finite numbers", 2)
    url = collection_url(value)
    summary = collection_summary(fetch_json(url), url)
    if summary["kind"] != "elevation" or summary["product"] not in ("DEM", "DSM"):
        raise SourceError("point requires an elevation DEM or DSM collection", 2)
    result = find_tiles(value, [lon, lat, lon, lat], limit=4)
    national = summary["collection"] == NATIONAL_DEM
    east, north = nztm(lon, lat)
    status, elevation, note, parts = "no_tile", None, "No tile in this collection touches the point.", []
    sampled_part = undated = None
    for tile in result["tiles"]:
        cog = tile["cog_assets"][0]["url"]
        tile["gdal_command"] = f"gdallocationinfo -valonly -wgs84 {shlex.quote('/vsicurl/' + cog)} {lon} {lat}"
        part = failure = None
        try:
            part = tile_surveys(tile, east, north)
            parts.append(part)
        except SourceError as exc:  # matters only if this tile holds the cell, or none does
            failure = exc
            undated = undated or exc
        if elevation is not None:
            continue
        try:
            found = dem.Cog(cog).value(east, north)
        except dem.RasterError as exc:
            if exc.code != 7:
                raise
            status = "sampling_required"
            note = f"{exc}. Run the supplied GDAL command with GDAL installed; check nodata and the vertical datum."
            continue
        if found is not None:
            if failure is not None:
                raise failure
            status, elevation = "sampled", round(found, 3)
            sampled_part = part
            note = "Value of the single source cell that contains the point; no interpolation."
        elif status == "no_tile":
            status = "nodata"
            note = "The tile has no elevation at this point. No coarser map was substituted."
    if sampled_part is None and undated is not None:
        raise undated
    surveys, complete = merge_surveys([sampled_part] if sampled_part is not None else parts)
    certain, newest, capture_note = local_capture(status, surveys, complete)
    # The collection's own date is its newest survey anywhere in the country, so it cannot date this cell.
    return {**result, "latest_data": newest if certain else None, "collection_latest_data": result["latest_data"],
            "local_latest_survey": newest, "local_capture_certain": certain, "local_capture_note": capture_note,
            "surveys": surveys, "survey_dates_complete": complete, "command": "point", "longitude": lon, "latitude": lat,
            "sampling_status": status, "elevation": elevation, "sampling_note": note,
            "value_units": "metres", "vertical_datum": NATIONAL_DATUM if national else None,
            "product": summary["product"], "resolution_m": summary["resolution_m"]}


def cells_covered(label, row):
    return f"{row['cells']} of {row['cells_in_area']} at {label}"


def slope_result(polygons, threshold, described):
    """Slope and aspect from the national 1 m LiDAR DEM only."""
    boundary.check_simple(polygons)
    hectares = boundary.area(polygons) / 10000
    if hectares > SLOPE_MAX_HA:
        raise SourceError(f"Area is {hectares:.1f} ha; slope accepts up to {SLOPE_MAX_HA} ha. Split the block", 7)
    west, south, east, north = boundary.bounds(polygons)
    # Whole 10 m blocks, plus neighbours for the 3x3 slope window.
    window = (math.floor(west / 10) * 10 - dem.MARGIN, math.floor(south / 10) * 10 - dem.MARGIN,
              math.floor(east / 10) * 10 + 10 + dem.MARGIN, math.floor(north / 10) * 10 + 10 + dem.MARGIN)
    if (window[2] - window[0]) * (window[3] - window[1]) > SLOPE_MAX_WINDOW_HA * 10000:
        raise SourceError(f"The box around this boundary exceeds {SLOPE_MAX_WINDOW_HA} ha; split the block", 7)
    url = collection_url(NATIONAL_DEM)
    doc = fetch_json(url)
    summary = collection_summary(doc, url)
    if summary["product"] != "DEM" or summary["resolution_m"] != 1:
        raise SourceError("Source schema error: national elevation collection is no longer a 1 m DEM")
    grid, sheets, parts = dem.empty_grid(window), [], []
    for link in links(doc, "item"):
        item_url = safe_url(urljoin(url, link["href"]))
        area = grid_bounds(urlparse(item_url).path.rsplit("/", 1)[-1].removesuffix(".json"))
        if not (area[0] < window[2] and area[2] > window[0] and area[1] < window[3] and area[3] > window[1]):
            continue
        item = fetch_json(item_url)
        record = tile_record(item, item_url, summary)
        cog_url = record["cog_assets"][0]["url"]
        dem.add_sheet(grid, window, dem.Cog(cog_url))
        # A sheet that only supplies margin cells is read, but does not date the area.
        if area[0] < east and area[2] > west and area[1] < north and area[3] > south:
            parts.append(survey_dates(item, (west, south, east, north)))
        sheets.append({"sheet": record["id"], "url": cog_url})
    found = dem.terrain(grid, window, polygons, threshold)
    valid, expected = found["coverage"]["1m"].values()
    if not expected:
        raise SourceError("Area is too small to contain a 1 m cell", 2)
    # A 5 m or 10 m cell needs neighbours further out, so it can be missing where every 1 m cell is there.
    short = {label: row for label, row in found["coverage"].items() if row["cells"] < row["cells_in_area"]}
    status = "no_data" if not valid else "partial" if short else "complete"
    surveys, dated = merge_surveys(parts)
    ends = [s["capture_end"] for s in surveys if s["capture_end"]]
    record = {"status": status, "area": described, "area_ha": round(hectares, 3),
              "valid_share": math.floor(valid / expected * 10000) / 10000, "cells_1m": expected, "valid_cells_1m": valid,
              "threshold_deg": threshold, **found, "method": dem.METHOD, "vertical_datum": NATIONAL_DATUM,
              "resolution_m": 1, "sheets": sheets, "surveys": surveys, "survey_dates_complete": dated}
    if status != "complete":
        record["warning"] = ("LINZ publishes no 1 m LiDAR elevation for part or all of this area, or for the ground right beside it. "
                             f"Cells with a slope: {', '.join(cells_covered(label, row) for label, row in short.items())}. "
                             "Missing cells are left out and the 8 m contour map was not substituted.")
    meta = {**source_metadata(url), "licence": summary["licence"], "collection": NATIONAL_DEM}
    if ends:
        meta["latest_data"] = max(ends)
    return {"meta": meta, "results": [record]}


def slope_command(args):
    if args.boundary:
        if args.lon is not None or args.lat is not None or args.radius is not None:
            raise SourceError("Use either --boundary, or --lon and --lat with an optional --radius", 2)
        polygons = [[[nztm(*p) for p in ring] for ring in rings] for rings in boundary.load(args.boundary)]
        return slope_result(polygons, args.over, {"type": "boundary"})
    if args.lon is None or args.lat is None:
        raise SourceError("Give --boundary, or both --lon and --lat", 2)
    boundary.check_nz(args.lon, args.lat)
    radius = 50.0 if args.radius is None else args.radius
    if not 10 <= radius <= 560:
        raise SourceError("--radius must be between 10 and 560 metres", 2)
    return slope_result(boundary.circle(*nztm(args.lon, args.lat), radius), args.over,
                        {"type": "circle", "longitude": args.lon, "latitude": args.lat, "radius_m": radius})


def print_surveys(surveys):
    for row in surveys:
        print(f"Survey {row['survey']} | {row['capture_start'] or 'unknown'} to {row['capture_end'] or 'unknown'}")


def print_slope(result):
    record = result["results"][0]
    print(f"{record['status']} | {record['area_ha']} ha | {record['valid_share']:.2%} valid 1 m cells")
    if record.get("warning"):
        print(record["warning"])
    if record["elevation_m"]:
        print("Elevation {min} to {max} m, mean {mean} m (NZVD2016)".format(**record["elevation_m"]))
    for label, row in record["slope_deg"].items():
        if not row:
            print(f"Slope at {label} cells: " + ("not known" if record["coverage"][label]["cells_in_area"] else "no cell of this size is centred in the area"))
        else:
            part = "" if row["cells"] == row["cells_in_area"] else f" (only {row['cells']} of {row['cells_in_area']} cells)"
            print(f"Slope at {label} cells{part}: mean {row['mean']}°, median {row['median']}°, p90 {row['p90']}°, "
                  f"max {row['max']}°, {row['share_over_threshold']:.1%} over {record['threshold_deg']}°")
    aspect = record["downslope_aspect"]
    if aspect:
        part = "" if aspect["cells"] == aspect["cells_in_area"] else f"In the {aspect['cells']} of {aspect['cells_in_area']} 10 m cells with data: "
        print(f"{part}Overall it falls towards {aspect['overall_direction'] or 'no clear direction'}"
              f" ({aspect['overall_bearing_deg']}°); {aspect['share_flat_under_2deg']:.0%} is under 2°")
    print_surveys(record["surveys"])
    print(f"Method: {record['method']}\nSource: {result['meta']['source_url']} | {result['meta']['licence']}")


def geojson(result):
    if result["command"] == "point":
        features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [result["longitude"], result["latitude"]]},
                     "properties": {k: v for k, v in result.items() if k != "bbox"}}]
    else:
        features = [{"type": "Feature", "id": r["id"], "bbox": r["bbox"], "geometry": r["geometry"],
                     "properties": {k: v for k, v in r.items() if k not in ("geometry", "bbox")}} for r in result["tiles"]]
    output = {"type": "FeatureCollection", "features": features,
              **{k: v for k, v in result.items() if k not in ("tiles", "bbox")},
              "query_bbox": result["bbox"]}
    if result["command"] == "point":
        output["bbox"] = result["bbox"]
    elif features:
        # RFC 7946 bbox encloses the returned geometry, not the search window.
        output["bbox"] = [min(f["bbox"][0] for f in features), min(f["bbox"][1] for f in features),
                          max(f["bbox"][2] for f in features), max(f["bbox"][3] for f in features)]
    return output


def bounded_int(low, high):
    def parse(value):
        try:
            number = int(value)
            if low <= number <= high:
                return number
        except ValueError:
            pass
        raise argparse.ArgumentTypeError(f"must be an integer between {low} and {high}")
    return parse


def angle(value):
    try:
        number = float(value)
        if 0 <= number < 90:
            return number
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("must be from 0 to below 90 degrees")


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collections", help="list datasets from a public bucket catalogue")
    c.add_argument("--kind", choices=ROOTS, required=True)
    c.add_argument("--region", help="region path, e.g. auckland")
    c.add_argument("--limit", type=bounded_int(1, 200), default=100)
    c.add_argument("--offset", type=bounded_int(0, 100000), default=0)
    t = sub.add_parser("tiles", help="find COG tile URLs and footprints intersecting a WGS84 bbox")
    t.add_argument("collection", help="selector from collections or collection.json HTTPS URL")
    t.add_argument("--bbox", required=True, type=parse_bbox)
    t.add_argument("--limit", type=bounded_int(1, 50), default=20)
    i = sub.add_parser("info", help="collection capture dates, licence, providers and extent")
    i.add_argument("collection")
    point = sub.add_parser("point", help="read the elevation of the source cell at a point")
    point.add_argument("--lon", required=True, type=float)
    point.add_argument("--lat", required=True, type=float)
    point.add_argument("--collection", default=NATIONAL_DEM, help="elevation DEM or DSM; default is the national LiDAR 1 m DEM")
    slope = sub.add_parser("slope", help="slope and aspect of a circle or drawn boundary from the national LiDAR 1 m DEM")
    slope.add_argument("--lon", type=float)
    slope.add_argument("--lat", type=float)
    slope.add_argument("--radius", type=float, help="circle radius in metres, 10 to 560; default 50")
    slope.add_argument("--boundary", help=f"GeoJSON file with one Polygon or MultiPolygon, up to {SLOPE_MAX_HA} ha")
    slope.add_argument("--over", type=angle, default=10.0, help="report the share of cells steeper than this many degrees; default 10")
    pair = sub.add_parser("pairs", help="find common coverage for two aerial surveys with separate capture windows")
    pair.add_argument("first", help="published imagery collection selector or collection.json HTTPS URL")
    pair.add_argument("second", help="another published imagery collection selector or collection.json HTTPS URL")
    pair.add_argument("--bbox", required=True, help="minLon,minLat,maxLon,maxLat in WGS84")
    pair.add_argument("--limit", type=bounded_int(1, 50), default=20)
    for command in (c, t, i, point, slope, pair):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON with provenance")
    for command in (t, point, pair):
        command.add_argument("--format", choices=("json", "geojson"), default="json")
    return p


def main():
    args = parser().parse_args()
    try:
        if args.command == "collections":
            result = list_collections(args.kind, args.region, args.limit, args.offset)
        elif args.command == "info":
            url = collection_url(args.collection)
            result = {"command": "info", **collection_summary(fetch_json(url), url)}
        elif args.command == "tiles":
            result = find_tiles(args.collection, args.bbox, args.limit)
        elif args.command == "pairs":
            result = paired_coverage(args.first, args.second, args.bbox, args.limit)
        elif args.command == "slope":
            result = slope_command(args)
        else:
            result = point_result(args.collection, args.lon, args.lat)
        if getattr(args, "format", "json") == "geojson":
            result = paired_geojson(result) if args.command == "pairs" else geojson(result)
        if args.json or getattr(args, "format", "json") == "geojson":
            print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        elif args.command == "collections":
            for r in result["collections"]:
                print(f"{r['collection']}\n  {r['title']} | {r['product']} | {r['resolution_m']} m")
            print(f"{result['count']} of {result['matched']} collections; truncated={result['truncated']}")
        elif args.command == "info":
            print(f"{result['title']}\n{result['collection']}\n{result['tile_count']} tiles | {result['licence']} | capture ends {result['latest_data']}\n{result['source_url']}")
        elif args.command == "slope":
            print_slope(result)
        elif args.command == "pairs":
            for pair in result["results"]:
                for tile in (pair["earlier"], pair["later"]):
                    capture = tile["capture"]
                    print(f"{tile['collection']} | {tile['id']} | {capture['basis']} capture "
                          f"{capture['start']} to {capture['end']} | {tile['source_url']}")
            meta = result["meta"]
            print(f"{meta['matched']} pairs; truncated={meta['truncated']}; "
                  f"{meta['excluded_missing_capture']} without capture evidence; "
                  f"{meta['excluded_overlapping_capture']} with overlapping dates")
        else:
            for r in result["tiles"]:
                print(f"{r['id']} | {r['cog_assets'][0]['url']}")
                if r.get("gdal_command"):
                    print(r["gdal_command"])
            if args.command == "point":
                print(f"{result['sampling_status']}: elevation {result['elevation']} {result['value_units']}"
                      f" ({result['vertical_datum'] or 'datum: see the collection documentation'})")
                print(f"{result['sampling_note']}\n{result['local_capture_note']}")
                print_surveys(result["surveys"])
                print(f"Newest survey anywhere in this collection, not a date for this point: {result['collection_latest_data']}")
            print(f"{result['count']} tiles; truncated={result['truncated']}")
        return 0
    except SourceError as exc:
        return emit_source_error(args, exc)
    except dem.RasterError as exc:
        return emit_source_error(args, SourceError(str(exc), exc.code, exc.retry_after, exc.url))
    except boundary.BoundaryError as exc:
        return emit_source_error(args, SourceError(str(exc), 2))
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
        message = f"Source schema error: invalid STAC fields ({type(exc).__name__})"
        if args.command in ("pairs", "slope"):
            return emit_source_error(args, SourceError(message))
        if args.json:
            print(json.dumps({"ok": False, "error": message, **provenance(ROOTS["elevation"])}))
        print(f"Error: {message}", file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
