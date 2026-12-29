#!/usr/bin/env python3
"""Find Auckland Planet FM programmes and their published slot labels."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

OWNER = "Planet FM"
BASE = "https://www.planetaudio.org.nz"
URL = BASE + "/programmes"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NONE = "No shows scheduled this week"
WARNING = ("Undated directory. Week and update time unknown. Auckland local time (NZST/NZDT). "
           "Slots may be stale and do not confirm a broadcast.")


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
    return " ".join(html.unescape(value).split())


def labels(block, field):
    group, = re.findall(r'<li class="meta__' + field + r'">(.*?)</ul>', block, re.S)
    if field == "tag" and re.search(r'<li><a href="/programmes/" target="plfm__page"></a></li>', group) and group.count("<li") == 1:
        return []
    values = [clean(x) for x in re.findall(r'<a href="/programmes/[^"]+"[^>]*>([^<]+)</a>', group)]
    if not values or not all(values) or len(values) != group.count("<li"):
        raise ValueError(f"Missing {field} labels")
    return values


def parse(page, skipped=None):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ('>All programmes</h3>' not in page or "</html>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|pagination|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete or paged directory")
    section, = re.findall(r'<section class="program">(.*?)</section>', page, re.S)
    blocks = section.split('<div class="excerpt excerpt--large">')[1:]
    if not blocks:
        # Empty letter pages keep the A–Z navigation and the back-to-top link.
        nav, = re.findall(r'<nav class="alpha-nav layout">(.*?)</nav>\s*'
                          r'<section class="program">\s*</section>\s*'
                          r'(?:</div>\s*)*<a class="btn--top"', page, re.S)
        letters = re.findall(r'<a href="/programmes/\?l=([A-Z])">\1</a>', nav)
        if (section.strip() or "<h1>Programmes</h1>" not in page
                or "".join(letters) != "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                or not re.search(r'<li class="current">\s*<a href="/programmes/\?l=[A-Z]">', nav)
                or re.search(r"unavailable|maintenance|unable to load|excerpt--large", page, re.I)):
            raise ValueError("Unverified empty programme directory")
    selected = re.findall(r'<li class="current">\s*<a href="([^"]+)"', page)
    if blocks and any(link.rstrip("/") != "/programmes" for link in selected):
        raise ValueError("Received a filtered programme directory")
    # Card fields outside a recognised heading area may indicate a lost card boundary.
    heads = [block.partition('<div class="excerpt__desc">')[0] for block in blocks]
    if (section.count("excerpt--large") != len(blocks)
            or any(page.count(field) != sum(head.count(field) for head in heads)
                   for field in ('class="excerpt__heading"', 'class="meta__date"'))):
        raise ValueError("Card count changed")
    rows = []
    paths = Counter(re.findall(r'<h3 class="excerpt__heading">\s*<a href="(/[\w-]+)"', section))
    for i, block in enumerate(blocks, 1):
        try:
            row = programme(block)
            if paths[row["url"].removeprefix(BASE)] != 1:
                raise ValueError("Repeated programme link")
        except ValueError as exc:
            if skipped is None:
                raise
            heading = re.search(r'<h3\b[^>]*>(.*?)</h3>', block, re.S)
            title = clean(re.sub(r"<[^>]*>", "", heading[1])) if heading else ""
            skipped.append(dict(title=title or f"programme {i}", reason=str(exc)))
            continue
        rows.append(row)
    return rows


def programme(block):
    head, divider, _ = block.partition('<div class="excerpt__desc">')
    if head.count('class="excerpt__heading"') != 1:
        raise ValueError("Missing or repeated programme heading")
    (path, title), = re.findall(r'<h3 class="excerpt__heading">\s*<a href="(/[\w-]+)" target="plfm__page">([^<]+)</a>', head)
    dates, = re.findall(r'<li class="meta__date">(.*?)</li>', head, re.S)
    times = [clean(t) for t in re.findall(r'<span[^>]*>([^<]+)</span>', dates)]
    if not divider or not clean(title) or not times or len(times) != dates.count("<span"):
        raise ValueError("Incomplete programme")
    slots = []
    if times != [NONE]:
        for label in times:
            clock, day = label.split()
            if day.lower() not in DAYS or not re.fullmatch(r"(?:[1-9]|1[0-2]):[0-5]\d[ap]m", clock):
                raise ValueError("Invalid weekly time")
            slots.append(dict(day=day.title(), time=clock))
    return dict(title=clean(title), languages=labels(head, "languages"), categories=labels(head, "tag"),
                slots=slots, notice=NONE if not slots else None, url=BASE + path)


def weekday(value):
    day = plain(value).removesuffix(".")
    for name in DAYS:
        if day in (name, name[:3]):
            return name
    return day


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--language", help="Exact printed language or culture label")
    parser.add_argument("--day", type=weekday, choices=DAYS, help="Keep programmes with a slot on this weekday")
    parser.add_argument("--category", help="Exact printed category, e.g. Health")
    parser.add_argument("--query", help="Title substring")
    parser.add_argument("--json", action="store_true")
    retry = None
    skipped = []
    try:
        args = parser.parse_args(argv)
        for value in (args.language, args.query, args.category):
            if value is not None and not plain(value).strip():
                raise Invalid("Empty filter")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.planetaudio.org.nz"}, timeout=14, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Unexpected directory redirect")
        page = raw.decode("utf-8")
        rows = parse(page, skipped)
        if not rows:
            raise ValueError("No verifiable programme cards")
        languages = sorted({lang for r in rows for lang in r["languages"]})
        categories = sorted({category for r in rows for category in r["categories"]})
        if args.category and plain(args.category) not in {plain(c) for c in categories}:
            if skipped:
                raise ValueError("Cannot verify category in incomplete directory")
            raise Invalid("Choose a category from " + ", ".join(categories))
        if args.language and plain(args.language) not in {plain(lang) for lang in languages}:
            if skipped:
                raise ValueError("Cannot verify language in incomplete directory")
            raise Invalid("Choose a language from " + ", ".join(languages))
        matches = [r for r in rows if (not args.language or plain(args.language) in {plain(t) for t in r["languages"]})
                   and (not args.category or plain(args.category) in {plain(c) for c in r["categories"]})
                   and (not args.day or any(t["day"].lower() == args.day for t in r["slots"]))
                   and (not args.query or plain(args.query) in plain(r["title"]))]
        if not matches:
            if skipped:
                raise ValueError("Cannot verify matches in incomplete directory")
            raise Invalid("No matching programmes in this directory")
        meta = provenance(URL, OWNER, licence="Planet FM links to CC BY-NC-ND 4.0")
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, available_languages=languages,
                    category=args.category, available_categories=categories,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data=None, language=args.language, day=args.day, query=args.query, warning=WARNING)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Planet FM directory: {exc}"
    meta = provenance(URL, OWNER)
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
    return error_envelope(code, message, meta, retry_after=retry)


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
        print("{returned} of {total} | {warning}".format(**meta))
        for row in data["results"]:
            times = ", ".join(t["day"] + " " + t["time"] for t in row["slots"])
            print(row["title"], ", ".join(row["languages"]), ", ".join(row["categories"]) or "category unknown",
                  row["notice"] or times, row["url"], sep=" | ")
    if "--json" not in argv and meta.get("skipped"):
        print("Skipped", meta["skipped_count"], ", ".join(item["title"] for item in meta["skipped"]), file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
