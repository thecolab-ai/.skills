#!/usr/bin/env python3
"""Soil drainage, 1989 and 2020 land use, and the nearest mapped river at a New Zealand point."""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import struct
import sys
import tempfile
import urllib.parse
import zlib
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402

CC_BY = "CC BY 4.0"
DRAINAGE_ZIP = ("https://datastore.landcareresearch.co.nz/dataset/486076fc-878a-42af-b245-889e4dc3ad1e/resource/"
                "13360a13-c478-4d7d-980f-3db44a749fa7/download/nzenvds_v1.1_finalnztm.zip")
# One member of a 4.4 GB archive that has not changed since April 2022, pinned by position and checksum.
MEMBER = {"name": b"NZEnvDS_V1.1_finalNZTM/final_layers_nztm/soil_drainage.tif", "offset": 2075419165,
          "length": 10694245, "packed": 10694157, "size": 20518427, "crc": 2041811591}
LAND_USE_URL = ("https://arcgis.mfe.govt.nz/server1/rest/services/Unrestricted/"
                "MfE_LUCAS_LUM_NZ_Mainland_2020_v005_feature/FeatureServer/0/query")
RIVER_URL = ("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
             "LINZ_NZ_River_Name_Lines_Pilot/FeatureServer/0/query")
LAND_USE_FIELDS = ("LUCID_2020", "SUBID_2020", "LUCID_1989", "SUBID_1989")
RIVER_TYPES = {"river_cl": "river", "canal_cl": "canal", "drain_cl": "drain"}

LAYERS = {
    "drainage": {
        "title": "Soil drainage class (NZEnvDS v1.1, from LENZ)",
        "source_url": DRAINAGE_ZIP, "landing_page": "https://datastore.landcareresearch.co.nz/dataset/nzenvds",
        "publisher": "Manaaki Whenua - Landcare Research", "licence": CC_BY,
        "scale": "100 m grid, modelled nationally", "data_date": "2002 (made for LENZ, Leathwick et al. 2002)",
        "latest_data": "2002",
        "caution": "First look only. Too coarse for one paddock, and it can disagree with a local soil survey."},
    "land-use": {
        "title": "LUCAS NZ Land Use Map 2020 v005",
        "source_url": LAND_USE_URL,
        "landing_page": "https://data.mfe.govt.nz/layer/117733-lucas-nz-land-use-map-2020-v005/",
        "publisher": "Ministry for the Environment", "licence": CC_BY,
        "scale": "Not stated by the service. The ministry's guide to earlier LUCAS maps gives a 1 ha minimum area and 30 m minimum width",
        "data_date": "Nominally 31 December 1989 and 31 December 2020", "latest_data": "2020-12-31",
        "caution": "Mapped for greenhouse gas reporting. It is not current stock or land use, and gives no carbon entitlement."},
    "river": {
        "title": "LINZ NZ River Name Lines (Pilot)",
        "source_url": RIVER_URL, "landing_page": "https://data.linz.govt.nz/layer/103632-nz-river-name-lines-pilot/",
        "publisher": "Toitū Te Whenua Land Information New Zealand", "licence": CC_BY,
        "scale": "1:50,000 topographic map lines", "data_date": "Names from Topo50 maps as of December 2018",
        "latest_data": "2018-12",
        "caution": "Distance is to the mapped line, not the bank. Small streams and drains are often missing."},
}


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, message, code=6, retry_after=None, *, meta=None):
        super().__init__(message)
        self.code, self.retry_after, self.meta = code, nzfetch.wait_with(code, retry_after), meta or {}


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(call, url, **options):
    try:
        return call(url, **options)
    except nzfetch.RateLimited as exc:
        raise SourceError("network error: rate limited by the source", 4, exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SourceError("network error: blocked by the source", 4, exc.retry_after) from exc
    except nzfetch.ResponseTooLarge as exc:
        raise SourceError("Source ignored the size limit or byte range", 6, exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        code = 6 if "invalid JSON" in str(exc) else 5
        raise SourceError(f"{'network error: ' if code == 5 else ''}{exc}", code, exc.retry_after) from exc


def nztm(lon, lat):
    """WGS84 to NZTM2000 metres (transverse Mercator series, better than 0.1 m on the mainland)."""
    a, f = 6378137.0, 1 / 298.257222101
    n = f / (2 - f)
    e = math.sqrt(f * (2 - f))
    scale = .9996 * a / (1 + n) * (1 + n * n / 4 + n**4 / 64)
    series = (n / 2 - 2 * n * n / 3 + 5 * n**3 / 16, 13 * n * n / 48 - 3 * n**3 / 5, 61 * n**3 / 240)
    phi, delta = math.radians(lat), math.radians(lon - 173)
    t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
    xi, eta = math.atan2(t, math.cos(delta)), math.atanh(math.sin(delta) / math.sqrt(1 + t * t))
    x = eta + sum(c * math.cos(2 * i * xi) * math.sinh(2 * i * eta) for i, c in enumerate(series, 1))
    y = xi + sum(c * math.sin(2 * i * xi) * math.cosh(2 * i * eta) for i, c in enumerate(series, 1))
    return 1600000 + scale * x, 10000000 + scale * y


# Soil drainage

def inflate_raw(data, size):
    """Inflate a raw DEFLATE stream meant to hold size bytes, producing at most one byte more."""
    inflater = zlib.decompressobj(-15)
    out = inflater.decompress(data, size + 1)
    if len(out) <= size and not inflater.eof:
        raise zlib.error("incomplete compressed layer")
    return out


def unpack_member(data):
    """Check the pinned archive member and return the TIFF inside it."""
    try:
        head = struct.unpack_from("<IHHHHHIIIHH", data)
    except struct.error as exc:
        raise SourceError("Source schema error: drainage archive is truncated") from exc
    start = 30 + head[9] + head[10]
    if head[0] != 0x04034B50 or data[30:30 + head[9]] != MEMBER["name"] or head[3] != 8:
        raise SourceError("Source schema error: the drainage archive has changed; the pinned layer is not where it was")
    try:
        body = inflate_raw(data[start:start + MEMBER["packed"]], MEMBER["size"])
    except zlib.error as exc:
        raise SourceError("Source schema error: drainage layer does not decompress") from exc
    if len(body) != MEMBER["size"] or zlib.crc32(body) != MEMBER["crc"]:
        raise SourceError("Source schema error: drainage layer does not match its pinned checksum")
    return body


def cache_path():
    root = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return pathlib.Path(root) / "thecolab-skills" / "nz-land-layers" / f"soil_drainage-v1.1-{MEMBER['crc']}.bin"


def drainage_tiff():
    """The national drainage layer and its retrieval time, downloaded once (10.7 MB) and then reused."""
    path = cache_path()
    stamp = lambda seconds: datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        saved = unpack_member(path.read_bytes()), stamp(path.stat().st_mtime), True
        nzfetch.forget_wait()  # any wait on record is about another request
        return saved
    except (OSError, SourceError):
        pass  # no usable copy: fetch it again
    end = MEMBER["offset"] + MEMBER["length"] - 1
    data = fetch(nzfetch.fetch_bytes, DRAINAGE_ZIP, headers={"Range": f"bytes={MEMBER['offset']}-{end}"}, timeout=60,
                 expect_json=False, allowed_hosts={"datastore.landcareresearch.co.nz"}, max_bytes=MEMBER["length"])[0]
    body = unpack_member(data)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            handle.write(data)
        os.replace(handle.name, path)
    except OSError:
        pass  # the answer does not depend on being able to keep a copy
    return body, stamp(datetime.now().timestamp()), False


def unlzw(data, size):
    """TIFF LZW, most significant bit first, with the early code-width change."""
    out, table = bytearray(), []
    width, buffer, held, last = 9, 0, 0, None
    for byte in data:
        buffer = (buffer << 8 | byte) & 0xFFFFFFFF
        held += 8
        if held < width:
            continue
        held -= width
        code = buffer >> held & (1 << width) - 1
        if code == 257:
            break
        if code == 256:
            table, width, last = [bytes([i]) for i in range(256)] + [b"", b""], 9, None
            continue
        if last is None:
            entry = table[code]
        else:
            entry = table[code] if code < len(table) else last + last[:1]
            table.append(last + entry[:1])
            width = 9 + (len(table) >= 511) + (len(table) >= 1023) + (len(table) >= 2047)
        out += entry
        last = entry
    if len(out) != size:
        raise SourceError("Source schema error: drainage row has the wrong length")
    return bytes(out)


def drainage_value(tiff, east, north):
    """Raw class at a point, or None outside the grid or where it is NaN."""
    try:
        if tiff[:4] != b"II*\0":
            raise SourceError("Source schema error: drainage layer is not the expected TIFF")
        at = struct.unpack_from("<I", tiff, 4)[0]
        tags = {}
        for i in range(struct.unpack_from("<H", tiff, at)[0]):
            tag, kind, count = struct.unpack_from("<HHI", tiff, at + 2 + 12 * i)
            tags[tag] = (kind, count, at + 10 + 12 * i)

        def read(tag, index=0):
            kind, count, slot = tags[tag]
            code = {3: "H", 4: "I", 12: "d"}[kind]
            size = struct.calcsize(code)
            start = slot if size * count <= 4 else struct.unpack_from("<I", tiff, slot)[0]
            return struct.unpack_from("<" + code, tiff, start + size * index)[0]
        if [read(t) for t in (258, 259, 277, 278, 317, 339)] != [32, 5, 1, 1, 1, 3]:
            raise SourceError("Source schema error: drainage layer layout has changed")
        width, height, pixel = read(256), read(257), read(33550)
        col, row = math.floor((east - read(33922, 3)) / pixel), math.floor((read(33922, 4) - north) / pixel)
        if not (0 <= col < width and 0 <= row < height):
            return None
        start, length = read(273, row), read(279, row)
        value = struct.unpack_from("<f", unlzw(tiff[start:start + length], width * 4), col * 4)[0]
    except (struct.error, KeyError, IndexError) as exc:
        raise SourceError("Source schema error: drainage layer is unreadable") from exc
    return None if math.isnan(value) else value


def drainage(lon, lat, _radius):
    tiff, retrieved, cached = drainage_tiff()
    value = drainage_value(tiff, *nztm(lon, lat))
    extra = {"retrieved_at": retrieved, "from_cache": cached}
    if value is None:
        return {"status": "no_data", "drainage_class": None, "meaning": "The layer has no value here", **extra}
    if value == 0:
        return {"status": "unknown", "drainage_class": None,
                "meaning": "The layer holds 0 here, which means unknown. It is not a drainage class", **extra}
    if value not in (1, 2, 3, 4, 5):
        raise SourceError(f"Source schema error: unexpected drainage class {value}")
    label = {1: "very poor", 5: "good (well drained)"}.get(int(value))
    return {"status": "ok", "drainage_class": int(value),
            "meaning": label or f"{int(value)} on a scale from 1 (very poor) to 5 (good, well drained)", **extra}


# Land use and rivers

def query(url, fields, **parameters):
    values = {"f": "json", "outFields": ",".join(fields), "spatialRel": "esriSpatialRelIntersects", **parameters}
    page = fetch(nzfetch.fetch_json, f"{url}?{urllib.parse.urlencode(values)}", timeout=20,
                 allowed_hosts={urllib.parse.urlparse(url).hostname}, browser_headers=False)
    if not isinstance(page, dict) or "error" in page or not isinstance(page.get("features"), list):
        detail = page.get("error", {}).get("message") if isinstance(page, dict) and isinstance(page.get("error"), dict) else None
        raise SourceError(f"Source schema error: unexpected map service answer{f' ({detail})' if detail else ''}")
    if page.get("exceededTransferLimit"):
        raise SourceError("The map service cut its answer short; use a smaller radius", 7)
    try:
        for feature in page["features"]:
            if set(fields) - set(feature["attributes"]):
                raise KeyError("field")
    except (KeyError, TypeError) as exc:
        raise SourceError("Source schema error: a map service field is missing") from exc
    return page["features"]


def coded(text):
    """Split a value like '75 - Grassland - High producing' into its code and name."""
    if text is None:
        return None
    code, separator, name = str(text).partition(" - ")
    if not separator or not code.strip().isdigit():
        raise SourceError(f"Source schema error: unexpected land use value {text!r}")
    return {"code": int(code), "name": name}


def land_use(lon, lat, _radius):
    features = query(LAND_USE_URL, LAND_USE_FIELDS, geometry=f"{lon},{lat}", geometryType="esriGeometryPoint",
                     inSR=4326, returnGeometry="false")
    if not features:
        return {"status": "no_data", "meaning": "No mapped land use here. The layer covers the mainland and nearby islands only"}
    found = []
    for feature in features:
        row = feature["attributes"]
        entry = {f"land_use_{year}": {"class": coded(row[f"LUCID_{year}"]), "subclass": coded(row[f"SUBID_{year}"])}
                 for year in (2020, 1989)}
        if entry not in found:
            found.append(entry)
    if len(found) > 1:
        return {"status": "ambiguous", "meaning": "The point sits on a boundary between mapped areas", "candidates": found}
    return {"status": "ok" if all(found[0][k]["class"] for k in found[0]) else "unknown", **found[0]}


def distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length)) if length else 0
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def river(lon, lat, radius):
    east, north = nztm(lon, lat)
    features = query(RIVER_URL, ("name", "feat_type"), geometryType="esriGeometryEnvelope", inSR=2193, outSR=2193,
                     geometry=f"{east - radius},{north - radius},{east + radius},{north + radius}", returnGeometry="true")
    lines = []
    for feature in features:
        try:
            kind = RIVER_TYPES[feature["attributes"]["feat_type"]]
            metres = min(distance((east, north), a, b) for path in feature["geometry"]["paths"] for a, b in zip(path, path[1:]))
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise SourceError("Source schema error: unexpected river line") from exc
        if metres <= radius:  # corners of the search box reach further than the radius
            lines.append({"distance_m": metres, "name": (feature["attributes"]["name"] or "").strip() or None, "type": kind})
    lines.sort(key=lambda r: (r["distance_m"], r["name"] or ""))
    lines = [{**r, "distance_m": round(r["distance_m"])} for r in lines]  # rounded only after ranking
    first = lambda test: next((r for r in lines if test(r)), None)
    result = {"search_radius_m": radius, "nearest_river": first(lambda r: r["type"] == "river"),
              "nearest_named": first(lambda r: r["name"]),
              "nearest_canal_or_drain": first(lambda r: r["type"] != "river")}
    if not lines:
        return {"status": "none_mapped_within_radius", **result}
    return {"status": "ok", **result}


READERS = {"drainage": drainage, "land-use": land_use, "river": river}


def base(name):
    layer = LAYERS[name]
    meta = provenance(layer["source_url"], layer["publisher"], licence=layer["licence"], latest_data=layer["latest_data"])
    return {"layer": name, **{k: layer[k] for k in ("title", "scale", "data_date", "caution", "landing_page")}, **meta}


def source_meta():
    return provenance("https://datastore.landcareresearch.co.nz/dataset/nzenvds",
                      "Manaaki Whenua - Landcare Research, Ministry for the Environment, and Toitū Te Whenua LINZ", licence=CC_BY)


def point(args):
    lon, lat = args.lon, args.lat
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise InputError("longitude and latitude must be finite numbers")
    if not (165 <= lon <= 180 and -48 <= lat <= -33):
        hint = "; longitude and latitude look swapped" if -48 <= lon <= -33 else ""
        raise InputError(f"{lon}, {lat} is not a longitude, latitude on mainland New Zealand{hint}")
    names = list(dict.fromkeys(args.layer or READERS))
    records, failures = [], []
    for name in names:
        record = base(name)
        try:
            record.update(READERS[name](lon, lat, args.river_radius))
        except SourceError as exc:
            failures.append((name, exc))
            record.update(status="unavailable", error=str(exc), error_code=exc.code)
            if exc.retry_after:
                record["retry_after"] = exc.retry_after
        records.append(record)
    if len(failures) == len(names):
        code, message, retry_after = combine(failures)
        failed = [{"layer": name, "source_url": LAYERS[name]["source_url"], **describe(exc)} for name, exc in ranked(failures)]
        raise SourceError(message, code, retry_after, meta={"source_url": failed[0]["source_url"], "layers_not_read": failed})
    meta = {**source_meta(), "longitude": lon, "latitude": lat, "complete": not failures}
    if failures:
        meta["warning"] = "Partial answer: at least one layer could not be read. Its value is unknown."
    return result_envelope(records, meta)


def number(low, high):
    def parse(value):
        try:
            result = int(value)
            if low <= result <= high:
                return result
        except ValueError:
            pass
        raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
    return parse


def parser():
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    one = sub.add_parser("point", help="the land layers at one point")
    one.add_argument("--lon", type=float, required=True, help="WGS84 longitude")
    one.add_argument("--lat", type=float, required=True, help="WGS84 latitude")
    one.add_argument("--layer", action="append", choices=list(READERS), help="read only this layer; repeatable")
    one.add_argument("--river-radius", type=number(100, 5000), default=2000, help="how far to look for a river, in metres; default 2000")
    many = sub.add_parser("sources", help="source, scale, date and licence of each layer")
    for c in (one, many):
        c.add_argument("--json", action="store_true", help="emit machine-readable JSON with provenance")
    return p


def show(record):
    print(f"{record['title']}: {record.get('status', '')}".rstrip(": "))
    if record["layer"] == "drainage" and record.get("meaning"):
        print(f"  Class {record['drainage_class'] or 'unknown'}: {record['meaning']}")
    for entry in record.get("candidates", [record]):
        for year in (2020, 1989):
            use = entry.get(f"land_use_{year}")
            if use:
                print(f"  {year}: {(use['class'] or {}).get('name', 'unknown')} ({(use['subclass'] or {}).get('name', 'unknown')})")
    if record["layer"] == "land-use" and record.get("meaning"):
        print("  " + record["meaning"])
    for key in ("nearest_river", "nearest_named", "nearest_canal_or_drain"):
        if record.get(key):
            print(f"  {key.replace('_', ' ')}: {record[key]['name'] or 'unnamed'} {record[key]['type']}, {record[key]['distance_m']} m")
    if record.get("error"):
        print("  " + with_wait(record))
    print(f"  {record['scale']} | {record['data_date']} | {record['licence']} | {record['publisher']}")
    print(f"  {record['caution']}\n  {record['landing_page']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser(), argv)
        result = point(args) if args.command == "point" else result_envelope([base(n) for n in LAYERS], source_meta())
    except InputError as exc:
        return fail(argv, 2, str(exc))
    except SourceError as exc:
        return fail(argv, exc.code, str(exc), exc.retry_after, exc.meta)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        for record in result["results"]:
            show(record)
        if result["meta"].get("warning"):
            print(result["meta"]["warning"])
    return 0


def fail(argv, code, message, retry_after=None, meta=None):
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, {**source_meta(), **(meta or {})}, retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-land-layers: {message}" + (f" (retry after: {retry_after})" if retry_after else ""), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
