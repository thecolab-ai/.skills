#!/usr/bin/env python3
"""Read national championship and series date labels from Cycling New Zealand."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import nzfetch

HOST = "www.cyclingnewzealand.nz"
BASE = "https://" + HOST
URL = BASE + "/national-events-and-results/"
NOTE = ("NZ calendar labels (Pacific/Auckland). Page update date unknown. Dates may change or be past. "
        "Check linked events for details. Shared links can cover multiple championships.")


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=1500000, timeout=15)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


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


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def fold(s):
    term = re.sub(r"\band\b", "&", plain(s))
    term = re.sub(r"\bmountain ?bik(?:e|ing)\b", "mtb", term)
    term = re.sub(r"\bcyclo cross\b", "cyclocross", term)
    return re.sub(r"\bnz\b", "new zealand", term)


def field(card, name):
    matches = re.findall(r'<span\b[^>]*class="[^"]*\bgrid-gallery__item-' + name + r'(?: [^"]*)?"[^>]*>(.*?)</span>',
                         card, re.S)
    if not matches and name == "blurb":
        return None
    content, = matches
    if "\ufffd" in content or re.search(r"<(?:del|s|strike)\b", content, re.I):
        raise ValueError
    return clean(content) or None


def parse(page, year):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if ("</html>" not in page or canonical.removesuffix("/") != URL.removesuffix("/")
            or re.search(r'rel=["\x27]next|class="[^"]*(?:pagination|load-more)|>\s*Load more', page, re.I)):
        raise ValueError
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if clean(title) != "National Events, Information, & Results":
        raise ValueError
    grid, = re.findall(r'<div class="grid-gallery__items-container">(.*?)</section>', page, re.S)
    cards = re.split(r'<div class="grid-gallery__item-container(?: [^"]*)?"[^>]*>', grid)[1:]
    if not cards or grid.count('class="grid-gallery__item-title"') > len(cards):
        raise ValueError
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        name = None
        try:
            name = field(card, "title")
            link, = re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*class="grid-gallery__item-link"', card)
            if not name or not re.fullmatch(r"/[A-Za-z0-9-]+/", link) or (name, link) in seen:
                raise ValueError
            dates = field(card, "blurb")
            years = sorted(set(int(y) for y in re.findall(r"\b20[0-9]{2}\b", dates or "")))
            pending = bool(re.search(r"\b(?:TBC|TBA|to be (?:confirmed|announced))\b", dates or "", re.I))
            if dates and not pending and not re.search(
                    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b",
                    dates, re.I):
                raise ValueError
            caveats = []
            if not dates:
                caveats.append("No date listed")
            elif pending:
                caveats.append("Date pending")
            if not years:
                caveats.append("Year unknown on index")
            elif max(years) < year:
                caveats.append("Listed year has passed")
            seen.add((name, link))
            rows.append(dict(name=name, date_label=dates, years_printed=years, caveats=caveats, url=BASE + link))
        except ValueError:
            skipped.append(f"card {i}" + (f" {name}" if name else ""))
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="event name fragment, e.g. mountain bike or MTB")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Supply an event name or omit --search")
        page = read_source(URL)
        rows, skipped = parse(page, nztime.now().year)
        # A substring may start or end inside an alias, e.g. "and Titles" in "Island Titles".
        alias = fold(args.search)
        selected = [r for r in rows if term in plain(r["name"]) or alias in fold(r["name"])]
        meta = provenance(URL, "Cycling New Zealand", licence="Copyright © Cycling New Zealand")
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or any(r["caveats"] for r in selected)),
                    skipped_count=len(skipped), skipped=skipped, note=NOTE)
        if not selected:
            if skipped:
                return error_envelope(6, "No verified match. Some listings unreadable.", meta)
            return error_envelope(2, "No matching national event name", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, "Cycling New Zealand"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, "National events unavailable: " + str(exc),
                              provenance(URL, "Cycling New Zealand"), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify the national events page", provenance(URL, "Cycling New Zealand"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "listings on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["name"], "|", r["date_label"] or "unknown", "|", r["url"], *r["caveats"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
