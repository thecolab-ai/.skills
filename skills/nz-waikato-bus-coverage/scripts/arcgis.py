"""Bounded, checked reads of public ArcGIS feature layers."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from urllib.parse import urlencode, urlsplit

from runner import InputError, SourceChanged, nzfetch

PAGE = 500


def reply(url, **params):
    address = url + "?" + urlencode({"f": "json", **params})
    data = nzfetch.fetch_json(address, timeout=20, allowed_hosts={urlsplit(url).hostname},
                              max_bytes=12_000_000, same_page=True)
    if not isinstance(data, dict):
        raise SourceChanged("The map service sent something other than a record set.")
    if "error" in data:
        # ArcGIS reports failures inside an HTTP 200 reply.
        code = (data["error"] or {}).get("code")
        text = str((data["error"] or {}).get("message") or "no reason given")[:200]
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"map service refused access (ArcGIS code {code}: {text})")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError(f"map service unavailable (ArcGIS code {code}: {text})")
        raise SourceChanged(f"The map service rejected the query (ArcGIS code {code}: {text}).")
    return data


class Layer:
    """One feature layer, checked against the item and fields this skill was built on."""

    def __init__(self, url, item, fields, key="OBJECTID"):
        self.url, self.item, self.fields, self.key = url, item, fields, key

    def edited(self):
        """When the layer's data last changed. Refuses a layer that is not the expected one."""
        info = reply(self.url)
        if info.get("serviceItemId") != self.item:
            raise SourceChanged("The map layer now belongs to a different published item.")
        self.names = {field["name"] for field in info["fields"]}
        missing = [name for name in self.fields if name not in self.names]
        if missing:
            raise SourceChanged(f"The map layer no longer has the fields {', '.join(missing)}.")
        if info["objectIdField"] != self.key:
            raise SourceChanged("The map layer now numbers its records differently.")
        self.info = info
        editing = info.get("editingInfo") or {}
        stamp = editing.get("dataLastEditDate") or editing.get("lastEditDate")
        if type(stamp) is not int:
            return None
        when = datetime.fromtimestamp(stamp / 1000, timezone.utc)
        if when > datetime.now(timezone.utc) + timedelta(days=1):
            raise SourceChanged("The map layer reports an edit date in the future.")
        return when

    def count(self, where, **area):
        found = reply(self.url + "/query", where=where, returnCountOnly="true", **area).get("count")
        if type(found) is not int or found < 0:
            raise SourceChanged("The map service did not give a record count.")
        return found

    def rows(self, where, cap=4000, shapes=True, **area):
        """Every matching feature, or an error. The count proves both an empty and a whole answer."""
        total = self.count(where, **area)
        if total > cap:
            raise InputError(f"{total} map records match, over this skill's limit of {cap}. Use a smaller area or a filter.")
        features = []
        while len(features) < total:
            data = reply(self.url + "/query", where=where, outFields=",".join([self.key, *self.fields]),
                         returnGeometry="true" if shapes else "false", outSR=4326,
                         orderByFields=self.key, resultOffset=len(features), resultRecordCount=PAGE, **area)
            batch = data.get("features")
            if not isinstance(batch, list) or not batch:
                raise SourceChanged(f"The map service stopped after {len(features)} of {total} records.")
            features += batch
        keys = [feature["attributes"][self.key] for feature in features]
        if len(features) != total or len(set(keys)) != total:
            raise SourceChanged("The map records changed while they were being read. Try again.")
        return features

    def values(self, field, where="1=1"):
        """The distinct values the source holds in one field now."""
        data = reply(self.url + "/query", where=where, outFields=field, returnDistinctValues="true",
                     returnGeometry="false", orderByFields=field)
        if data.get("exceededTransferLimit"):
            raise SourceChanged(f"Too many values in {field} to list.")
        return [f["attributes"][field] for f in data["features"] if f["attributes"][field] is not None]

    def newest(self, field, where="1=1"):
        """The largest value of a date field, as epoch milliseconds or None."""
        data = reply(self.url + "/query", where=where, outStatistics=json.dumps(
            [{"statisticType": "max", "onStatisticField": field, "outStatisticFieldName": "newest"}]))
        # Services differ on the case of the name they hand back.
        found = {name.lower(): value for name, value in data["features"][0]["attributes"].items()}
        return found["newest"]


def envelope(box):
    """The box to ask the server for: a hair wider, as layers in other map projections bend its edges."""
    west, south, east, north = box
    across, up = (east - west) * 0.002, (north - south) * 0.002
    wider = (max(west - across, -180), max(south - up, -90), min(east + across, 180), min(north + up, 90))
    return {"geometry": ",".join(f"{part:.7f}" for part in wider), "geometryType": "esriGeometryEnvelope",
            "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}


def day(stamp):
    """A calendar date held as midnight UTC. None stays None."""
    if stamp is None:
        return None
    if type(stamp) is not int:
        raise ValueError(f"not a date: {stamp!r}")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=stamp)).date().isoformat()


def text(value):
    """A trimmed label, or None. The replacement character means the label was damaged upstream."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"not text: {value!r}")
    return " ".join(value.split()) or None


def point(feature):
    place = feature.get("geometry") or {}
    if not isinstance(place, dict):
        raise ValueError("invalid point geometry")
    lon, lat = place.get("x"), place.get("y")
    if any(type(part) not in (int, float) or not math.isfinite(part) for part in (lon, lat)):
        raise ValueError("no usable coordinates")
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("coordinates are not WGS84 degrees")
    return round(lon, 6), round(lat, 6)


def within(features, box):
    """Keep the point records inside the exact box. Far-off records mean the filter was ignored, so nothing can be trusted."""
    west, south, east, north = box
    slack_x, slack_y = 0.05 + east - west, 0.05 + north - south
    kept = []
    for feature in features:
        try:
            lon, lat = point(feature)
        except ValueError:
            kept.append(feature)  # to be counted as unreadable by read()
            continue
        if not (west - slack_x <= lon <= east + slack_x and south - slack_y <= lat <= north + slack_y):
            raise SourceChanged("The map service returned records from outside the area asked for.")
        if west <= lon <= east and south <= lat <= north:
            kept.append(feature)
    return kept


def read(features, key, parse, alone=True):
    """Parse each record on its own, so one odd record does not lose the rest.

    Pass alone=False when other layers add to the same answer, and call `usable` on the whole of it.
    """
    good, skipped = [], []
    for feature in features:
        try:
            good.append(parse(feature))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            skipped.append({"record": feature["attributes"].get(key), "reason": str(exc)})
    if alone:
        usable(good, skipped)
    return good, skipped


def usable(good, skipped):
    """An answer with nothing but unreadable records is an error, not an empty answer."""
    if skipped and not good:
        raise SourceChanged(f"None of the {len(skipped)} matching records could be read. First reason: {skipped[0]['reason']}")


def circle(near, km):
    """The box around a circle, for asking the server. Distance is then checked locally."""
    lat, lon = near
    up = km / 110.574
    across = km / (111.320 * math.cos(math.radians(lat)))
    return lon - across, lat - up, lon + across, lat + up


def distance_km(near, lon, lat):
    a, b = math.radians(near[0]), math.radians(lat)
    h = (math.sin((b - a) / 2) ** 2
         + math.cos(a) * math.cos(b) * math.sin(math.radians(lon - near[1]) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def place(value):
    """--near LAT,LON within New Zealand."""
    try:
        lat, lon = (float(part) for part in value.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("must be LAT,LON in WGS84 degrees, for example -36.83,175.70") from None
    if not (-53 < lat < -28 and (165 < lon <= 180 or -180 <= lon < -174)):
        raise argparse.ArgumentTypeError("must be a New Zealand LAT,LON, latitude first, for example -36.83,175.70")
    return lat, lon


def radius(value):
    try:
        km = float(value)
    except ValueError:
        km = math.nan
    if not 0 < km <= 50:
        raise argparse.ArgumentTypeError("must be kilometres above 0 and up to 50")
    return km
