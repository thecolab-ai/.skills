#!/usr/bin/env python3
"""Read the Aramex Australia depot directory and ordinary trading hours."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Aramex Australia"
ROOT = "https://www.aramex.com.au"
URL = ROOT + "/contact-us/aramex-depot/"
ZONES = dict(ACT="Australia/Sydney", NSW="Australia/Sydney", QLD="Australia/Brisbane",
             SA="Australia/Adelaide", TAS="Australia/Hobart", VIC="Australia/Melbourne", WA="Australia/Perth")
CONTACT_NAMES = {
    ("Capricorn Coast", "QLD", ROOT + "/capricorn-coast/"): "Rockhampton depot",
    ("Dandenong", "VIC", ROOT + "/dandenong/"): "Dandenong - Sub depot",
    ("Ballarat", "VIC", ROOT + "/ballarat/"): "Ballarat - Sub depot",
}
NOTE = ("Regular hours in local depot time only. Update date, unlisted days, seasonal exceptions, "
        "live opening and customer collection access unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.aramex.com.au"}, timeout=14, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def fetch(url):
    page = fetch_text(url)
    if "</html>" not in page or "\ufffd" in page or re.search(
            r"""\bhref\s*=\s*["']?[^"'<>#\s]*(?:\?|&(?:amp;)?)page=\d+|"""
            r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])""", page, re.I):
        raise ValueError("Incomplete or paged depot document")
    return re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)


def links(section):
    items = re.findall(r"<li>(.*?)</li>", section, re.S)
    if (re.sub(r"<li>.*?</li>", "", section, flags=re.S).strip()
            or len(items) != section.count("<li") or len(items) != section.count("</li>")):
        raise ValueError("Missing or changed depot link")
    for item in items:
        match = re.fullmatch(r'\s*<a href="(/[a-z-]+/)">([^<>]+)</a>\s*', item)
        if match and re.fullmatch("[a-z ]+", plain(match[2])):
            yield match[1], clean(match[2])
        else:
            yield "", item.strip()


def directory(page):
    _, block = page.split("<h4>Your local Aramex depot</h4>")
    parts = re.split(r'<h4 class="panel-title">\s*([^<>]+)</h4>', block.split('<div id="map"')[0])
    if parts[1::2] != list(ZONES):
        raise ValueError("Changed state directory")
    rows = []
    entries = []
    skipped = []
    empty = []
    for state, section in zip(parts[1::2], parts[2::2], strict=True):
        if 'class="depotAccorList list-arrow-p"' in section:
            listing, = re.findall(r'<ul class="depotAccorList list-arrow-p">(.*?)</ul>', section, re.S)
            if not listing.strip() and re.search(r"<li\b|<a\b|unavailable|unable to load", section, re.I):
                raise ValueError("Inconsistent empty depot panel")
            if section.count("<li") != listing.count("<li"):
                raise ValueError("Unexpected depot links outside list")
            section = listing
        listing = list(links(section))
        if not listing:
            empty.append(state)
        for path, name in listing:
            entries.append((path, name))
            if not path:
                skipped.append(f"{state} entry {len(entries)} ({clean(name)[:80] or 'missing name'})")
                continue
            rows.append(dict(depot=name, state=state, url=ROOT + path))
    footer, = re.findall(r'<ul class="footerDepots">(.*?)</ul>', page, re.S)
    if (sorted(entries) != sorted(links(footer)) or len({r["url"] for r in rows}) != len(rows)
            or len({plain(r["depot"]) for r in rows}) != len(rows)):
        raise ValueError("Depot directory and footer disagree or duplicate entries")
    if entries and not rows:
        raise ValueError("No readable depot links")
    return rows, skipped, empty


def contact_name(depot):
    key = (depot["depot"], depot["state"], depot["url"])
    return CONTACT_NAMES.get(key, depot["depot"] + " depot")


def matches(depot, query):
    name = plain(depot["depot"])
    label = plain(contact_name(depot))
    return query in (name, name + " depot", label, label.removesuffix(" depot"))


def detail(page, depot, skipped):
    contact, = re.findall(r'<div class="contactAddress">(.*?)</div>', page, re.S)
    (label, street), = re.findall(r"<h5>(.*?)</h5>\s*<h4>(.*?)</h4>", contact, re.S)
    phone_label = '<span class="phoneEmail">p:</span>'
    phone = None
    if contact.count(phone_label) == 1 and len(re.findall(r"""\bhref\s*=\s*["']?tel:""", contact, re.I)) == 1:
        match = re.search(phone_label + r'\s*<a href="tel:[^"]+">([0-9 ()+-]+)</a>', contact)
        if match and re.search(r"[0-9]", match[1]):
            phone = clean(match[1])
    address = clean(street)
    key = (depot["depot"], depot["state"], depot["url"])
    if (plain(label) != plain(contact_name(depot))
            or not re.fullmatch(r".+, .+, " + depot["state"] + r" [0-9]{4}", address)):
        raise ValueError("Missing address or mismatched depot or state")
    _, section = page.split('id="panelTradingHours"')
    table, = re.findall(r"<table>(.*?)</table>", section, re.S)
    records = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(records) != table.count("<tr") or len(records) != table.count("</tr>"):
        raise ValueError("Broken trading hours table")
    hours = []
    for pos, row in enumerate(records, 1):
        if not clean(row) and not re.search(r"<a\b|<img\b", row):
            continue
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if (key == ("Maryborough", "QLD", ROOT + "/maryborough/") and len(cells) == 1
                and row.count("<td") == 1):
            lines = [clean(part) for part in re.split(r"<br\s*/?>", row)]
            if len(lines) != 2 or [v.partition(":")[0] for v in lines] != ["Mon to Fri", "Public holidays"]:
                raise ValueError("Changed Maryborough timetable")
            for line in lines:
                days, _, value = line.partition(":")
                if not value.strip():
                    raise ValueError("Missing Maryborough hours")
                hours.append(dict(days=days, hours=value.strip()))
            continue
        if len(cells) != 2 or not all(cells) or row.count("<td") != 2:
            skipped.append(f"{depot['depot']} hours row {pos} ({clean(row)[:80] or 'missing hours'})")
            continue
        hours.append(dict(days=cells[0], hours=cells[1]))
    if (not hours or not any("Mon" in h["days"] and re.search(r"\d", h["hours"]) for h in hours)
            or not any(h["days"] == "Public holidays" for h in hours)):
        raise ValueError("Incomplete weekday or holiday information")
    return dict(depot, contact_label=clean(label), address=address, trading_hours=hours,
                phone=phone, zone=ZONES[depot["state"]])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("depot", nargs="?", help="depot name or contact label, omit for the directory")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    query = plain(args.depot)
    if args.depot is not None and not query:
        raise Invalid("Supply a depot name or omit it to list names")
    rows, skipped, empty = directory(fetch(URL))
    count = len(rows) + len(skipped)
    skipped_hours = []
    source = URL
    if args.depot and rows:
        found = [r for r in rows if matches(r, query)]
        if not found:
            if skipped:
                raise ValueError(f"Cannot verify a match. Skipped {len(skipped)} depot links: " + ", ".join(skipped))
            raise Invalid("Unknown depot. Omit name to list available depots.")
        source = found[0]["url"] if len(found) == 1 else URL
        rows = [detail(fetch(row["url"]), row, skipped_hours) for row in found]
    meta = provenance(source, OWNER)
    meta.update(total=len(rows), returned=len(rows), directory_count=count, directory_url=URL,
                paging_complete=True, updated=None, warning=NOTE)
    for items, label in ((skipped, "depot links"), (skipped_hours, "trading hours rows")):
        if items:
            meta["warning"] += f" Skipped {len(items)} {label}: " + ", ".join(items) + "."
    if empty:
        meta["warning"] += " No depots listed in " + ", ".join(empty) + ". Service coverage unknown."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = run(argv)
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Aramex depot information: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} of {meta['directory_count']} depots. {meta['warning']}")
        for row in data["results"]:
            print(row["state"], row["depot"], row["url"], sep=" | ")
            if "address" in row:
                print(row["contact_label"], row["address"], row["zone"], sep=" | ")
                if row["phone"]:
                    print("Phone", row["phone"])
                for h in row["trading_hours"]:
                    print(h["days"], h["hours"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
