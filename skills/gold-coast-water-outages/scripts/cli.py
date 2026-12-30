#!/usr/bin/env python3
"""Read the City of Gold Coast's water and sewerage alert listing."""
import unicodedata
import html
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

HOST = "www.goldcoast.qld.gov.au"
URL = (f"https://{HOST}/Services/Emergencies-disasters-outages/City-alerts"
       "?dlv_GC%20CL%20Public%20Alerts%20Listing=(dd_Content%20Type="
       "GC%20Alert%20Water%2C%20Sewerage%20and%20Recycled%20Water)")
TERMS = ("© Copyright, Council of the City of Gold Coast (Council) unless stated otherwise. "
         "Personal or educational information only. No commercial use. "
         f"https://{HOST}/Terms-of-Use")
AEST = timezone(timedelta(hours=10))
FIELDS = {"Street/s affected:": "streets", "Street number:": "street_number",
          "Suburb/s:": "suburbs", "Cause/Reason:": "reason",
          "Reference:": "reference", "Additional message:": "message"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, body, label):
    matches = re.findall(pattern, body, re.S)
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Expected one {label} in City alerts")
    return matches[0]


def parse_alert(article, now):
    if "\ufffd" in unescape(article):
        raise ValueError("Unreadable interruption details")
    if re.search(r"<(?:del|strike|s)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|"
                 r"<[^>]*\shidden(?=[\s=/>])", article, re.I):
        raise ValueError("Hidden or deleted interruption details")
    row = {"title": clean(single(r'<h2 class="list-item-title">(.*?)</h2>', article, "title")),
           "type": clean(single(r"<h3>(.*?)</h3>", article, "interruption type"))}
    dates, row["listed_window"] = single(
        r'<li class="multi-date-item"([^>]*)>(.*?)</li>', article, "time window")
    row["listed_window"] = clean(row["listed_window"])
    stamps = []
    for end in ("start", "end"):
        parts = [int(single(rf"""data-{end}-{key}=['"](\d+)['"]""", dates, key))
                 for key in ("year", "month", "day", "hour", "mins")]
        stamps.append(datetime(*parts, tzinfo=AEST))
        row[end] = stamps[-1].isoformat(timespec="minutes")
    if stamps[0] >= stamps[1]:
        raise ValueError("Invalid interruption window")
    displayed = re.split(r" (?:to|-) ", row["listed_window"])
    if len(displayed) != 2:
        raise ValueError("Unrecognised displayed interruption window")
    # An end time without a date belongs to the displayed start day.
    if re.fullmatch(r"\d{1,2}:\d\d [AP]M", displayed[1], re.I):
        displayed[1] = displayed[0].rsplit(" ", 2)[0] + " " + displayed[1]
    for label, stamp in zip(displayed, stamps):
        visible = datetime.strptime(label, "%A %d %B %Y %I:%M %p").replace(tzinfo=AEST)
        if visible != stamp or label.split()[0].casefold() != stamp.strftime("%A").casefold():
            raise ValueError("Displayed interruption window disagrees with date attributes")
    row["window_ended"] = stamps[1] <= now

    fields = re.findall(r"<strong>(.*?)</strong>(.*?)</div>", article, re.S)
    if len(fields) != article.count("<strong"):
        raise ValueError("Incomplete interruption details")
    details = []
    for label, value in fields:
        if clean(label) in ("Customers affected:", "Recycled water zones:"):
            details.append(clean(label) + " " + clean(value))
            continue
        key = FIELDS.get(clean(label))
        if not key or key in row:
            raise ValueError("Unrecognised or repeated interruption field")
        if key == "suburbs":
            row[key] = [clean(s) for s in re.findall(r"<li>(.*?)</li>", value, re.S)]
            if len(row[key]) != value.count("<li") or not all(row[key]):
                raise ValueError("Incomplete suburb list")
        else:
            row[key] = clean(value)
    if details:
        row["message"] = " | ".join(details + ([row["message"]] if row.get("message") else []))
    if not all(row.get(k) for k in ("title", "type", "listed_window", "streets", "suburbs", "reference")):
        raise ValueError("Incomplete interruption notice")
    # Keep only the council's coordinate link. A pin does not describe the affected area.
    links = re.findall(r'<a href="([^"]+)"[^>]*>Show on map</a>', article)
    if len(links) == 1 and re.fullmatch(
            r"https://maps\.google\.com/\?q=-2[78]\.[0-9]+, ?15[23]\.[0-9]+", links[0]):
        row["map_url"] = links[0].replace(" ", "%20")
    return row


def parse_page(html, page, now):
    if "</html>" not in html or "\ufffd" in re.sub(r"<article>.*?</article>", "", html, flags=re.S):
        raise ValueError("Incomplete or unreadable City alerts page")
    html = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
    # A keyword miss has the same category and reset notice as an empty listing.
    boxes = re.findall(r"""<span class=['"]sc-search-box['"]>\s*(<input\b[^>]*>)\s*</span>""", html, re.I)
    values = re.findall(r"""\svalue\s*=\s*("[^"]*"|'[^']*'|[^\s>]*)""", " ".join(boxes), re.I)
    if len(boxes) > 1 or values not in ([], ['""'], ["''"]):
        raise ValueError("Unexpected keyword filter. Supply status unknown")
    control = single(r'<span id="ContentTypeFilterInput"[^>]*>\s*(<input\b[^>]*>)', html, "category filter")
    category = single(r'\svalue="([^"]+)"', control, "category")
    if category != "GC Alert Water, Sewerage and Recycled Water":
        raise ValueError("Unexpected alert category. Supply status unknown")
    if 'class="no-item-text"' in html:
        notice = single(r'<p class="no-item-text">(.*?)</p>', html, "empty notice")
        if (page != 1 or not boxes
                or "<title>City alerts | City of Gold Coast</title>" not in html
                or clean(notice) != "No results found. Please try searching again. View all"
                or 'class="tealButton resetSearch"' not in notice
                or re.search(r"""listing-results|Result\(s\) found|list-item-container|alerts-list-container|<article\b|"""
                             r"""pagination|rel=['"]next|unable to load|unavailable""", html, re.I)):
            raise ValueError("Cannot verify empty water alerts. Supply status unknown")
        return 0, 1, [], []
    total = int(single(r'<div class="listing-results">\s*(\d+) Result\(s\) found\.', html, "total"))
    listing = html.split('<div class="listing-results">', 1)[1]
    pages = re.findall(r"seamless-pagination-count-(\d+)", listing)
    count = int(pages[0]) if pages else 1
    if not 1 <= page <= count <= 10 or len(pages) > 1:
        raise ValueError("Unexpected pagination or more than ten pages")
    if count > 1:
        pager = listing.split('class="seamless-pagination-data"', 1)[-1].split("</select>", 1)[0]
        if int(single(r'<option selected="selected" value="(\d+)">', pager, "page number")) != page:
            raise ValueError("Wrong page returned")
    articles = re.findall(r'<div class="list-item-container alert water-and-sewerage '
                          r'water-sewerage-and-recycled-water">.*?<article>(.*?)</article>', listing, re.S)
    if (not articles or len(articles) != listing.count('class="list-item-container alert')
            or len(articles) != listing.count("<article>") or len(articles) != listing.count("</article>")):
        raise ValueError("Missing or unexpected water alerts. Supply status unknown")
    rows, skipped = [], []
    for pos, article in enumerate(articles, 1):
        try:
            rows.append(parse_alert(article, now))
        except (ValueError, OverflowError) as exc:
            title = re.search(r'<h2 class="list-item-title">(.*?)</h2>', article, re.S)
            skipped.append(dict(page=page, position=pos, title=clean(title[1]) if title else None, reason=str(exc)))
    return total, count, rows, skipped


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, timeout=10, max_bytes=2_000_000, allowed_hosts={HOST}, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True, strict_parsing=True)
    actual = parse_qs(landed.query, keep_blank_values=True, strict_parsing=True)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or expected != actual):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def lookup(suburb, street=None, reference=None):
    rows, skipped = [], []
    seen = set()
    now = datetime.now(AEST)
    page = 1
    while True:
        url = URL if page == 1 else f"{URL}(pageindex={page})"
        html = fetch_page(url)
        size, pages, items, bad = parse_page(html, page, now)
        skipped.extend(bad)
        if page == 1:
            total, last = size, pages
        if (total, last) != (size, pages):
            raise ValueError("Alert totals changed during paging")
        for item in items:
            identity = json.dumps({k: v for k, v in item.items() if k != "map_url"}, sort_keys=True)
            if identity in seen:
                raise ValueError("Repeated alert across listing. Try again")
            seen.add(identity)
            rows.append(item)
        if page == last:
            break
        page += 1
    if len(rows) + len(skipped) != total:
        raise ValueError("Incomplete alert listing")
    rows = [r for r in rows
            if (not suburb or plain(suburb) in map(plain, r["suburbs"]))
            and (not street or plain(street) in plain(r["streets"]))
            and (not reference or plain(reference) == plain(r["reference"]))]
    meta = metadata()
    meta.update(total=total, matched=len(rows), pages=page, paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                freshness="Unknown. No feed timestamp. Windows can include exclusions.")
    if total and not rows:
        return error_envelope(6 if skipped else 2, "No matching readable alert. Supply status unknown.", meta)
    if not total:
        meta["freshness"] += " None listed. Supply status unknown."
    return result_envelope(rows, meta)


def metadata():
    return provenance(URL, "City of Gold Coast", licence=TERMS)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="Exact suburb in the listing, ignoring case")
    parser.add_argument("--street", help="Part of the affected street text")
    parser.add_argument("--reference", help="Exact job reference")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    try:
        args = parser.parse_args(argv)
        if any(v is not None and not plain(v) for v in (args.suburb, args.street, args.reference)):
            raise InvalidInput("Supply nonblank filters")
        return lookup(args.suburb, args.street, args.reference)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", metadata(),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), metadata())


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if meta.get("partial"):
        print("Partial listing. Skipped", meta["skipped_count"], meta["skipped"],
              file=sys.stderr if "error" in data else sys.stdout)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['matched']} of {meta['total']} alerts across {meta['pages']} pages")
        print("Freshness", meta["freshness"])
        for row in data["results"]:
            print(f"\n{row['title']} | {row['type']} | Ref {row['reference']}")
            print(row["listed_window"], "AEST", "(window ended)" if row["window_ended"] else "")
            print(row.get("street_number", ""), row["streets"], "—", ", ".join(row["suburbs"]))
            if "map_url" in row:
                print("Council map pin", row["map_url"])
            for key in ("reason", "message"):
                if key in row:
                    print(row[key])
        print("\nRetrieved", meta["retrieved_at"], meta["source_url"])
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
