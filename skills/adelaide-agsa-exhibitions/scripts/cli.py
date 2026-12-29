#!/usr/bin/env python3
"""Read Art Gallery of South Australia exhibition listings by section."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.agsa.sa.gov.au"
ROOT = "https://" + HOST
URL = ROOT + "/whats-on/exhibitions/"
OWNER = "Art Gallery of South Australia"
SECTIONS = ("current", "upcoming", "touring", "past")
NOTE = ("AGSA sections as published, update date unknown. Adelaide dates are local "
        "(Australia/Adelaide), tours use local venue dates. Entry and opening are not confirmed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def title_key(text):
    return re.sub(r"\band\b", "&", " ".join(plain(text).replace("&", " & ").split()))


def field(block, pattern):
    value, = re.findall(pattern, block, flags=re.S)
    if not clean(value):
        raise ValueError("Empty field")
    return clean(value)


def listing(block):
    path = field(block, r'class="page-promo__link" href="(/whats-on/[^"?# ]+/)"')
    title = field(block, r'class="page-promo__title js-no-widows">(.*?)</h4>')
    kind = field(block, r'class="page-promo__pre-title">(.*?)</div>')
    dates = field(block, r'class="page-promo__data human-date">(.*?)</div>')
    labels = {}
    for key, text in re.findall(r'class="page-promo__data ([^"]+)">(.*?)</div>', block, re.S):
        if key == "human-date":
            continue
        if key not in ("cost", "location") or key in labels or not clean(text):
            raise ValueError("Unexpected entry or location")
        labels[key] = clean(text)
    if not labels:
        raise ValueError("No entry or location label")
    return dict(title=title, kind=kind, dates=dates, entry=labels.get("cost"),
                location=labels.get("location"), url=ROOT + path)


def check_date(dates, section, today):
    if section == "past" or dates.lower().endswith("ongoing"):
        return
    end = re.search(r"(\d{1,2} [A-Za-z]+ \d{4})$", dates)
    if end:
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                last = datetime.strptime(end[1], fmt).date()
                break
            except ValueError:
                continue
        else:
            raise ValueError("Invalid end date")
        if last < today:
            raise ValueError("Listed end date has passed")
    elif re.search(r"\d{4}$", dates) and int(dates[-4:]) < today.year:
        raise ValueError("Listed end year has passed")
    elif not re.search(r"\d{4}$", dates):
        raise ValueError("Unrecognised date label")


def parse(page, section, today):
    page = visible_html(page)
    if (f'<link rel="canonical" href="{URL}"' not in page or "</html>" not in page or "\ufffd" in page
            or re.search(r"""\srel\s*=\s*['"]?next\b|class="pagination|>\s*Load more""", page, re.I)):
        raise ValueError("Wrong, incomplete or paged listing")
    groups = re.findall(r'<h[23] class="[^"]+">(\w+) exhibitions</h[23]>\s*'
                        r'<ul class="exhibitions-list [^"]+">(.*?)</ul>', page, re.S)
    if ([key.lower() for key, block in groups] != list(SECTIONS)
            or len(groups) != page.count('<ul class="exhibitions-list ')):
        raise ValueError("Changed exhibition sections")
    links = {}
    selected = None
    for key, block in groups:
        key = key.lower()
        for path in re.findall(r'class="page-promo__link" href="([^"]+)"', block):
            links.setdefault(ROOT + clean(path), []).append(key)
        if key == section:
            selected = block
    cards = re.findall(r'<li\b[^>]*>.*?</li>', selected, re.S)
    if (len(cards) != selected.count("<li") or len(cards) != selected.count("</li>")
            or selected.count('class="page-promo"') != sum(card.count('class="page-promo"') for card in cards)):
        raise ValueError("Changed exhibition list layout")
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            if not card.startswith('<li class="exhibitions-list__item') or card.count('class="page-promo"') != 1:
                raise ValueError("Unrecognised exhibition card")
            row = listing(card)
            check_date(row["dates"], section, today)
            if links[row["url"]].count(section) != 1:
                raise ValueError("Repeated link in section")
            row["also_listed"] = [s for s in SECTIONS if s != section and s in links[row["url"]]]
            rows.append(row)
        except ValueError as exc:
            titles = re.findall(r'<h4[^>]*>(.*?)</h4>', card, re.S)
            skipped.append(dict(card=pos, title=clean(titles[0]) if titles else None, reason=str(exc)))
    if not cards:
        raise ValueError("Unrecognised empty list")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--title", help="part of an exhibition or display title")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="© " + OWNER)
    try:
        args = parser.parse_args(argv)
        term = plain(args.title or "")
        if args.title is not None and not term:
            raise Invalid("Enter a nonblank title")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, expect_json=False)
        if final.removesuffix("/") != URL.removesuffix("/"):
            raise ValueError(f"Unexpected redirect from {URL}")
        page = raw.decode("utf-8", "replace")
        today = datetime.now(ZoneInfo("Australia/Adelaide")).date()
        rows, skipped = parse(page, args.section, today)
        key = title_key(args.title)
        selected = [r for r in rows if term in plain(r["title"]) or key in title_key(r["title"])]
        meta = provenance(URL, OWNER, licence="© " + OWNER)
        meta.update(section=args.section, total=len(rows) + len(skipped), returned=len(selected),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, note=NOTE)
        if not selected:
            if skipped:
                raise ValueError("No verified matches. Check skipped cards")
            raise Invalid("No matching listing in this section")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Exhibitions unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify listings. {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], m.get("skipped") or "", file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["section"], "listings.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["title"], row["kind"], row["dates"], row["entry"] or "Entry unknown",
                  row["location"] or "Location unspecified", row["url"], sep=" | ")
            if row["also_listed"]:
                print("Also listed under", ", ".join(row["also_listed"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
