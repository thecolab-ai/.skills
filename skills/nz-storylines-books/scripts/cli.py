#!/usr/bin/env python3
"""Search Storylines Notable Book lists by list year, category or credit."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "Storylines Children's Literature Charitable Trust of New Zealand"
BASE = "https://www.storylines.org.nz/awards/storylines-notable-book-awards/"
CATEGORIES = {"te-reo": "Te Reo Māori", "picture": "Picture Books", "junior": "Junior Fiction",
              "young-adult": "Young Adult Fiction", "non-fiction": "Non-fiction"}
WARNING = ("Historical list year only. Publication dates may differ. Age ranges are category labels. "
           "Eligibility dates on the site can conflict.")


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


def clean(value):
    value = re.sub(r'</?(?:p|div|br)\b[^>]*>', " ", value)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fold(value):
    return plain(value)


def book(widget, category, label, honour):
    standard = re.fullmatch(r'\s*<h4[^>]*>(.*?)</h4>(.*)', widget, re.S)
    if standard:
        title, credit = standard.groups()
        award = "Notable"
    else:
        special = re.fullmatch(r'\s*<p>(<strong>Highly Commended:</strong>)?\s*<(i|em)>(.*?)</\2>(.*)', widget, re.S)
        if not special or bool(special[1]) == honour:
            raise ValueError("Unknown award format")
        title, credit = special[3], special[4]
        award = "Honour Book" if honour else "Highly Commended"
    if not clean(title) or not clean(credit) or "<h4" in credit:
        raise ValueError("Missing or merged book data")
    return dict(title=clean(title).rstrip(","), credit_label=clean(credit), award=award,
                category=category, category_label=label)


def parse(page, year):
    modified, = set(re.findall(r'"dateModified":"([^"]+)"', page))
    if not datetime.fromisoformat(modified).tzinfo or "</html>" not in page:
        raise ValueError("Incomplete or undated list")
    empty_page.no_next_page(page)
    heading, = re.findall(r'<h1[^>]*>(.*?)</h1>', page, re.S)
    if clean(heading) != f"Storylines Notable Book Lists {year}":
        raise ValueError("Wrong list year")
    body, = re.findall(fr'>The {year} Storylines Notable Book Award winners</h2>(.*?)>In this section</h2>', page, re.S)
    groups = re.split(r'<h3[^>]*>(.*?)</h3>', body, flags=re.S)
    seen, rows = set(), []
    for title, section in zip(groups[1::2], groups[2::2]):
        label = clean(title)
        category, = [k for k, v in CATEGORIES.items() if label.startswith("Storylines Notable " + v + " (")]
        if category in seen:
            raise ValueError("Repeated category")
        seen.add(category)
        widgets = re.findall(r'data-widget_type="text-editor.default">\s*<div class="elementor-widget-container">(.*?)(?=</div>\s*</div>\s*(?:</div>|<div class="elementor-|$))', section, re.S)
        if not widgets or len(widgets) != section.count('data-widget_type="text-editor.default"'):
            raise ValueError("Missing book widget")
        honour = ">Honour Book - Non-Fiction</h4>" in section
        entries = [book(w, category, label, honour and i == len(widgets) - 1) for i, w in enumerate(widgets)]
        if (section.count("<h4") != sum(row["award"] != "Highly Commended" for row in entries)
                or section.count("Highly Commended:") != sum(row["award"] == "Highly Commended" for row in entries)
                or honour != (entries[-1]["award"] == "Honour Book")):
            raise ValueError("Award headings disagree with entries")
        rows.extend(entries)
    if seen != set(CATEGORIES) or len(rows) != body.count('data-widget_type="text-editor.default"'):
        raise ValueError("Incomplete categories or records")
    if len({(r["category"], r["title"]) for r in rows}) != len(rows):
        raise ValueError("Repeated book in one category")
    return modified, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=["2024", "2025", "2026"])
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--query", help="Title or credit substring")
    parser.add_argument("--json", action="store_true")
    url = BASE
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not fold(args.query).strip():
            raise Invalid("Empty search")
        url += f"storylines-notable-book-lists-{args.year}/"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.storylines.org.nz"}, timeout=14, max_bytes=1500000, same_page=True)
        if final != url:
            raise ValueError("Unexpected list redirect")
        modified, rows = parse(raw.decode("utf-8"), args.year)
        matches = [r for r in rows if (not args.category or args.category == r["category"])
                   and (not args.query or any(fold(args.query) in fold(r[f]) for f in ("title", "credit_label")))]
        if not matches:
            raise Invalid("No matching books in this list")
        meta = provenance(url, OWNER, licence="Copyright Storylines. All rights reserved.", latest_data=modified)
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, list_year=int(args.year),
                    category=args.category, query=args.query, warning=WARNING)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Storylines list: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{list_year} | {returned} of {total} | page modified {latest_data} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["award"], row["category_label"], row["title"], row["credit_label"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
