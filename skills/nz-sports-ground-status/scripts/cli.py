#!/usr/bin/env python3
"""Read one NZ council's published sports ground labels."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

SOURCES = {
    "selwyn": ("Selwyn District Council",
               "https://www.selwyn.govt.nz/recreation-And-facilities/sports-ground-closures"),
    "marlborough": ("Marlborough District Council",
                    "https://www.marlborough.govt.nz/recreation/parks-and-open-spaces/sports-parks/sports-park-status-openclosed"),
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Is-The-Game-On"),
}
LAYER = "https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/Is_the_Game_On_view/FeatureServer/0"
IDS = LAYER + "/query?where=1%3D1&returnIdsOnly=true&f=json"
DATA = LAYER + "/query?where=1%3D1&outFields=OBJECTID%2CGround_Name%2CField_Name%2CField_Status%2CEditDate&returnGeometry=false&f=json"


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={"services1.arcgis.com"}, timeout=15, max_bytes=1500000)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the API endpoint or query")
    reply = json.loads(body.decode("utf-8"))
    if isinstance(reply, dict) and isinstance(reply.get("error"), dict):
        status = reply["error"].get("code")
        if status in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({status})")
    return reply


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_key(value):
    # Councils use slashes for paired names and put towns in parentheses.
    name = re.sub(r"[/(),]", " ", plain(value))
    # Keep the conjunction distinct from the last letters of Portland.
    return " ".join(re.sub(r"\band\b", "&", name).replace("&", " & ").split())


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete or changed sports field listing. Coverage unknown.")


def damaged(markup):
    return re.search(r"<(?:del|s|strike)\b|line-through|\ufffd|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden",
                     markup, re.I)


def table(page, council):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and not NEXT_PAGE.search(page))
    block, = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    require(page.count("<table") == page.count("</table>") == 1)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    require(len(rows) >= 1 and len(rows) == block.count("<tr") == block.count("</tr>"))
    require(not damaged(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S)) and not damaged(rows[0]))
    headers = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if council == "selwyn":
        require(headers == ["Sportsground/Reserve", "Status", "Notes", "Sports"])
        require("Sports organisations are still responsible for postponing or cancelling games or training." in clean(page))
        note = "Sports organisations are still responsible for postponing or cancelling games or training."
    else:
        require(headers == ["Sports Parks", "Status"])
        note = ("This page is updated by 12.00 pm (noon) Monday to Friday. "
                "This page will not be updated during weekends and public holidays.")
        require(note in clean(page))
    require(rows[0].count("<th") == len(headers) and "<td" not in rows[0])
    if len(rows) == 1:
        require(re.fullmatch(r"<table\b[^>]*>\s*<thead>\s*" + re.escape(rows[0])
                             + r"\s*</thead>\s*<tbody>\s*</tbody>\s*</table>", block))
        require(not re.search(r"unavailable|failed to load|unable to load|maintenance|[?&]page=", page, re.I))
        return [], [], note
    records, skipped = [], []
    for i, row in enumerate(rows[1:], 1):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        ground = cells[0] if cells else ""
        if (len(cells) != len(headers) or len(cells) != row.count("<td") or len(cells) != row.count("</td>")
                or not ground or damaged(row) or re.search(r"<th\b|(?:row|col)span=", row)):
            skipped.append(f"row {i} / {ground or 'unknown ground'}")
            continue
        records.append(dict(ground=ground, field=None, listed_status=cells[1] or None, inspection=None,
                            notes=(cells[2] or None) if len(cells) == 4 else None,
                            sports=(cells[3] or None) if len(cells) == 4 else None))
    require(records)
    return records, skipped, note


def valid_text(value):
    return isinstance(value, str) and value.strip() and value.isprintable() and "\ufffd" not in value


def inspection(ms, current):
    if type(ms) is not int or ms <= 0:
        return None
    try:
        dt = datetime.fromtimestamp(ms / 1000, NZ)
    except (ValueError, OverflowError, OSError):
        return None
    return dt.isoformat(timespec="milliseconds") if dt <= current else None


def fields(index, data, current):
    require(isinstance(index, dict) and isinstance(data, dict))
    require(index.get("objectIdFieldName") == data.get("objectIdFieldName") == "OBJECTID")
    for reply in (index, data):
        require(not reply.get("exceededTransferLimit") and not {"error", "errors", "next", "nextPage"} & reply.keys())
    ids, features, columns = index.get("objectIds"), data.get("features"), data.get("fields")
    require(isinstance(ids, list) and all(type(i) is int for i in ids) and len(ids) == len(set(ids)))
    note = "Winter sports layer. Inspection dates vary by field and may be months old."
    # Live empty replies omit fields. Validate the older schema-bearing form below.
    if not ids:
        require(set(index) == {"objectIdFieldName", "objectIds"})
        if "fields" not in data:
            require(data == {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                             "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []})
            return [], [], note, []
        require(features == [] and set(data) == {"objectIdFieldName", "fields", "features"})
    require(isinstance(features, list) and isinstance(columns, list))
    require(all(isinstance(c, dict) for c in columns))
    status, = [c for c in columns if c.get("name") == "Field_Status"]
    require(any(c.get("name") == "EditDate" and c.get("alias") == "Inspection Date" for c in columns))
    domain = status.get("domain")
    require(isinstance(domain, dict) and isinstance(domain.get("codedValues"), list))
    codes = {}
    for pair in domain["codedValues"]:
        if isinstance(pair, dict) and valid_text(pair.get("code")) and valid_text(pair.get("name")):
            key = pair["code"]
            codes[key] = pair["name"] if key not in codes else None
    require(codes)
    if not ids:
        return [], [], note, []
    attrs = [f.get("attributes") if isinstance(f, dict) else None for f in features]
    attrs = [a for a in attrs if isinstance(a, dict) and type(a.get("OBJECTID")) is int]
    counts = Counter(a["OBJECTID"] for a in attrs)
    require(set(counts) <= set(ids) and len(features) <= len(ids) + sum(n - 1 for n in counts.values()))
    records = []
    incomplete = []
    skipped = [f"missing or duplicate field ID {i}" for i in ids if counts[i] != 1]
    for a in attrs:
        if counts[a["OBJECTID"]] != 1:
            continue
        # Null names occur in the layer. Missing or damaged search columns can hide a match.
        ground, field = a.get("Ground_Name"), a.get("Field_Name")
        if not (valid_text(ground) or valid_text(field)):
            skipped.append(f"field ID {a['OBJECTID']}")
            continue
        if ("Ground_Name" not in a or "Field_Name" not in a
                or any(v is not None and not valid_text(v) for v in (ground, field))):
            incomplete.append(a["OBJECTID"])
            ground = ground if valid_text(ground) else None
            field = field if valid_text(field) else None
        code = a.get("Field_Status")
        label = codes.get(code) if valid_text(code) else None
        if label and label.startswith("Non-Council managed. Phone"):
            label = "Non-Council managed"  # Omit the contact number.
        records.append(dict(ground=ground, field=field, listed_status=label, inspection=inspection(a.get("EditDate"), current),
                            notes=None, sports=None, field_id=a["OBJECTID"]))
    require(records)
    return records, skipped, note, incomplete


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", type=plain, choices=SOURCES)
    parser.add_argument("--search", help="part of a ground or field name")
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["selwyn"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        query = name_key(args.search)
        if args.search is not None and not query:
            raise InvalidInput("Enter a non-empty ground or field name.")
        incomplete = []
        if args.council == "whangarei":
            index = fetch_json(IDS)
            data = fetch_json(DATA)
            records, skipped, note, incomplete = fields(index, data, datetime.now(NZ))
            if incomplete:
                note += " Incomplete names for field IDs " + ", ".join(map(str, incomplete)) + "."
        else:
            page = fetch_text(url)
            records, skipped, note = table(page, args.council)
        literal = plain(args.search)
        rows = [r for r in records if any(query in name_key(r[k]) or literal in plain(r[k])
                                         for k in ("ground", "field"))]
        unknown = [r["field"] or r["ground"] for r in rows if r["listed_status"] is None]
        dates = [r["inspection"] for r in rows if r["inspection"]]
        meta = provenance(url, owner, latest_data=max(dates) if dates else None, licence=f"© {owner}")
        meta.update(timezone="Pacific/Auckland", total=len(records) + len(skipped), returned=len(rows),
                    partial=bool(skipped or unknown or incomplete), skipped_count=len(skipped), skipped=skipped,
                    unknown_status=unknown, unknown_count=len(unknown),
                    paging_complete=not any(k.startswith("missing or duplicate") for k in skipped),
                    conditions=note, no_match=not (rows or skipped or incomplete),
                    scope="Published labels only. Current ground conditions and game cancellations unknown.")
        if args.council == "whangarei":
            meta["data_url"] = DATA
        if not rows and (skipped or incomplete):
            return error_envelope(6, "An unreadable listing may match.", meta)
        if not records:
            meta["conditions"] += " No grounds listed. Playing conditions unknown."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify council listings: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["returned"], "of", m["total"], "listings.", m["scope"])
        print(m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
            print("Unknown status", m["unknown_count"], *m["unknown_status"])
        if not m["paging_complete"]:
            print("Incomplete field coverage.")
        if m["no_match"]:
            print("No matching listing.")
        for row in data["results"]:
            print(" | ".join(filter(None, (row["ground"], row["field"], row["listed_status"] or "status unknown",
                                           row["notes"], row["sports"], row["inspection"] or "date unknown"))))
        print(m["source_url"], "retrieved", m["retrieved_at"])
        if "data_url" in m:
            print(m["data_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
