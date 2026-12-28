#!/usr/bin/env python3
"""Read Nando's Australia restaurant links or a single posted timetable."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.nandos.com.au"
ROOT = "https://" + HOST
BASE = ROOT + "/restaurants/"
STATES = "act nsw nt qld sa tas vic wa".split()
SITEMAP_SCHEMA = "www.sitemaps.org/schemas/sitemap/0.9"  # XML namespace only
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split() + ["Public holidays"]
NOTICE = ("Branch local time. No effective dates. Weekday rows may include temporary changes. "
          "Hours for a specific holiday and live opening status are unknown.")
OWNER = "Nando's Australia"
TERMS = "© Copyright Nando's 2026. Personal non-commercial use only."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def valid_id(key):
    return re.fullmatch(r"[a-z]{2,3}/[a-z0-9-]+", key) and key.split("/")[0] in STATES


def matches(branch, term):
    name = plain(branch)
    if term in name or term.replace(" ", "") == name.replace(" ", ""):
        return True
    # Some street branches put the number last in the sitemap.
    address = re.fullmatch(r"([0-9]+(?: [0-9]+)?) (.+)", term)
    return address is not None and name == f"{address[2]} {address[1]}"


def listing(page, state, match):
    root = ET.fromstring(page)
    namespace, end, tag = root.tag.partition("}")
    if tag != "urlset" or namespace.removeprefix("{http://") != SITEMAP_SCHEMA:
        raise ValueError("Expected a single sitemap")
    ns = namespace + end
    candidates = {}
    skipped = []
    for pos, entry in enumerate(root, 1):
        locs = entry.findall(ns + "loc")
        if entry.tag != ns + "url" or len(locs) != 1 or not locs[0].text:
            skipped.append(f"Sitemap position {pos} (unreadable URL)")
            continue
        loc = locs[0].text
        if loc.startswith(BASE) and loc[len(BASE):] in STATES:
            continue
        if not loc.startswith(BASE):
            continue
        key = loc[len(BASE):]
        candidates.setdefault(key, []).append(entry)
    represented = {key.partition("/")[0] for key in candidates}
    if not set(STATES).issubset(represented) and not skipped:
        raise ValueError("Incomplete state coverage in sitemap")
    # Date only. Allow the latest local calendar day in mainland Australia.
    today = datetime.now(timezone(timedelta(hours=11))).date()
    total = len(candidates) + len(skipped)
    rows = []
    for key, entries in candidates.items():
        if not valid_id(key) or len(entries) != 1:
            skipped.append(f"{key} (invalid or repeated identifier)")
            continue
        dates = entries[0].findall(ns + "lastmod")
        try:
            modified = date.fromisoformat(dates[0].text or "") if len(dates) == 1 else None
        except ValueError:
            modified = None
        if not modified or modified > today:
            skipped.append(f"{key} (missing, invalid or future date)")
            continue
        if (not state or key.startswith(state + "/")) and matches(key.split("/")[1], match):
            rows.append(dict(branch=key, url=BASE + key, sitemap_modified=modified.isoformat()))
    if not total or len(skipped) == total:
        raise ValueError("No verifiable restaurant links")
    return rows, total, skipped


def listed_facilities(page):
    # Only the ticked labels between the two visible section headings.
    sections = re.findall(r">Facilities</p>(.*?)<th\b[^>]*>Opening Hours</th>", page, re.S)
    if len(sections) != 1:
        return None
    labels = re.findall(r'<svg\b[^>]*\saria-label="tick"[^>]*>(?:(?!</svg>).)*</svg>\s*</div>\s*<p\b[^>]*>([^<]+)</p>',
                        sections[0], re.S)
    decoded = (unescape(label).strip() for label in labels)
    return [label for label in decoded if label and label.isprintable()] or None


def restaurant(page, url):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete page")
    records = [json.loads(data) for data in re.findall(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)]
    item, = [r for r in records if isinstance(r, dict) and r.get("@type") == "Restaurant"]
    addr = item["address"]
    state = url[len(BASE):].split("/")[0].upper()
    postcode = addr["postalCode"]
    if state == "NT" and re.fullmatch("8[0-9]{2}", postcode):
        postcode = "0" + postcode
    if (item["url"] != url or addr["addressRegion"] != state or addr["addressCountry"] != "AUSTRALIA"
            or not re.fullmatch("[0-9]{4}", postcode)):
        raise ValueError("Restaurant address or URL mismatch")
    fields = [item["name"], addr["streetAddress"], addr["addressLocality"]]
    if isinstance(fields[1], str):
        fields[1] = unescape(fields[1])
    if not all(isinstance(s, str) and s.strip() and s.isprintable() for s in fields):
        raise ValueError("Missing restaurant name or address")
    hours = {}
    for row in item["openingHoursSpecification"]:
        day, start, end = row["dayOfWeek"], row["opens"], row["closes"]
        if (row["@type"] != "OpeningHoursSpecification" or day in hours
                or "validFrom" in row or "validThrough" in row):
            raise ValueError("Ambiguous opening hours")
        if (start, end) != ("Closed", "Closed") and not all(
                re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in (start, end)):
            raise ValueError("Unknown time or closure")
        hours[day] = dict(opens=start, closes=end)
    if set(hours) != set(DAYS) or item.get("specialOpeningHoursSpecification"):
        raise ValueError("Incomplete schedule or separate exceptions")
    phone = item.get("telephone")
    if (not isinstance(phone, str) or not re.fullmatch(r"\+?[0-9][0-9 ()-]{6,20}[0-9]", phone)
            or not 8 <= sum(c.isdigit() for c in phone) <= 15):
        phone = None
    return dict(name=fields[0], street=fields[1], locality=fields[2], state=state,
                postcode=postcode, hours=hours, telephone=phone, facilities=listed_facilities(page))


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=2000000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return raw.decode("utf-8-sig")


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    index = sub.add_parser("list", allow_abbrev=False)
    index.add_argument("--state", choices=STATES, type=str.lower)
    index.add_argument("--match", help="part of branch URL, spaces or hyphens")
    detail = sub.add_parser("hours", allow_abbrev=False)
    detail.add_argument("branch", help="state/branch from list")
    for p in (index, detail):
        p.add_argument("--json", action="store_true")
    url = BASE.rstrip("/")
    try:
        args = parser.parse_args(argv)
        if args.action == "list":
            match = re.sub(r"^nandos(?: |$)", "", plain(args.match))
            if args.match is not None and not match:
                raise Invalid("Enter part of the branch name")
            url = ROOT + "/sitemap.xml"
        else:
            if not valid_id(args.branch):
                raise Invalid("Use the state/branch identifier from list")
            url = BASE + args.branch
        page = fetch(url)
        if args.action == "list":
            rows, total, skipped = listing(page, args.state, match)
            note = "Sitemap links only. Modification dates do not confirm branch operation or hours. Freshness unknown."
        else:
            rows, total, note = [restaurant(page, url)], 1, NOTICE
        meta = provenance(url, OWNER, licence=TERMS)
        meta.update(effective_date=None, total=total, returned=len(rows), paging_complete=True, warning=note)
        if args.action == "list":
            meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
            if not rows:
                message = "No matching verified restaurant URL"
                if skipped:
                    message += ". Search incomplete because some sitemap entries were skipped"
                return error_envelope(6 if skipped else 2, message, meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if exc.status == 404 and not exc.limited:
            code = 2 if args.action == "hours" else 6
        return error_envelope(code, f"Restaurant data unavailable: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify restaurant data: {exc}", provenance(url, OWNER))


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"].get("skipped", []), file=sys.stderr)
    else:
        meta = data["meta"]
        print(TERMS, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], meta["warning"])
        if meta.get("partial"):
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            if "branch" in row:
                print(row["branch"], row["url"], "sitemap modified", row["sitemap_modified"])
            else:
                print(row["name"], row["street"], row["locality"], row["state"], row["postcode"])
                if row["telephone"]:
                    print("Listed phone", row["telephone"])
                if row["facilities"]:
                    print("Listed facilities", ", ".join(row["facilities"]))
                for day, hours in row["hours"].items():
                    print(day, "Closed" if hours["opens"] == "Closed" else hours["opens"] + " – " + hours["closes"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
