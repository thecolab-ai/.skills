"""Read Landsat 8 and 9 surface reflectance for one paddock from NASA's harmonised HLS files. Stdlib only.

The files sit in a public store that asks for an anonymous read token. The token is free to
anyone and is not a secret, but it is kept out of every answer and error message.

The store is Microsoft's copy of NASA's set, and it has holes. NASA's own public index says
which passes there should be, so that a hole is reported and not taken for "no image"."""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

import boundary
import sentinel
from sentinel import SourceError, nzfetch

API = "https://planetarycomputer.microsoft.com/api"
SEARCH_URL = f"{API}/stac/v1/search"
TOKEN_URL = f"{API}/sas/v1/token/hls2-l30"
ITEM_URL = f"{API}/stac/v1/collections/hls2-l30/items/"
SEARCH_HOST = "planetarycomputer.microsoft.com"
IMAGE_HOST = "hls2euwest.blob.core.windows.net"
INDEX_URL = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"
INDEX_HOST = "cmr.earthdata.nasa.gov"
INDEX = {"publisher": "NASA Common Metadata Repository (CMR), collection HLSL30 v2.0", "source_url": INDEX_URL}
INDEX_PAGE = 2000  # the most the index gives at once; 400 days over one point is under 200
SAME_PASS = timedelta(minutes=5)  # map tiles of one pass are seconds apart, and the next orbit is 99 minutes later
DELIVERY = timedelta(days=14)  # files normally arrive in 1 to 3 days, and stragglers within 9
NOT_HELD, NOT_YET, TILE_NOT_HELD = "not_in_microsoft_copy", "not_available_yet", "map_tile_not_in_microsoft_copy"
PIXEL = 30
PAGE = 100
MAX_PAGES = 5
CLOUD, NEAR_CLOUD, SHADOW, SNOW, WATER = 0b11, 0b100, 0b1000, 0b10000, 0b100000  # bits of the Fmask band
HIGH_AEROSOL = 0b11000000
NO_VIEW = 255

_token = {}


def token(renew=False):
    now = datetime.now(timezone.utc)
    if renew or not _token or now > _token["until"]:
        reply = sentinel._fetch(nzfetch.fetch_json, TOKEN_URL, allowed_hosts={SEARCH_HOST})
        try:
            expiry = datetime.fromisoformat(reply["msft:expiry"].replace("Z", "+00:00"))
            if expiry.tzinfo is None:
                raise ValueError("time zone")
            _token.update(value=str(reply["token"]), until=expiry - timedelta(minutes=2))
        except (KeyError, TypeError, ValueError, AttributeError):
            _token.clear()
            raise SourceError("Source schema error: unexpected reply from the image access service", url=TOKEN_URL) from None
    return _token["value"]


def _signed_fetch(url, **options):
    """Fetch an image file with the token, which any error message then leaves out."""
    try:
        return nzfetch.fetch_bytes(f"{url}?{token()}", **options)
    except nzfetch.FetchError as exc:
        exc.args = (re.sub(r"\?[^\s'\"]*", "", str(exc)),)
        raise exc from None


def fetch_range(url, start, length):
    options = {"headers": {"Range": f"bytes={start}-{start + length - 1}"}, "expect_json": False,
               "allowed_hosts": {IMAGE_HOST}, "max_bytes": length}
    try:
        return sentinel._fetch(_signed_fetch, url, **options)[0]
    except SourceError as exc:
        if exc.code != 4 or exc.limited:
            raise
        token(renew=True)  # an expired or withdrawn token is refused like a block, so ask once more with a new one
        return sentinel._fetch(_signed_fetch, url, **options)[0]


def search(lon, lat, start, end):
    """Every Landsat image touching a point between two UTC times."""
    body = {"collections": ["hls2-l30"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{start}/{end}", "limit": PAGE, "sortby": [{"field": "datetime", "direction": "desc"}]}
    items = []
    for _ in range(MAX_PAGES):
        page = sentinel._fetch(nzfetch.fetch_json, SEARCH_URL, data=json.dumps(body).encode(),
                               headers={"Content-Type": "application/json"}, allowed_hosts={SEARCH_HOST})
        try:
            items += page["features"]
            body = next((link["body"] for link in page["links"] if link["rel"] == "next"), None)
        except (KeyError, TypeError) as exc:
            raise SourceError("Source schema error: unexpected image search response", url=SEARCH_URL) from exc
        if not body:
            return items
    raise SourceError(f"Image search returned more than {len(items)} images; use a shorter period", 6, url=SEARCH_URL)


def listed(lon, lat, start, end):
    """Every Landsat image NASA's own index lists over a point between two UTC times."""
    query = {"short_name": "HLSL30", "version": "2.0", "point": f"{lon},{lat}", "temporal": f"{start},{end}", "page_size": INDEX_PAGE}
    page = sentinel._fetch(nzfetch.fetch_json, INDEX_URL, data=urllib.parse.urlencode(query).encode(), allowed_hosts={INDEX_HOST})
    try:
        images = []
        for entry in page["items"]:
            facts = entry["umm"]
            acquired_at = facts["TemporalExtent"]["RangeDateTime"]["BeginningDateTime"]
            taken = datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
            platform = facts["Platforms"][0]["ShortName"].lower()
            if taken.tzinfo is None or platform not in ("landsat-8", "landsat-9"):
                raise ValueError("time zone or satellite")
            cloud = next((a["Values"][0] for a in facts.get("AdditionalAttributes", []) if a["Name"] == "CLOUD_COVERAGE"), None)
            images.append({"id": facts["GranuleUR"], "tile": ".".join(facts["GranuleUR"].split(".")[2:4]), "taken": taken,
                           "acquired_at": acquired_at, "platform": platform, "cloud": cloud and float(cloud)})
        if page["hits"] != len(images):
            raise ValueError("count")
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise SourceError("Source schema error: unexpected reply from NASA's image index", url=INDEX_URL) from None
    return images


def not_held(images, groups, refused):
    """The listed passes that Microsoft's copy lacks, newest first.

    Passes are matched by the moment they were taken. One pass has several map tiles, and the copy names the
    wrong satellite for some, so neither image names nor satellites settle it. A pass that was held but turned
    down for showing only part of the area is also named when a further map tile of it is lacking."""
    same = lambda a, b: abs(a - b) <= SAME_PASS
    held = [scene for group in groups for scene in group]
    cut = [datetime.fromisoformat(r["acquired_at"].replace("Z", "+00:00")) for r in refused if r.get("pixels_outside_image")]
    recent, out = datetime.now(timezone.utc) - DELIVERY, []
    for image in sorted(images, key=lambda i: (i["taken"], i["id"]), reverse=True):
        beside = [scene for scene in held if same(scene["taken"], image["taken"])]
        if out and same(out[-1]["taken"], image["taken"]):
            continue
        if beside and (image["tile"] in {scene["tile"] for scene in beside} or not any(same(image["taken"], t) for t in cut)):
            continue
        out.append({"nz_date": image["taken"].astimezone(sentinel.NZ).date().isoformat(), "acquired_at": image["acquired_at"],
                    "satellite": image["platform"], "image": image["id"], "whole_image_cloud_percent": image["cloud"], "taken": image["taken"],
                    "reason": NOT_YET if image["taken"] > recent else TILE_NOT_HELD if beside else NOT_HELD})
    return out


def describe(item):
    """The catalogue facts this skill relies on, checked."""
    try:
        props = item["properties"]
        product, tile, taken_id = item["id"].split(".")[1:4]
        code = str(props.get("proj:code") or props.get("proj:epsg")).removeprefix("EPSG:")
        zone = int(code[3:]) if code[:3] in ("326", "327") and len(code) == 5 else 0
        if product != "L30" or not 1 <= zone <= 60:
            raise ValueError("product or projection")
        if props["platform"] not in ("landsat-8", "landsat-9"):
            raise ValueError("satellite")
        taken = datetime.fromisoformat(props["datetime"].replace("Z", "+00:00"))
        if taken.tzinfo is None:
            raise ValueError("time zone")
        links = {name: item["assets"][band]["href"] for name, band in (("mask", "Fmask"), ("red", "B04"), ("nir", "B05"))}
        if not all(re.fullmatch(rf"https://{re.escape(IMAGE_HOST)}/[\w./-]+\.tif", link) for link in links.values()):
            raise ValueError("image address")
        return {"id": item["id"], "taken": taken, "acquired_at": props["datetime"], "nz_date": taken.astimezone(sentinel.NZ).date(),
                "zone": zone, "links": links, "tile": f"{tile}.{taken_id}", "platform": props["platform"], "baseline": None,
                "cloud": props.get("eo:cloud_cover"), "source": "landsat", "assess": assess}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SourceError(f"Source schema error: unexpected image record ({exc})", url=SEARCH_URL) from exc


def passes(items):
    """Group images into satellite passes: one pass can show the area on several overlapping map tiles."""
    return sentinel.passes(items, describe)


class Cog(sentinel.Cog):
    """Full-resolution band of an HLS file: 30 m pixels, on a north zone grid whose northings are negative here."""

    PIXELS = (PIXEL,)
    CELL = PIXEL

    def __init__(self, url):
        super().__init__(url)
        try:
            self.signed = self.bits == 16
            self.empty = int(self._tag(42113)[0].strip(b"\0 "))
            offset = re.search(rb'name="add_offset"[^>]*>([^<]*)<', self._tag(42112)[0])
            if (self.signed and self._tag(339)[0] != 2) or self.empty != (-9999 if self.signed else NO_VIEW) \
                    or self.north >= 0 or (offset and float(offset[1])):
                raise ValueError
        except (KeyError, ValueError) as exc:
            raise SourceError("Source schema error: image values or grid are not laid out as expected", url=url) from exc

    def _fetch(self, start, length):
        return fetch_range(self.url, start, length)


def kind(mask):
    """What the quality mask says about one pixel. Several bits can be set; the first match names it."""
    return ("outside_image" if mask == NO_VIEW else "cloud_or_shadow" if mask & (CLOUD | SHADOW) else "next_to_cloud" if mask & NEAR_CLOUD
            else "snow_or_ice" if mask & SNOW else "water" if mask & WATER else "clear")


def whole_pixels(project_area, zone):
    """Pixels entirely inside the area. A 30 m pixel on the edge is too much hedge, track or neighbour."""
    return boundary.whole_cells(project_area(zone, False), PIXEL)


def assess(scene, project_area, min_clear):
    """Judge one image over the paddock. Returns (reason or None, record), or raises Unreadable."""
    cells = whole_pixels(project_area, scene["zone"])
    record = {"nz_date": scene["nz_date"].isoformat(), "acquired_at": scene["acquired_at"], "image": scene["id"],
              "satellite": scene["platform"], "product": "HLS L30 v2.0", "pixel_size_m": PIXEL,
              "source_url": ITEM_URL + scene["id"], "pixels": len(cells)}
    if len(cells) < sentinel.MIN_PIXELS:
        return "too_few_whole_pixels", record
    try:
        masks = Cog(scene["links"]["mask"]).values(cells)
        kinds = [kind(mask) for mask in masks]
        reason = sentinel.weigh(record, kinds, min_clear)
        if reason:
            return reason, record
        cells = [cell for cell, k in zip(cells, kinds) if k == "clear"]
        # Reported, never masked: here the flag follows bare and dry ground, so dropping it would leave only the green pixels.
        hazy = sum(k == "clear" and mask & HIGH_AEROSOL == HIGH_AEROSOL for mask, k in zip(masks, kinds))
        record["high_aerosol_share"] = round(hazy / len(cells), 4)
        red, nir = (Cog(scene["links"][band]) for band in ("red", "nir"))
        reason, found = sentinel.greenness(red.values(cells), nir.values(cells), 0, red.empty)
    except SourceError as exc:
        if exc.limited:
            raise
        raise sentinel.Unreadable(record, exc) from exc
    return reason, {**record, "clear_pixels": len(cells), **found, "whole_image_cloud_percent": sentinel.cloud_figure(scene)}
