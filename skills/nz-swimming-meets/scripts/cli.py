#!/usr/bin/env python3
"""Find meets on Swimming New Zealand's national competition calendar."""
import argparse
from collections import Counter
from datetime import date
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "www.swimmingnz.org"
URL = "https://" + HOST + "/events-calendar"
OWNER = "Swimming New Zealand"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
NOTE = "Inclusive Pacific/Auckland dates. Includes past meets. Update time and current event status unknown."


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=2500000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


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


def clean(raw):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", raw)).split())


def interval(label):
    match = re.fullmatch(r"(?:(\d{1,2})(?: ([A-Z]{3}))? [-–] )?(\d{1,2}) ([A-Z]{3}) (\d{4})", label)
    if not match:
        raise ValueError
    first, month, last, end_month, year = match.groups()
    start = date(int(year), MONTHS.index(month or end_month) + 1, int(first or last))
    end = date(int(year), MONTHS.index(end_month) + 1, int(last))
    if end < start:
        raise ValueError
    return start.isoformat(), end.isoformat()


def meet(block):
    if re.search(r'<(?:s|strike|del|template)\b|line-through|display:\s*none|\shidden\b', block, re.I):
        raise ValueError
    fields = re.findall(r"<h3\b[^>]*>(.*?)</h3>", block, re.S)
    if block.count("<h3") != 3 or block.count("</h3>") != 3:
        raise ValueError
    label, title, venue = map(clean, fields)
    start, end = interval(label)
    if not title.startswith(start[:4] + " ") or not venue or "\ufffd" in title + venue:
        raise ValueError
    link, = re.findall(r'<a\b[^>]*>', block)
    url, = re.findall(r'\shref="([^"]+)"', link)
    if not re.fullmatch(r"https://www\.(?:swimmingnz\.org/[\w-]+/?|freshwaterswimfest\.com/)", url):
        raise ValueError
    return dict(name=title, venue=venue, published_dates=label, start_date=start, end_date=end, url=url)


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (not page.rstrip().endswith("</html>") or f'rel="canonical" href="{URL}"' not in page
            or 'National Competition Calendar' not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|>\s*(?:Load more|Show more|Next)\s*<""", page, re.I)):
        raise ValueError
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    sections = re.findall(r"<section\b[^>]*>.*?</section>", main, re.S)
    lists = [section for section in sections if 'role="list"' in section]
    if not lists or len(lists) != main.count('role="list"'):
        raise ValueError
    cards, blank = [], []
    for position, section in enumerate(lists, 1):
        parts = re.split(r'<div\b(?=[^>]*\brole="listitem")', section)
        if len(parts) == 1:
            visible = re.sub(r"<!--.*?-->", "", section, flags=re.S)
            if (not re.search(r'<div\b[^>]*role="list"[^>]*>\s*</div>', visible)
                    or re.sub(r'</?(?:section|div)\b[^>]*>', '', visible).strip()):
                raise ValueError
            blank.append(str(position))
            continue
        if "<h3" in parts[0]:
            raise ValueError
        cards.extend("<div" + part for part in parts[1:])
    if len(cards) != main.count('role="listitem"') or sum(x.count("<h3") for x in cards) != main.count("<h3"):
        raise ValueError
    links = Counter(url for card in cards for url in re.findall(r'<a\b[^>]*\shref="([^"]+)"', card))
    rows, skipped = [], []
    for i, card in enumerate(cards, 1):
        try:
            row = meet(card)
            if links[row["url"]] != 1:
                raise ValueError
            rows.append(row)
        except ValueError:
            skipped.append(f"Calendar item {i}")
    if not rows and (cards or re.search(r"unavailable|unable to load|maintenance|<a\b", main, re.I)):
        raise ValueError
    return rows, skipped, blank


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of a competition or venue name")
    parser.add_argument("--date", help="one NZ calendar day YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search or "")
        if args.search is not None and not term:
            raise Invalid("Enter a competition or venue name")
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Enter a valid day YYYY-MM-DD")
        page = read_source(URL)
        rows, skipped, blank = parse(page)
        selected = [r for r in rows if (term in plain(r["name"]) or term in plain(r["venue"]))
                    and (not args.date or r["start_date"] <= args.date <= r["end_date"])]
        last = max((r["end_date"] for r in rows), default=None)
        past_only = last is not None and last < nztime.now().date().isoformat()
        meta = provenance(URL, OWNER, licence="Swimming New Zealand website terms sections 2.2–2.3")
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    latest_data=last, timezone="Pacific/Auckland", note=NOTE, past_only=past_only,
                    partial=bool((rows and blank) or skipped or past_only), skipped_count=len(skipped), skipped=skipped)
        if not rows:
            meta["note"] = "No meets listed. " + NOTE
        elif blank:
            meta["note"] += " Partial calendar. Dates unknown for section " + ", ".join(blank) + "."
        if rows and not selected:
            return error_envelope(6 if skipped or blank else 2, "No match in readable calendar items", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify the national competition calendar", provenance(URL, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], *m.get("skipped", []), m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], "latest listed end", m["latest_data"])
        print(m["returned"], "of", m["total"], "calendar items on one page.", m["note"])
        if m["past_only"]:
            print("Partial. Only past meets could be verified.")
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in doc["results"]:
            print(r["published_dates"], r["name"], "|", r["venue"], r["url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
