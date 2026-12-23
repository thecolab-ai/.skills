"""Read Sentinel-2 surface reflectance for one paddock straight from the open image files. Stdlib only."""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys
import zlib
from collections import Counter
from datetime import datetime
from itertools import accumulate

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from source_failures import combine, ranked  # noqa: E402
from source_failures import describe as why  # noqa: E402

import boundary  # noqa: E402

SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"
ITEM_URL = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/"
SEARCH_HOST = "earth-search.aws.element84.com"
IMAGE_HOST = "sentinel-cogs.s3.us-west-2.amazonaws.com"
HEADER_BYTES = 65536
# The source's 10 m bands use 1024-pixel tiles and its 20 m classes 512, so no tile
# decodes to more than 2 MiB.
MAX_TILE_SIDE = 1024
PAGE = 100
MAX_PAGES = 5
MIN_PIXELS = 10
CLEAR = (4, 5)  # scene classes: vegetation, bare ground
GROUPS = {0: "outside_image", 3: "cloud_or_shadow", 8: "cloud_or_shadow", 9: "cloud_or_shadow",
          10: "cloud_or_shadow", 6: "water", 11: "snow_or_ice"}  # 1, 2 and 7 are "unclassified"
NEAR_ZERO = 10  # digital number, i.e. reflectance 0.001; real ground is well above this
MAX_NEAR_ZERO_SHARE = .05
MAX_PLAUSIBLE = .95
UNREADABLE = "image_file_unreadable"
NOT_A_VIEW_PROBLEM = ("clamped_to_zero", "implausibly_high", "missing_pixels", "offset_unknown")


class SourceError(Exception):
    def __init__(self, message, code=6, retry_after=None, *, url=None, limited=False, meta=None):
        super().__init__(message)
        self.code, self.retry_after = code, nzfetch.wait_with(code, retry_after)
        self.limited = limited  # the source asked us to slow down or wait, so stop asking
        self.meta = {**({"source_url": url} if url else {}), **(meta or {})}


def _fetch(call, url, **options):
    try:
        return call(url, timeout=20, browser_headers=False, **options)
    except nzfetch.RateLimited as exc:
        raise SourceError(f"network error: rate limited by {url}", 4, exc.retry_after, url=url, limited=True) from exc
    except nzfetch.Blocked as exc:
        raise SourceError(f"network error: blocked by {url}", 4, exc.retry_after, url=url, limited=exc.limited) from exc
    except nzfetch.ResponseTooLarge as exc:
        raise SourceError(f"Source returned more data than asked for: {url}", 6, exc.retry_after, url=url, limited=exc.limited) from exc
    except nzfetch.FetchError as exc:
        code = 6 if "invalid JSON" in str(exc) else 5
        slow = " (the source had asked for fewer requests)" if exc.limited and exc.retry_after is None else ""
        raise SourceError(f"{'network error: ' if code == 5 else ''}{exc}{slow}", code, exc.retry_after, url=url, limited=exc.limited) from exc


def fetch_range(url, start, length):
    return _fetch(nzfetch.fetch_bytes, url, headers={"Range": f"bytes={start}-{start + length - 1}"},
                  expect_json=False, allowed_hosts={IMAGE_HOST}, max_bytes=length)[0]


def search(lon, lat, start, end):
    """Every catalogue image touching a point between two UTC times, newest first."""
    body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{start}/{end}", "limit": PAGE,
            "sortby": [{"field": "properties.datetime", "direction": "desc"}]}
    items, matched = [], None
    for _ in range(MAX_PAGES):
        page = _fetch(nzfetch.fetch_json, SEARCH_URL, data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"}, allowed_hosts={SEARCH_HOST})
        try:
            features = page["features"]
            matched = page["numberMatched"] if matched is None else matched
            items += features
            step = next((link["body"] for link in page["links"] if link["rel"] == "next"), None)
        except (KeyError, TypeError) as exc:
            raise SourceError("Source schema error: unexpected image search response") from exc
        if not step or not features or len(items) >= matched:
            break
        body = step
    if len(items) != matched:
        raise SourceError(f"Image search returned {len(items)} of {matched} images; use a shorter period", 6)
    return items


def describe(item):
    """The catalogue facts this skill relies on, checked."""
    try:
        props = item["properties"]
        code = str(props.get("proj:epsg") or props.get("proj:code")).removeprefix("EPSG:")
        zone = int(code[3:]) if code[:3] in ("326", "327") and len(code) == 5 else 0
        if not 1 <= zone <= 60:
            raise ValueError("projection")
        taken = datetime.fromisoformat(props["datetime"].replace("Z", "+00:00"))
        if taken.tzinfo is None:
            raise ValueError("time zone")
        links = {}
        for key in ("scl", "red", "nir"):
            links[key] = item["assets"][key]["href"]
            if not links[key].startswith(f"https://{IMAGE_HOST}/"):
                raise ValueError("image address")
        return {"id": item["id"], "taken": taken, "acquired_at": props["datetime"],
                "nz_date": taken.astimezone(NZ).date(), "zone": zone, "south": code[:3] == "327",
                "links": links, "tile": props.get("grid:code") or item["id"].split("_")[1],
                "platform": props.get("platform"), "baseline": props.get("s2:processing_baseline"),
                "flag": props.get("earthsearch:boa_offset_applied"), "cloud": props.get("eo:cloud_cover"), "source": "sentinel-2"}
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        raise SourceError(f"Source schema error: unexpected image record ({exc})") from exc


def passes(items, describe=describe):
    """Group images into satellite passes, newest first. Within a pass each map tile appears once,
    in its newest processing version, so an old version cannot overrule a newer cloud mask."""
    groups = {}
    for scene in map(describe, items):
        tiles = groups.setdefault((scene["nz_date"], scene["platform"]), {})
        kept = tiles.get(scene["tile"])
        if kept is None or (_baseline(scene) or 0, scene["id"]) > (_baseline(kept) or 0, kept["id"]):
            tiles[scene["tile"]] = scene
    return [sorted(tiles.values(), key=lambda s: s["id"]) for _, tiles in
            sorted(groups.items(), key=lambda g: (g[0][0], str(g[0][1])), reverse=True)]


def _baseline(scene):
    try:
        return float(scene["baseline"])
    except (TypeError, ValueError):
        return None


def offset(scene):
    """Digital-number correction still to add, or None when the record does not settle it.

    From processing version 04.00 raw values carry +1000. The per-image flag says whether the
    host already removed it; the file metadata advertises -0.1 either way and is not used.
    "Not removed" held up in pixel checks for version 04.00 (early 2022). It was wrong for
    05.x images from January to March 2025, where subtracting again drives red to zero or, on dry
    ground, gives a believable but false high reading. Those images are refused."""
    baseline = _baseline(scene)
    if scene["flag"] is True:
        return 0
    if baseline is None:
        return None
    if baseline < 4:
        return 0
    return -1000 if scene["flag"] is False and baseline < 5 else None


def utm(lon, lat, zone, south=True):
    a, f, k = 6378137.0, 1 / 298.257223563, .9996
    e2 = f * (2 - f)
    ep = e2 / (1 - e2)
    phi, delta = math.radians(lat), math.radians((lon - (zone * 6 - 183) + 180) % 360 - 180)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c, aa = math.tan(phi) ** 2, ep * math.cos(phi) ** 2, delta * math.cos(phi)
    m = a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
             + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi) - 35 * e2**3 / 3072 * math.sin(6 * phi))
    x = k * n * (aa + (1 - t + c) * aa**3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep) * aa**5 / 120) + 500000
    y = k * (m + n * math.tan(phi) * (aa * aa / 2 + (5 - t + 9 * c + 4 * c * c) * aa**4 / 24
                                      + (61 - 58 * t + t * t + 600 * c - 330 * ep) * aa**6 / 720))
    return x, y + (1e7 if south else 0)


def inflate(data, size):
    """Decompress a zlib tile meant to hold size bytes, producing at most one byte more."""
    inflater = zlib.decompressobj()
    out = inflater.decompress(data, size + 1)
    if len(out) <= size and not inflater.eof:
        raise zlib.error("incomplete compressed tile")
    return out


class Cog:
    """Full-resolution band of a deflate-compressed Sentinel-2 COG."""

    PIXELS = (10, 20)  # pixel sizes this source uses, in metres
    CELL = 10  # size of the grid cells asked for
    empty = 0  # value of a pixel that holds no data
    signed = False

    def __init__(self, url):
        self.url = url
        head = self.head = self._fetch(0, HEADER_BYTES)
        if head[:4] != b"II*\0":
            raise SourceError("Source schema error: image is not a little-endian TIFF")
        try:
            at = struct.unpack_from("<I", head, 4)[0]
            self.tags = {}
            for i in range(struct.unpack_from("<H", head, at)[0]):
                tag, kind, count = struct.unpack_from("<HHI", head, at + 2 + 12 * i)
                self.tags[tag] = (kind, count, at + 10 + 12 * i)
            self.width, self.height, self.across, self.down = (self._tag(t)[0] for t in (256, 257, 322, 323))
            self.bits, compression = self._tag(258)[0], self._tag(259)[0]
            self.predictor = self._tag(317)[0] if 317 in self.tags else 1
            if self.bits not in (8, 16) or compression != 8 or self.predictor not in (1, 2):
                raise SourceError("Source schema error: image uses an unsupported layout")
            if not all(16 <= side <= MAX_TILE_SIDE and side % 16 == 0 for side in (self.across, self.down)):
                raise SourceError("Source schema error: image tiles are not the expected size")
            scale, tie = self._tag(33550), self._tag(33922)
            self.pixel, self.west, self.north = scale[0], tie[3], tie[4]
            if scale[0] != scale[1] or self.pixel not in self.PIXELS or tie[:2] != (0, 0) or self.west % self.CELL or self.north % self.CELL:
                raise SourceError(f"Source schema error: image is not on the expected {' m or '.join(map(str, self.PIXELS))} m grid")
            self.offsets, self.lengths = self._tag(324), self._tag(325)
        except (struct.error, KeyError, IndexError) as exc:
            raise SourceError("Source schema error: unreadable image header") from exc
        self.cache = {}

    def _fetch(self, start, length):
        return fetch_range(self.url, start, length)

    def _exact(self, start, length):
        body = self._fetch(start, length)
        if len(body) != length:
            raise SourceError(f"network error: truncated range from {self.url}", 5, url=self.url)
        return body

    def _tag(self, tag):
        kind, count, slot = self.tags[tag]
        code = {1: "B", 2: "s", 3: "H", 4: "I", 12: "d"}[kind]
        size = struct.calcsize(code) * count
        at = slot if size <= 4 else struct.unpack_from("<I", self.head, slot)[0]
        data = self.head[at:at + size] if at + size <= len(self.head) else self._exact(at, size)
        return struct.unpack(f"<{count}{code}", data)

    def _row(self, tile, row):
        if (tile, row) in self.cache:
            return self.cache[tile, row]
        if tile not in self.cache:
            length, size = self.lengths[tile], self.across * self.down * self.bits // 8
            try:
                raw = inflate(self._exact(self.offsets[tile], length), size) if length else None
            except zlib.error as exc:
                raise SourceError("Source schema error: corrupt image tile") from exc
            if raw is not None and len(raw) != size:
                raise SourceError("Source schema error: image tile has the wrong size")
            self.cache[tile] = raw
        raw = self.cache[tile]
        if raw is None:
            return None
        code, width = ("B", 1) if self.bits == 8 else ("H", 2)
        values = struct.unpack_from(f"<{self.across}{code}", raw, row * self.across * width)
        if self.predictor == 2:
            mask = (1 << self.bits) - 1
            values = tuple(accumulate(values, lambda a, b: a + b & mask))
        if self.signed:
            half = 1 << self.bits - 1
            values = tuple(v - 2 * half if v >= half else v for v in values)
        self.cache[tile, row] = values
        return values

    def values(self, cells):
        """Value at each grid cell (column, row counted from the grid origin); `empty` where there is no image."""
        out = []
        factor = int(self.pixel // self.CELL)
        west, north = int(self.west // self.CELL), int(self.north // self.CELL)
        tiles = math.ceil(self.width / self.across)
        for col, row in cells:
            c, r = (col - west) // factor, (north - 1 - row) // factor
            if not (0 <= c < self.width and 0 <= r < self.height):
                out.append(self.empty)
                continue
            line = self._row(r // self.down * tiles + c // self.across, r % self.down)
            out.append(line[c % self.across] if line else self.empty)
        return out


def median(ordered):
    n = len(ordered)
    return (ordered[n // 2] + ordered[(n - 1) // 2]) / 2


def greenness(red, nir, correction, empty=0):
    """NDVI figures for clear pixels, or the reason the image is refused."""
    pairs = [(r + correction, n + correction) for r, n in zip(red, nir) if r != empty and n != empty]
    if len(pairs) < .95 * len(red):
        return "missing_pixels", {}
    share = sum(r <= NEAR_ZERO or n <= NEAR_ZERO for r, n in pairs) / len(pairs)
    detail = {"near_zero_share": round(share, 4)}
    if share > MAX_NEAR_ZERO_SHARE:
        return "clamped_to_zero", detail
    index = sorted((n - r) / (n + r) for r, n in pairs if r > 0 and n > 0)
    middle = median(index)
    if middle > MAX_PLAUSIBLE:
        return "implausibly_high", detail
    at = lambda share: round(index[min(len(index) - 1, int(share * len(index)))], 3)
    return None, {"ndvi_median": round(middle, 3), "ndvi_p10": at(.1), "ndvi_p90": at(.9), "pixels_used": len(index), **detail}


class Unreadable(Exception):
    """One image file could not be read. Others may still be."""

    def __init__(self, record, cause):
        super().__init__(str(cause))
        self.record, self.cause = record, cause


def none_readable(lost):
    """One error for images that all failed, whatever order they were tried in."""
    failures = ranked([(u.record["image"], u.cause) for u in lost])
    code, _, retry_after = combine(failures)
    said = "; ".join(dict.fromkeys(str(exc).removeprefix("network error: ") for _, exc in failures[:3]))
    more = f"; and {len(failures) - 3} more" if len(failures) > 3 else ""
    return SourceError(f"{'network error: ' if code in (4, 5) else ''}none of the image files could be read: {said}{more}", code, retry_after, meta={
        **failures[0][1].meta, "could_not_read": [{"image": image, **exc.meta, **why(exc)} for image, exc in failures]})


def weigh(record, kinds, min_clear):
    """Add what each pixel shows to the record. Returns why too little is clear, or None."""
    shares = Counter(kinds)
    if shares["outside_image"]:
        record["pixels_outside_image"] = shares["outside_image"]
    record["ground_shares"] = {k: round(v / len(kinds), 4) for k, v in sorted(shares.items())}
    clear = shares["clear"] / len(kinds)
    record.update(clear_share=round(clear, 4), pixels_masked=len(kinds) - shares["clear"])
    if shares["clear"] < MIN_PIXELS or clear < min_clear:
        others = {k: v for k, v in shares.items() if k != "clear"}
        return max(others, key=others.get) if others else "unclassified"
    return None


def cloud_figure(scene):
    return round(scene["cloud"], 1) if isinstance(scene["cloud"], (int, float)) else None


def assess(scene, project_area, min_clear):
    """Judge one image over the paddock. Returns (reason or None, record), or raises Unreadable."""
    polygons = project_area(scene["zone"], scene["south"])
    cells = [(col, row) for row, first, end in boundary.cells(polygons, 10) for col in range(first, end)]
    if len(cells) < MIN_PIXELS:
        raise SourceError(f"Area holds {len(cells)} image pixels of 10 m; at least {MIN_PIXELS} are needed", 2)
    record = {"nz_date": scene["nz_date"].isoformat(), "acquired_at": scene["acquired_at"], "image": scene["id"],
              "satellite": scene["platform"], "product": "Sentinel-2 L2A", "pixel_size_m": 10, "source_url": ITEM_URL + scene["id"], "pixels": len(cells)}
    try:
        classes = Cog(scene["links"]["scl"]).values(cells)
        reason = weigh(record, ["clear" if c in CLEAR else GROUPS.get(c, "unclassified") for c in classes], min_clear)
        if reason:
            return reason, record
        correction = offset(scene)
        record.update(processing_baseline=scene["baseline"], offset_applied_by_host=scene["flag"],
                      offset_added_here=correction)
        if correction is None:
            return "offset_unknown", record
        cells = [cell for cell, c in zip(cells, classes) if c in CLEAR]
        reason, found = greenness(Cog(scene["links"]["red"]).values(cells),
                                  Cog(scene["links"]["nir"]).values(cells), correction)
    except SourceError as exc:
        if exc.code == 2 or exc.limited:
            raise
        raise Unreadable(record, exc) from exc
    return reason, {**record, "clear_pixels": len(cells), **found, "whole_image_cloud_percent": cloud_figure(scene)}


def off_image(verdict):
    """How much of the paddock this tile does not show, from 0 to 1. Counted, because one pixel can round to a share of 0."""
    return verdict[1].get("pixels_outside_image", 0) / verdict[1].get("pixels", 1)


def scan(groups, project_area, min_clear, readings, max_images):
    """Check passes in order until enough clear readings are found or the image cap is reached.

    If the source asks us to slow down part-way, the readings already checked are kept.
    With groups from two sources, one that asks us to stop does not end the other.
    """
    found, refused, lost, checked, left, stops = [], [], [], 0, len(groups), {}
    sources = {group[0]["source"] for group in groups}
    for group in groups:
        if len(found) >= readings or checked >= max_images or len(stops) == len(sources):
            break
        source, stopped = group[0]["source"], False
        if source in stops:
            continue
        left -= 1
        verdicts, unread = [], []
        for scene in group:
            if checked >= max_images:
                left += 1  # this pass still has a tile that could have shown the paddock
                break
            checked += 1
            try:
                verdicts.append((scene.get("assess") or assess)(scene, project_area, min_clear))
            except Unreadable as exc:
                unread.append(exc)
                continue
            except SourceError as exc:
                if not (exc.limited and (found or sources - stops.keys() - {source})):
                    raise
                stops[source], stopped = exc, True
                left += 1  # this pass was not judged
                break
            if verdicts[-1][0] is None or not off_image(verdicts[-1]):
                break  # a neighbouring tile is only worth trying when this one could not show the whole paddock
        if stopped:
            continue
        if verdicts and verdicts[-1][0] is None:
            found.append(verdicts[-1][1])
        elif unread and all(map(off_image, verdicts)):
            # A neighbour that misses any of the paddock excuses nothing: this pass could not be read.
            unread.sort(key=lambda u: u.record["image"])  # the same answer whichever tile was asked first
            lost += unread
            refused.append({"reason": UNREADABLE, **unread[0].record, "failures": [
                {"image": u.record["image"], **u.cause.meta, **why(u.cause)} for u in unread]})
        else:
            fullest = min(verdicts, key=off_image)
            refused.append({"reason": fullest[0], **fullest[1]})
    unreadable = sum(r["reason"] == UNREADABLE for r in refused)
    if refused and not found and unreadable == len(refused):
        raise none_readable(lost)
    stopped_by = [{"source": name, **exc.meta, **why(exc)} for name, exc in stops.items()]
    return {"readings": found, "refused": refused, "images_checked": checked, "passes_unchecked": left,
            "passes_unreadable": unreadable, "passes_unusable": sum(r["reason"] in NOT_A_VIEW_PROBLEM for r in refused),
            "stopped_early": bool(left) and len(found) < readings,
            **({"stopped_by": stopped_by[0]} if stops else {}), **({"also_stopped_by": stopped_by[1]} if len(stops) > 1 else {}), "status": "clear" if found else "no_images" if not groups
            else "partial" if left or unreadable
            else "no_usable_image" if any(r["reason"] in NOT_A_VIEW_PROBLEM for r in refused) else "no_clear_image"}
