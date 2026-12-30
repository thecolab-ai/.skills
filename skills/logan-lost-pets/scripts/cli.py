#!/usr/bin/env python3
"""Read Logan City Council's public impounded animal listings."""
import unicodedata
import re
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Logan City Council"
HOST = "services5.arcgis.com"
PAGE = "https://www.logan.qld.gov.au/residents/pets-and-animals/lost-found-wandering/impounded-animals"
LAYER = "https://services5.arcgis.com/ZUCWDRj8F77Xo351/ArcGIS/rest/services/Granicus%20Tables%20v3/FeatureServer/2"
QUERY = LAYER + "/query?where=kennel_number+LIKE+%27%25%25%27&"
FIELDS = ("kennel_number", "animal_type", "date_impounded", "suburb", "desexed", "sex", "colour")
SOURCE = QUERY + "outFields=" + ",".join(FIELDS) + "&returnGeometry=false&f=json"
LICENCE = "Logan City Council copyright. See https://www.logan.qld.gov.au/terms-of-use"
AEST = timezone(timedelta(hours=10))
NOTE = ("For reuniting lost animals. Excludes seized animals and those involved in dog attacks. "
        "Business-hours updates can lag. Descriptions may be wrong. Current custody and identity unknown. "
        "Impound dates are local to Queensland (AEST).")


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, sorted(parse_qsl(parts.query, keep_blank_values=True))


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                         accept="application/json,*/*", expect_json=True)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict):
        raise ValueError("Invalid ArcGIS response")
    if "error" in data:
        raise ValueError("Invalid ArcGIS reply")
    if data.get("exceededTransferLimit"):
        raise ValueError("Incomplete ArcGIS page")
    return data


def clean(value):
    if value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value or "<" in value:
        raise ValueError("Unreadable text")
    return " ".join(value.split()) or None


def listings(data, count, today):
    features = data["features"]
    if type(count) is not int or count < 0 or not isinstance(features, list) or len(features) != count:
        raise ValueError("Changed listing count")
    if count or "fields" in data:
        if sorted(f["name"] for f in data["fields"]) != sorted(FIELDS):
            raise ValueError("Changed fields")
    if not count:
        # Empty queries may omit the schema. Validate all supplied layer identifiers.
        ids = {k: v for k, v in data.items() if k not in ("features", "fields")}
        expected = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                    "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
        if ids != expected and (ids or "fields" not in data):
            raise ValueError("Unverified empty ArcGIS reply")
        return [], []
    rows, skipped = [], []
    for position, feature in enumerate(features, 1):
        kennel = None
        try:
            a = feature["attributes"]
            kennel = clean(a["kennel_number"])
            row = {key: clean(a[key]) for key in FIELDS}
            if not kennel or not row["animal_type"] or not row["date_impounded"]:
                raise ValueError("Missing kennel, animal type or date")
            date = datetime.strptime(row["date_impounded"], "%d/%m/%Y").date()
            if date > today:
                raise ValueError("Future impound date")
            row["date_impounded"] = date.isoformat()
            rows.append(row)
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(position=position, kennel_number=kennel, reason=str(exc)))
    if count and not rows:
        raise ValueError("No verifiable listings")
    rows.sort(key=lambda r: r["date_impounded"], reverse=True)
    return rows, skipped


def matches_listing(row, term):
    fields = [plain(row[k]) for k in ("suburb", "animal_type", "kennel_number", "colour")]
    if any(term in field for field in fields):
        return True
    # Combine whole words across fields. In particular male must never match female.
    words = set(re.findall(r"\w+", term)) - {"and"}
    available = set(re.findall(r"\w+", " ".join([*fields, plain(row["sex"])])))
    return bool(words) and words <= available


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="suburb, postcode, colour, type, sex or kennel number. Combine whole words")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.find) if args.find is not None else ""
        if args.find is not None and not term:
            raise Invalid("Enter an animal type, colour, sex, suburb, postcode or kennel number")
        layer = fetch(LAYER + "?f=json")
        if layer["name"] != "pet_vwAnimalsImpounded":
            raise ValueError("Unexpected council table")
        stamp = layer["editingInfo"]["dataLastEditDate"]
        now = datetime.now(timezone.utc)
        if type(stamp) is not int or not 0 < stamp <= now.timestamp() * 1000:
            raise ValueError("Invalid table edit time")
        edited = datetime.fromtimestamp(stamp / 1000, timezone.utc)
        summary = fetch(QUERY + "returnCountOnly=true&f=json")
        if set(summary) != {"count"}:
            raise ValueError("Unexpected count response")
        count = summary["count"]
        data = fetch(SOURCE)
        meta = provenance(PAGE, OWNER, licence=LICENCE, latest_data=edited.isoformat().replace("+00:00", "Z"))
        meta.update(query_url=SOURCE, total=count, note=NOTE)
        if now - edited > timedelta(days=7):
            meta["note"] += " Council feed last edited over seven days ago. Current custody unknown."
        rows, skipped = listings(data, count, now.astimezone(AEST).date())
        matches = [r for r in rows if matches_listing(r, term)]
        meta.update(returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if not count:
            meta["note"] += " No impounded animals listed. Check current custody with council."
        elif not matches:
            if skipped:
                return error_envelope(6, "No verified match in partial table", meta)
            raise Invalid("No matching verified listings")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"ArcGIS: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify impound register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), PAGE, file=sys.stderr)
    else:
        print(OWNER, PAGE, "edited", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["note"])
        print(m["returned"], "matches from", m["total"], "listings")
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["kennel_number"], row["date_impounded"], row["animal_type"],
                  row["suburb"] or "suburb unknown", row["colour"] or "colour unknown",
                  row["sex"] or "sex unknown", "desexed " + (row["desexed"] or "unknown"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
