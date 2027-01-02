"""Read a Marlborough District Council point layer: counted, paged and checked."""
from __future__ import annotations

from urllib.parse import urlencode

from kit import Changed, nzfetch
from empty_page import no_error

HOST = "gis.marlborough.govt.nz"
ROOT = f"https://{HOST}/server/rest/services/OpenData/OpenData2/MapServer"
PUBLISHER = "Marlborough District Council"
LICENCE = "CC BY 4.0"
DISTRICT = (172.5, -42.6, 175.0, -40.4)
PAGE = 1000


def quote(text):
    return "'" + text.replace("'", "''") + "'"


def get(layer, timeout, **params):
    reply = nzfetch.fetch_json(f"{layer}/query?{urlencode({'f': 'json', **params})}", timeout=timeout,
                               allowed_hosts={HOST}, max_bytes=8_000_000)
    if not isinstance(reply, dict):
        raise Changed("the council map sent an unexpected reply")
    if "error" in reply:
        problem = reply["error"] if isinstance(reply["error"], dict) else {}
        code, text = problem.get("code"), f"the council map answered with error {problem.get('code')}: {problem.get('message')}"
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(text)
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError(text)
        raise Changed(text)
    return no_error(reply, ignore=("exceededTransferLimit",))


def read(layer, fields, timeout, where="1=1"):
    """Every matching feature, or an error: a short read is never passed off as the full list."""
    total = get(layer, timeout, where=where, returnCountOnly="true").get("count")
    if type(total) is not int or not 0 <= total <= 20 * PAGE:
        raise Changed(f"the council map gave no usable record count ({total!r})")
    features, seen = [], set()
    while len(features) < total:
        page = get(layer, timeout, where=where, outFields=",".join(["OBJECTID", *fields]), outSR=4326, returnGeometry="true",
                   orderByFields="OBJECTID", resultOffset=len(features), resultRecordCount=PAGE)
        found = page.get("features")
        if not isinstance(found, list) or not found or (page.get("spatialReference") or {}).get("wkid") != 4326:
            raise Changed(f"the council map returned {len(features)} of {total} records")
        if page.get("exceededTransferLimit") and len(features) + len(found) == total:
            raise Changed("the council map reports more records than its count")
        ids = [f["attributes"]["OBJECTID"] for f in found]
        if seen.intersection(ids) or len(set(ids)) < len(ids) or len(features) + len(found) > total:
            raise Changed("the council map changed while it was being read: run the command again")
        seen.update(ids)
        features += found
    for name in fields:
        if features and not any(name in f["attributes"] for f in features):
            raise Changed(f"the council map no longer has the field {name}")
    return features


def place(feature):
    """(lon, lat) in WGS84, or (None, None) when the point is missing or outside the district."""
    point = feature.get("geometry") or {}
    if not isinstance(point, dict):
        return None, None
    x, y = point.get("x"), point.get("y")
    if not all(isinstance(v, (int, float)) for v in (x, y)):
        return None, None
    west, south, east, north = DISTRICT
    return (round(x, 6), round(y, 6)) if west <= x <= east and south <= y <= north else (None, None)


def inside(row, bbox):
    west, south, east, north = bbox
    return row["lon"] is not None and west <= row["lon"] <= east and south <= row["lat"] <= north
