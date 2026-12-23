"""Read Sentinel-1 terrain-corrected radar backscatter for one paddock from the open image files. Stdlib only."""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys
import urllib.parse
import zlib
from datetime import datetime, timedelta, timezone
from itertools import accumulate

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from source_failures import combine, ranked  # noqa: E402
from source_failures import describe as why  # noqa: E402

import boundary  # noqa: E402

COLLECTION = "sentinel-1-rtc"
SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
ITEM_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc/items/"
SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
API_HOST = "planetarycomputer.microsoft.com"
IMAGE_HOST = "sentinel1euwestrtc.blob.core.windows.net"
# Microsoft's copy has holes. The Alaska Satellite Facility (ASF), NASA's archive of Sentinel-1, lists what was recorded.
INDEX_URL = "https://api.daac.asf.alaska.edu/services/search/param"
INDEX_HOST = "api.daac.asf.alaska.edu"
INDEX = {"publisher": "Alaska Satellite Facility (ASF), NASA's Sentinel-1 archive", "source_url": INDEX_URL}
INDEX_LIMIT = 2000  # 400 days over one place is under 400 images
INDEX_LEVELS = "GRD_HD,GRD_HS,GRD_MD,GRD_MS,GRD_FD"  # the ground-range images that the corrected ones are made from
MODE = "IW"  # the only recording mode in Microsoft's collection
DELIVERY = timedelta(days=14)  # files normally arrive within a day, and stragglers within 12
NOT_HELD, NOT_YET, SLICE_NOT_HELD, OTHER_MODE = "not_in_microsoft_copy", "not_available_yet", "image_over_area_not_in_microsoft_copy", "other_radar_mode"
HEADER_BYTES = 65536
PIXEL = 10
TILE_SIDE = 512
PAGE = 250
MAX_PAGES = 4
MAX_PASSES = 80  # most passes looked at for one question
MIN_PIXELS = 10
FILLER = 1e-4  # -40 dB, far below any real VV return over land or water
MAX_FILLER_SHARE = .01
BRIGHT_GAP = 3  # dB between mean and median; speckle alone gives about 0.4


class SourceError(Exception):
    def __init__(self, message, code=6, retry_after=None, *, url=None, limited=False, meta=None):
        super().__init__(message)
        self.code, self.retry_after = code, nzfetch.wait_with(code, retry_after)
        self.limited = limited  # the source asked us to slow down or wait, so stop asking
        self.meta = {**({"source_url": url} if url else {}), **(meta or {})}


def _fetch(call, url, pass_=None, **options):
    """Fetch url, with the read pass added to the request but kept out of every message."""
    try:
        return call(f"{url}?{pass_}" if pass_ else url, timeout=30, browser_headers=False, **options)
    except nzfetch.RateLimited as exc:
        raise SourceError(f"network error: rate limited by {url}", 4, exc.retry_after, url=url, limited=True) from None
    except nzfetch.Blocked as exc:
        raise SourceError(f"network error: blocked by {url}", 4, exc.retry_after, url=url, limited=exc.limited) from None
    except nzfetch.ResponseTooLarge as exc:
        raise SourceError(f"Source returned more data than asked for: {url}", 6, exc.retry_after, url=url, limited=exc.limited) from None
    except nzfetch.FetchError as exc:
        text = str(exc).replace(f"?{pass_}", "").replace(pass_, "") if pass_ else str(exc)
        code = 6 if "invalid JSON" in text else 5
        slow = " (the source had asked for fewer requests)" if exc.limited and exc.retry_after is None else ""
        raise SourceError(f"{'network error: ' if code == 5 else ''}{text}{slow}", code, exc.retry_after, url=url, limited=exc.limited) from None


_held = {}


def read_pass(renew=False):
    """The short-lived anonymous read pass the host hands to anyone, renewed before it runs out."""
    if renew or not _held or datetime.now(timezone.utc) > _held["until"] - timedelta(minutes=2):
        _held.clear()
        reply = _fetch(nzfetch.fetch_json, SIGN_URL, allowed_hosts={API_HOST})
        try:
            until = datetime.fromisoformat(reply["msft:expiry"].replace("Z", "+00:00"))
            if until.tzinfo is None or not isinstance(reply["token"], str) or not reply["token"]:
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            raise SourceError("Source schema error: unexpected reply when asking for read access", url=SIGN_URL) from None
        _held.update(text=reply["token"], until=until)
    return _held["text"]


def fetch_range(url, start, length):
    for renew in (False, True):
        held = read_pass(renew)
        try:
            return _fetch(nzfetch.fetch_bytes, url, held, headers={"Range": f"bytes={start}-{start + length - 1}"},
                          expect_json=False, allowed_hosts={IMAGE_HOST}, max_bytes=length)[0]
        except SourceError as exc:
            if renew or exc.code != 4 or exc.limited:  # a refusal can mean the pass has run out: try one new one
                raise


def exact_range(url, start, length):
    body = fetch_range(url, start, length)
    if len(body) != length:
        raise SourceError(f"network error: truncated range from {url}", 5, url=url)
    return body


def search(box, start, end):
    """Every catalogue image touching a west, south, east, north box between two UTC times."""
    body, items = {"collections": [COLLECTION], "bbox": box, "datetime": f"{start}/{end}", "limit": PAGE}, []
    for _ in range(MAX_PAGES):
        page = _fetch(nzfetch.fetch_json, SEARCH_URL, data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"}, allowed_hosts={API_HOST})
        try:
            features = page["features"]
            if len(features) != page["numberReturned"]:
                raise ValueError
            items += features
            step = next((link["body"] for link in page["links"] if link["rel"] == "next"), None)
            if not step and len({item["id"] for item in items}) != len(items):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise SourceError("Source schema error: unexpected image search response", url=SEARCH_URL) from None
        if not step:
            return items
        body = step
    raise SourceError(f"Image search found more than {PAGE * MAX_PAGES} images; use a shorter period", 6, url=SEARCH_URL)


def listed(box, corners, start, end):
    """Every radar image ASF lists between two UTC times whose footprint reaches one of the area's corners.
    Only the wider, rounded box is sent; the area itself is compared here."""
    west, south, east, north = box
    query = {"platform": "SENTINEL-1", "processingLevel": INDEX_LEVELS, "start": start, "end": end, "output": "geojson", "maxResults": INDEX_LIMIT,
             "intersectsWith": f"POLYGON(({west} {south},{east} {south},{east} {north},{west} {north},{west} {south}))"}
    page = _fetch(nzfetch.fetch_json, INDEX_URL, data=urllib.parse.urlencode(query).encode(), allowed_hosts={INDEX_HOST})
    # Footprints may cross 180 degrees, so longitudes are taken relative to the area.
    beside = lambda lon: corners[0][0] + (lon - corners[0][0] + 180) % 360 - 180
    try:
        images = []
        for feature in page["features"]:
            props, shape = feature["properties"], feature["geometry"]["coordinates"]
            polygons = [[[(beside(p[0]), p[1]) for p in ring] for ring in rings]
                        for rings in ([shape] if feature["geometry"]["type"] == "Polygon" else shape)]
            letter, orbit, absolute = props["platform"].removeprefix("Sentinel-1"), props["pathNumber"], props["orbit"]
            first, last = (datetime.fromisoformat(props[key].replace("Z", "+00:00")) for key in ("startTime", "stopTime"))
            direction = props["flightDirection"].lower()
            if len(letter) != 1 or type(orbit) is not int or type(absolute) is not int or direction not in ("ascending", "descending") \
                    or first.tzinfo is None or last.tzinfo is None:
                raise ValueError
            if any(a <= lon <= b for lon, lat in corners for a, b in boundary.spans(polygons, lat)):
                images.append({"satellite": f"Sentinel-1{letter}", "pass": absolute, "orbit": (orbit, direction), "mode": props["beamModeType"],
                               "id": props["sceneName"], "acquired_at": props["startTime"], "taken": first, "ended": last})
        if len(page["features"]) >= INDEX_LIMIT:
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise SourceError("Source schema error: unexpected reply from ASF's image index", url=INDEX_URL) from None
    return images


def not_held(images, groups, refused=()):
    """The listed passes that Microsoft's copy lacks, newest first.

    A pass is one satellite on one numbered orbit. When the copy holds a pass but its image showed too little of
    the area, the pass is also named if ASF lists another image of it, over the area, that the copy lacks."""
    held = {(group[0]["satellite"], group[0]["pass"]): group for group in groups}
    short = {name for r in refused if r["reason"] in ("outside_image", "no_data_pixels") for name in r["images"]}
    recent, out = datetime.now(timezone.utc) - DELIVERY, {}
    for image in sorted(images, key=lambda i: (i["taken"], i["id"]), reverse=True):
        key = image["satellite"], image["pass"]
        group = held.get(key)
        if key in out or group and (not short & {s["id"] for s in group} or any(image["taken"] <= s["taken"] <= image["ended"] for s in group)):
            continue
        nz = image["taken"].astimezone(NZ)
        out[key] = {"nz_date": nz.date().isoformat(), "nz_time": nz.strftime("%H:%M"), "acquired_at": image["acquired_at"],
                    "satellite": image["satellite"], "relative_orbit": image["orbit"][0], "orbit_direction": image["orbit"][1],
                    "mode": image["mode"], "image": image["id"],
                    "reason": OTHER_MODE if image["mode"] != MODE else NOT_YET if image["taken"] > recent else SLICE_NOT_HELD if group else NOT_HELD}
    return list(out.values())


def describe(item, centre):
    """The catalogue facts this skill relies on, checked. The catalogue's own grid fields are wrong
    for many images from late September to December 2024, so position is read from each image file instead.
    Its footprints are up to 1.4 km out, so they only decide which image to open first."""
    try:
        props = item["properties"]
        taken = datetime.fromisoformat(props["datetime"].replace("Z", "+00:00"))
        if taken.tzinfo is None:
            raise ValueError("time zone")
        letter = props["platform"].lower().removeprefix("sentinel-1")
        if len(letter) != 1:
            raise ValueError("satellite")
        orbit, direction = props["sat:relative_orbit"], props["sat:orbit_state"]
        if type(orbit) is not int or direction not in ("ascending", "descending"):
            raise ValueError("orbit")
        links = {band: item["assets"][band]["href"] for band in ("vv", "vh") if band in item["assets"]}
        if not all(link.startswith(f"https://{IMAGE_HOST}/") and "?" not in link for link in links.values()):
            raise ValueError("image address")
        shape = item["geometry"]["coordinates"]
        polygons = [shape] if item["geometry"]["type"] == "Polygon" else shape
        covers = any(a <= centre[0] <= b for a, b in boundary.spans(polygons, centre[1]))
        return {"id": item["id"], "covers": covers, "taken": taken, "acquired_at": props["datetime"], "nz": taken.astimezone(NZ),
                "satellite": f"Sentinel-1{letter.upper()}", "pass": props["sat:absolute_orbit"],
                "orbit": (orbit, direction), "links": links}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SourceError(f"Source schema error: unexpected image record ({exc})") from None


def passes(items, centre):
    """Group images into satellite passes, newest first. A pass is delivered in slices that meet end
    to end, so a paddock on a join is in two images but was seen once."""
    groups = {}
    for scene in (describe(item, centre) for item in items):
        groups.setdefault((scene["satellite"], scene["pass"], scene["orbit"]), []).append(scene)
    return sorted((sorted(g, key=lambda s: (not s["covers"], s["id"])) for g in groups.values()), key=lambda g: g[0]["taken"], reverse=True)


def by_orbit(groups):
    """Passes by (relative orbit, direction), in orbit order."""
    out = {}
    for group in groups:
        out.setdefault(group[0]["orbit"], []).append(group)
    return dict(sorted(out.items()))


def utm(lon, lat, zone):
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
    return x, y + 1e7


def lonlat(x, y, zone):
    """The inverse of utm, by repeated correction."""
    lon, lat = zone * 6 - 183, (y - 1e7) / 110900
    for _ in range(12):
        px, py = utm(lon, lat, zone)
        lon, lat = lon + (x - px) / (111320 * math.cos(math.radians(lat))), lat + (y - py) / 110900
    return lon, lat


def move(cell, zone, other):
    """The 10 m cell of another map zone that holds this cell's centre."""
    if zone == other:
        return cell
    x, y = utm(*lonlat((cell[0] + .5) * PIXEL, (cell[1] + .5) * PIXEL, zone), other)
    return math.floor(x / PIXEL), math.floor(y / PIXEL)


def inflate(data, size):
    """Decompress a zlib tile meant to hold size bytes, producing at most one byte more."""
    inflater = zlib.decompressobj()
    out = inflater.decompress(data, size + 1)
    if len(out) <= size and not inflater.eof:
        raise zlib.error("incomplete compressed tile")
    return out


class Cog:
    """Full-resolution band of a deflate-compressed float32 COG with floating-point differencing."""

    def __init__(self, url):
        self.url = url
        head = self.head = fetch_range(url, 0, HEADER_BYTES)
        if head[:4] != b"II*\0":
            raise SourceError("Source schema error: image is not a little-endian TIFF", url=url)
        try:
            at = struct.unpack_from("<I", head, 4)[0]
            self.tags = {}
            for i in range(struct.unpack_from("<H", head, at)[0]):
                tag, kind, count = struct.unpack_from("<HHI", head, at + 2 + 12 * i)
                self.tags[tag] = (kind, count, at + 10 + 12 * i)
            self.width, self.height = self._tag(256)[0], self._tag(257)[0]
            # bits, compression, samples, predictor, tile width and height, sample format
            layout = [self._tag(t) for t in (258, 259, 277, 317, 322, 323, 339)]
            if layout != [(32,), (8,), (1,), (3,), (TILE_SIDE,), (TILE_SIDE,), (3,)]:
                raise SourceError("Source schema error: image uses an unsupported layout", url=url)
            scale, tie, keys = self._tag(33550), self._tag(33922), self._tag(34735)
            self.west, self.north = tie[3], tie[4]
            if scale[:2] != (PIXEL, PIXEL) or tie[:2] != (0, 0) or self.west % PIXEL or self.north % PIXEL:
                raise SourceError("Source schema error: image is not on the expected 10 m grid", url=url)
            system = next(keys[i + 3] for i in range(4, len(keys), 4) if keys[i] == 3072 and not keys[i + 1])
            self.zone = system - 32700
            if not 1 <= self.zone <= 60:
                raise SourceError("Source schema error: image is not in a southern UTM zone", url=url)
            self.empty = float(self._tag(42113)[0].strip(b"\0 "))
            self.offsets, self.lengths = self._tag(324), self._tag(325)
            if len(self.offsets) != math.ceil(self.width / TILE_SIDE) * math.ceil(self.height / TILE_SIDE) or len(self.lengths) != len(self.offsets):
                raise SourceError("Source schema error: image has the wrong number of tiles", url=url)
        except (struct.error, KeyError, IndexError, ValueError, StopIteration):
            raise SourceError("Source schema error: unreadable image header", url=url) from None
        self.cache = {}

    def _tag(self, tag):
        kind, count, slot = self.tags[tag]
        code = {2: "s", 3: "H", 4: "I", 12: "d"}[kind]
        size = struct.calcsize(code) * count
        at = slot if size <= 4 else struct.unpack_from("<I", self.head, slot)[0]
        data = self.head[at:at + size] if at + size <= len(self.head) else exact_range(self.url, at, size)
        return struct.unpack(f"<{count}{code}", data)

    def _row(self, tile, row):
        if (tile, row) in self.cache:
            return self.cache[tile, row]
        stride = TILE_SIDE * 4
        if tile not in self.cache:
            length, size = self.lengths[tile], stride * TILE_SIDE
            try:
                raw = inflate(exact_range(self.url, self.offsets[tile], length), size) if length else None
            except zlib.error:
                raise SourceError("Source schema error: corrupt image tile", url=self.url) from None
            if raw is not None and len(raw) != size:
                raise SourceError("Source schema error: image tile has the wrong size", url=self.url)
            self.cache[tile] = raw
        raw = self.cache[tile]
        if raw is None:
            return None
        # The bytes of a row are stored as differences, all highest bytes first, then the next highest.
        flat = bytes(accumulate(raw[row * stride:(row + 1) * stride], lambda a, b: a + b & 255))
        mixed = bytearray(stride)
        for place in range(4):
            mixed[place::4] = flat[place * TILE_SIDE:(place + 1) * TILE_SIDE]
        values = self.cache[tile, row] = struct.unpack(f">{TILE_SIDE}f", mixed)
        return values

    def values(self, cells):
        """Value at each 10 m cell (column, row counted from the zone's origin); None where there is no data."""
        out = []
        west, north = int(self.west // PIXEL), int(self.north // PIXEL)
        across = math.ceil(self.width / TILE_SIDE)
        for col, row in cells:
            c, r = col - west, north - 1 - row
            if not (0 <= c < self.width and 0 <= r < self.height):
                out.append(None)
                continue
            line = self._row(r // TILE_SIDE * across + c // TILE_SIDE, r % TILE_SIDE)
            value = line[c % TILE_SIDE] if line else None
            out.append(None if value is None or value == self.empty or not math.isfinite(value) else value)
        return out


def decibels(power):
    return 10 * math.log10(power)


def median(ordered):
    n = len(ordered)
    return (ordered[n // 2] + ordered[(n - 1) // 2]) / 2


class Unreadable(Exception):
    """One pass could not be read. Others may still be."""

    def __init__(self, record, cause):
        super().__init__(str(cause))
        self.record, self.cause = record, cause


def measure(group, project, min_valid):
    """Backscatter of one pass over the area. Returns (reason or None, record), or raises Unreadable."""
    first = group[0]
    record = {"nz_date": first["nz"].date().isoformat(), "nz_time": first["nz"].strftime("%H:%M"), "acquired_at": first["acquired_at"],
              "satellite": first["satellite"], "relative_orbit": first["orbit"][0], "orbit_direction": first["orbit"][1],
              "product": COLLECTION, "pixel_size_m": PIXEL, "images": [s["id"] for s in group],
              "source_urls": [ITEM_URL + s["id"] for s in group]}
    group = [scene for scene in group if "vv" in scene["links"]]
    if not group:
        return "no_vv_band", record
    bands = ("vv", "vh") if any("vh" in scene["links"] for scene in group) else ("vv",)
    zone, cells, found, used, trouble = None, [], {}, {}, None
    for band in bands:
        for scene in group:
            if zone is not None and None not in found.setdefault(band, [None] * len(cells)):
                break
            if band not in scene["links"]:
                continue
            try:
                image = Cog(scene["links"][band])
                if zone is None:
                    zone = image.zone
                    cells = [(col, row) for row, a, b in boundary.cells(project(zone), PIXEL) for col in range(a, b)]
                    if len(cells) < MIN_PIXELS:
                        raise SourceError(f"Area holds {len(cells)} image pixels of 10 m; at least {MIN_PIXELS} are needed", 2)
                    found[band] = [None] * len(cells)
                gaps = [i for i, v in enumerate(found[band]) if v is None]
                for i, value in zip(gaps, image.values([move(cells[i], zone, image.zone) for i in gaps])):
                    if value is not None:
                        found[band][i] = value
                        used[scene["id"]] = True
            except SourceError as exc:
                if exc.code == 2 or exc.limited:
                    raise
                trouble = trouble or exc
        if trouble and None in found.get(band, [None]):
            raise Unreadable(record, trouble)
    # Both bands are averaged over the same pixels, or their ratio would compare different ground.
    pixels = [values for values in zip(*(found[band] for band in bands)) if None not in values]
    record.update(pixels=len(cells), pixels_used=len(pixels), pixels_no_data=len(cells) - len(pixels),
                  valid_share=round(len(pixels) / len(cells), 4))
    if len(pixels) < MIN_PIXELS or len(pixels) < min_valid * len(cells):
        return "no_data_pixels" if pixels else "outside_image", record
    record["images"] = [i for i in record["images"] if i in used]
    record["source_urls"] = [ITEM_URL + i for i in record["images"]]
    if sum(p[0] < FILLER for p in pixels) > MAX_FILLER_SHARE * len(pixels) or min(map(min, pixels)) <= 0:
        return "unusable_values", record
    bright = False
    for band, values in zip(bands, zip(*pixels)):
        mean, middle = math.fsum(values) / len(values), median(sorted(values))
        bright = bright or decibels(mean) - decibels(middle) > BRIGHT_GAP
        record.update({f"{band}_gamma0_linear": round(mean, 6), f"{band}_gamma0_db": round(decibels(mean), 2),
                       f"{band}_median_db": round(decibels(middle), 2)})
        found[band] = mean
    if len(bands) == 1:
        record.update(vh_gamma0_linear=None, vh_gamma0_db=None, vh_median_db=None, vh_vv_ratio_db=None,
                      vh_missing="this image was recorded in VV only")
    else:
        record["vh_vv_ratio_db"] = round(decibels(found["vh"] / found["vv"]), 2)
    record["bright_pixels_dominate"] = bright
    return None, record


def none_readable(lost):
    """One error for passes that all failed, whatever order they were tried in."""
    failures = ranked([(u.record["images"][0], u.cause) for u in lost])
    code, _, retry_after = combine(failures)
    said = "; ".join(dict.fromkeys(str(exc).removeprefix("network error: ") for _, exc in failures[:3]))
    more = f"; and {len(failures) - 3} more" if len(failures) > 3 else ""
    return SourceError(f"{'network error: ' if code in (4, 5) else ''}none of the image files could be read: {said}{more}", code, retry_after, meta={
        **failures[0][1].meta, "could_not_read": [{"image": image, **exc.meta, **why(exc)} for image, exc in failures]})


def scan(groups, project, min_valid, readings):
    """Read passes in order until enough readings are found. If the source asks us to slow down
    part-way, the readings already made are kept."""
    found, refused, lost, left, stopped = [], [], [], len(groups), None
    for group in groups[:MAX_PASSES]:
        if len(found) >= readings:
            break
        try:
            reason, record = measure(group, project, min_valid)
        except Unreadable as exc:
            lost.append(exc)
            refused.append({"reason": "image_file_unreadable", **exc.record, "failure": {**exc.cause.meta, **why(exc.cause)}})
        except SourceError as exc:
            if not (exc.limited and found):
                raise
            stopped = exc
            break
        else:
            if reason:
                refused.append({"reason": reason, **record})
            else:
                found.append(record)
        left -= 1
    if lost and not found and len(lost) == len(refused):
        raise none_readable(lost)
    unusable = sum(r["reason"] == "unusable_values" for r in refused)
    cut = bool(left) and len(found) < readings
    return {"status": "ok" if found else "no_images" if not groups else "partial" if left or lost else "no_usable_image",
            "partial": bool(lost or unusable or cut), "readings": found, "refused": refused, "passes_unchecked": left,
            "passes_unreadable": len(lost), "passes_unusable": unusable, "stopped_early": cut,
            **({"stopped_by": {**stopped.meta, **why(stopped)}} if stopped else {})}
