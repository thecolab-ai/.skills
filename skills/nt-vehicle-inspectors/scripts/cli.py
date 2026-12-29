#!/usr/bin/env python3
"""Read the Northern Territory authorised vehicle inspector directory."""
import unicodedata
import argparse
import html
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
URL = f"https://{HOST}/driving/rego/vehicle-inspections/authorised-vehicle-inspectors"
OWNER = "Northern Territory Government"
LICENCE = "Copyright Northern Territory Government. Reuse restricted."
NT = timezone(timedelta(hours=9, minutes=30))
AREAS = ("Alice Springs", "Berrimah", "Casuarina", "Coconut Grove/Nightcliff", "Darwin",
         "East Arnhem", "Jabiru/Bathurst", "Katherine", "Marlow Lagoon", "Palmerston/Yarrawonga",
         "Parap", "Pine Creek", "Pinelands", "Rural", "Stuart Park", "Tennant Creek", "Winnellie")
WARNING = ("Page modification metadata may be stale. Individual listing dates, coverage and current "
           "authorisation unknown. Area tables only. Excludes mobile list and compliance checks.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed inspector directory")


def entries(area, table):
    headers = [clean(x) for x in re.findall(r"<th>(.*?)</th>", table, re.S)]
    require(headers == ["Business name", "Vehicle category", "Location", "Phone"])
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    require(len(rows) == body.count("<tr") == body.count("</tr>"))
    require(not re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip())
    require(rows or "<td" not in table)
    for index, row in enumerate(rows, 1):
        cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", row, re.S)]
        label = f"{area} row {index}"
        if (len(cells) != 4 or not cells[0] or clean(row) != " ".join(filter(None, cells))
                or any("\ufffd" in cell for cell in cells[:3])
                or re.search(r"<(?:s|strike|del|template)\b|<[^>]*\bhidden\b|display\s*:\s*none|line-through", row, re.I)):
            name = clean(row.split("</td>", 1)[0])
            yield dict(area=area, error=f"Skipped {label} ({name}): invalid listing")
            continue
        business, raw, location, phone = cells
        codes = re.split(r"\s*[;,][;,\s]*", raw)
        if len(set(codes)) != len(codes) or not all(c in set("ABCDEFGV") for c in codes):
            yield dict(area=area, error=f"Skipped {label} ({business}): invalid vehicle categories")
            continue
        if "\ufffd" in phone or len(re.sub(r"\D", "", phone)) != 10:
            phone = None
        yield dict(area=area, business=business, category_text=raw, categories=codes,
                   location=location, phone=phone)


def parse(page, now):
    # The CMS publishes its generation time inside an HTML comment.
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require("<h1>Find an authorised vehicle inspector</h1>" in page and "</html>" in page
            and not re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I))
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S").replace(tzinfo=NT)
    modified, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S")
    require(edited <= generated.replace(tzinfo=None) and -timedelta(minutes=5) <= now - generated)
    legend, = re.findall(r"The following are the vehicle categories:</p><p>(.*?)</p>", page, re.S)
    categories = {}
    for part in re.split(r"<br\s*/?>", legend):
        key, label = clean(part).split(" - ", 1)
        require(label and "\ufffd" not in label and key not in categories)
        categories[key] = label
    require(set(categories) == set("ABCDEFGV"))
    section, = re.findall(r"<h2>Where to book</h2>(.*?)<h2>Contact</h2>", page, re.S)
    require(not re.search("unavailable|unable to load|under maintenance", clean(section), re.I))
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", section, flags=re.S)
    require([clean(h) for h in parts[1::2]] == list(AREAS) and page.count("<table") == len(AREAS))
    rows = []
    for area, fragment in zip(AREAS, parts[2::2]):
        table, = re.findall(r"<table\b[^>]*>(.*?)</table>", fragment, re.S)
        rows.extend(entries(area, table))
    return edited.date().isoformat(), generated.isoformat(), categories, rows


def fold(text):
    return plain(text.replace(".", ""))


def area_name(text):
    term = re.sub(r"\s*/\s*", "/", plain(text))
    for area in AREAS:
        if term == plain(area) or term in plain(area).split("/"):
            return plain(area)
    raise Invalid("unknown directory area")


def lookup(args):
    if args.search is not None and not fold(args.search):
        raise Invalid("supply a nonblank search")
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
                                         expect_json=False)
    target = urlsplit(final)
    require(target.scheme == "https" and target.hostname == HOST and target.port in (None, 443)
            and target.path.rstrip("/") == urlsplit(URL).path and not target.query)
    page = body.decode("utf-8")
    now = datetime.now(timezone.utc)
    modified, generated, categories, rows = parse(page, now)
    warnings = [r["error"] for r in rows if "error" in r]
    skipped = len(warnings)
    valid = [r for r in rows if "error" not in r]
    for row in valid:
        for field in ("phone", "location"):
            if not row[field]:
                warnings.append(f"{row['area']} ({row['business']}): {field} unknown")
    empty = [area for area in AREAS if not any(r["area"] == area for r in rows)]
    selected = [r for r in valid if (not args.area or args.area == plain(r["area"]))
                and (not args.category or args.category in r["categories"])
                and (not args.search or any(fold(args.search) in fold(r[k])
                                            for k in ("business", "location")))]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
    meta.update(page_generated=generated, categories=categories, total=len(rows), returned=len(selected),
                paging_complete=True, listing_dates=None, warning=WARNING)
    if empty:
        meta["warning"] += " No inspectors listed for " + ", ".join(empty) + ". Coverage unknown."
    if args.area and "/" in args.area:
        meta["warning"] += " Combined area table. Check each address for the suburb."
    if now - datetime.fromisoformat(generated) > timedelta(days=1):
        meta["warning"] += " Page generated over a day ago."
    if selected:
        result = result_envelope(selected, meta)
    elif (any(not args.area or plain(area) == args.area for area in empty)
          or any((not args.area or plain(r["area"]) == args.area)
                 and ("error" in r or (args.search and not r["location"]
                                       and (not args.category or args.category in r["categories"]))) for r in rows)):
        result = error_envelope(6, "Cannot verify matches in incomplete directory tables", meta)
    else:
        result = error_envelope(2, "no listed matches, coverage unknown", meta)
    if warnings or empty:
        meta.update(partial=True, skipped=skipped)
    if warnings:
        result["warnings"] = warnings
    return result


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| page modified", m["latest_data"], "| generated", m["page_generated"],
          "| retrieved", m["retrieved_at"])
    print(m["warning"])
    print(" | ".join(f"{key} - {label}" for key, label in m["categories"].items()))
    print(m["returned"], "matches of", m["total"], "listings | all areas read")
    if m.get("skipped"):
        print("Skipped", m["skipped"], "listings")
    for warning in data.get("warnings", []):
        print(warning)
    for r in data["results"]:
        print(r["area"], r["business"], r["category_text"], r["location"] or "unknown location", r["phone"] or "unknown phone", sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", type=area_name, choices=[plain(a) for a in AREAS],
                        help="Directory heading or either name in a combined heading")
    parser.add_argument("--category", type=str.upper, choices=list("ABCDEFGV"))
    parser.add_argument("--search")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify directory structure or dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if data["meta"].get("skipped"):
            print("Skipped", data["meta"]["skipped"], "listings", file=sys.stderr)
        for warning in data.get("warnings", []):
            print(warning, file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
