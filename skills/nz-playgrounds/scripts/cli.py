#!/usr/bin/env python3
"""Find historical playground observations by public playground name or address."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = ("https://services1.arcgis.com/NIkwK16KnqB4PR1J/arcgis/rest/services/"
       "New_Zealand_TA_managed_playgrounds/FeatureServer/0")
OWNER = "Cancer Society and University of Otago Research Collaboration"
ITEM = "a9f4b73982b549358b96acba81df8380"
FIELDS = {
    "FID2": "id", "Playground": "playground", "Address": "address",
    "Year_photograph_taken": "photo_year", "PG_shade_cat": "play_equipment_shade",
    "Supervisor_shade_cat": "spectator_shade", "Shade__midday__summer_": "shade_notes",
    "Month_photograph_taken": "photo_month", "Surface": "surface",
    "Public_toilets": "public_toilets", "Drinking_fountain": "drinking_fountain",
    "Picnic_table": "picnic_table", "Seating": "seating",
    "Other_amenities": "other_amenities", "Accessible_equipment": "accessible_equipment",
    "Play_equipment": "equipment", "Junior": "young_children", "Parking": "parking",
}
MONTHS = set("Jan Feb Mar Apr May Jun June Jul Aug Sep Sept Oct Nov Dec".split())
PAGE = 20
NOTE = ("Historical photo-based assessment at midday in summer, without site inspection. "
        "Layer edit time does not date individual observations. Conditions now unknown. "
        "Read both shade labels with the notes. Spectator shade may not cover seating. "
        "Null fields are unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        status = data["error"].get("code")
        if status in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({status})")
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


def fetch(path="", **params):
    url = URL + path + "?" + urlencode({"f": "json", **params})
    data = fetch_json(url, allowed_hosts={"services1.arcgis.com"}, timeout=15, max_bytes=500_000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated result")
    return data


def layer_time(data):
    if (data["serviceItemId"] != ITEM or data["objectIdField"] != "FID2"
            or not set(FIELDS) <= {f["name"] for f in data["fields"]}):
        raise ValueError("Unexpected playground layer or missing column")
    stamp = data["editingInfo"]["dataLastEditDate"]
    if type(stamp) is not int or not 1_500_000_000_000 < stamp <= datetime.now(timezone.utc).timestamp() * 1000:
        raise ValueError("Invalid layer edit time")
    return datetime.fromtimestamp(stamp / 1000, timezone.utc)


def fold(value):
    return plain(re.sub(r"[_,.\u200b]", " ", value)).upper()


def attributes(data, ids, expected):
    """Match a complete batch by ID, including any unreadable slots."""
    features = data["features"]
    if (data["objectIdFieldName"] != "FID2" or not isinstance(features, list)
            or len(features) != len(ids)):
        raise ValueError("Incomplete playground batch")
    if "fields" in data and {f["name"] for f in data["fields"]} != set(expected):
        raise ValueError("Unexpected playground query columns")
    pending = set(ids)
    for feature in features:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        key = attrs.get("FID2") if isinstance(attrs, dict) else None
        if type(key) is not int:
            continue
        if key not in pending:
            raise ValueError("Unexpected or duplicate playground ID")
        pending.remove(key)
        yield key, attrs
    # The source does not guarantee response order. Identify omissions by set difference.
    for key in sorted(pending):
        yield key, {}


def page_ids(data, page, field=None, term=None, skipped=None):
    ids = data["objectIds"]
    if (data["objectIdFieldName"] != "FID2" or not isinstance(ids, list)
            or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids)
            or ("count" in data and (type(data["count"]) is not int or data["count"] != len(ids)))):
        raise ValueError("Unexpected playground IDs")
    if not ids and set(data) != {"objectIdFieldName", "objectIds"}:
        raise ValueError("Unrecognised empty playground index")
    if not ids and page == 1:
        return [], 0
    ids = sorted(ids)
    if field and ids:
        matches = []
        if skipped is None:
            skipped = []
        for start in range(0, len(ids), 1800):
            batch = ids[start:start + 1800]
            index = fetch("/query", where=f"FID2 BETWEEN {batch[0]} AND {batch[-1]}",
                          outFields=f"FID2,{field}", returnGeometry="false")
            for key, attrs in attributes(index, batch, ("FID2", field)):
                value = attrs.get(field)
                if not isinstance(value, str) or not value.strip() or "�" in value:
                    skipped.append(key)
                elif term in fold(value):
                    matches.append(key)
        ids = sorted(matches)
        if not ids and skipped:
            raise ValueError(f"No verifiable matches. Unreadable {field} for {len(skipped)} IDs {skipped}")
        if not ids:
            raise Invalid("No matching playground records")
    start = (page - 1) * PAGE
    if start >= len(ids):
        raise Invalid("Page beyond the matching records")
    return ids[start:start + PAGE], len(ids)


def parse(data, ids, field, term, year):
    found = {}
    for key, attrs in attributes(data, ids, FIELDS):
        row = {}
        for source, target in FIELDS.items():
            value = attrs.get(source)
            if target == "photo_year":
                if type(value) is int and value == 9999:
                    value = None
                    row["photo_year_warning"] = "Photo year unknown (source reports 9999)."
                elif type(value) is not int or not 1900 <= value <= year:
                    value = None
                    row["photo_year_warning"] = "Photo year missing or invalid."
            elif target != "id" and value is not None:
                if (not isinstance(value, str) or "\ufffd" in value
                        or (target == "photo_month" and value.strip() not in MONTHS)):
                    row.setdefault("unreadable_fields", []).append(target)
                    value = None
                else:
                    value = value.strip() or None
            row[target] = value
        if not row["playground"] or not row[FIELDS[field]]:
            found[key] = None
            continue
        if term not in fold(row[FIELDS[field]]):
            raise ValueError("Missing or mismatched playground")
        found[key] = row
    if not any(found.values()):
        raise ValueError("No readable playgrounds")
    return [found[key] for key in ids if found[key]]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    search = parser.add_mutually_exclusive_group(required=True)
    search.add_argument("--name")
    search.add_argument("--address")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        field = "Playground" if args.name is not None else "Address"
        term = fold(args.name or args.address or "")
        if (args.page < 1 or not re.fullmatch(r"[A-ZĀĒĪŌŪ0-9_# .,&'’()/-]{2,80}", term)
                or sum(ch.isalnum() for ch in term) < 2):
            raise Invalid("Use 2–80 characters including two letters or digits and a positive page")
        edited = layer_time(fetch())
        warnings, skipped = [], []
        ids, total = page_ids(fetch("/query", where="1=1", returnIdsOnly="true"), args.page, field, term, skipped)
        if skipped:
            warnings.append(f"{len(skipped)} unreadable {field} records omitted from search, IDs {skipped}.")
        rows = []
        if ids:
            data = fetch("/query", objectIds=",".join(map(str, ids)), outFields=",".join(FIELDS),
                         returnGeometry="false")
            rows = parse(data, ids, field, term, edited.year)
        meta = provenance(URL, OWNER, latest_data=edited.isoformat().replace("+00:00", "Z"))
        if len(rows) < len(ids):
            missing = [key for key in ids if key not in {r["id"] for r in rows}]
            skipped.extend(missing)
            warnings.append(f"{len(missing)} unreadable playgrounds omitted from this page, IDs "
                            + ", ".join(map(str, missing)))
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_ids=skipped)
        if any("unreadable_fields" in row for row in rows):
            warnings.append("Unreadable fields are null. See unreadable_fields on affected records.")
        meta.update(date_basis="layer data last edit (UTC)", total=total, returned=len(rows),
                    page=args.page, page_size=PAGE, has_more=args.page * PAGE < total,
                    paging_complete=len(rows) == total and not skipped, warning=" ".join([NOTE, *warnings]))
        if not total:
            meta["warning"] += " No playgrounds listed. Availability unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify playground records: {exc}", meta)


def main(argv):
    output = lookup(argv)
    if "--json" not in argv and not output.get("error") and not output["results"]:
        meta = output["meta"]
        print(meta["source_url"], "retrieved", meta["retrieved_at"], "layer edited", meta["latest_data"])
        print(meta["warning"])
    else:
        print(json.dumps(output, ensure_ascii=False))
    return output.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
