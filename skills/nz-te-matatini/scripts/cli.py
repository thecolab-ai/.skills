#!/usr/bin/env python3
"""Find published Te Matatini festival placings by year and trophy."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

OWNER = "Te Matatini"
HOST = "www.tematatini.co.nz"
BASE = "https://www.tematatini.co.nz"
PATH = "/the-festival/previous-and-future-festivals/"
URL = BASE + PATH
WARNING = ("Historical festival results only. Keep lines together, including equal placings. "
           "Coverage varies by year. Update date unknown.")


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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fold(value):
    text = plain(value)
    return " ".join(re.findall(r"\w+", text))


def get(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=16, max_bytes=700000, same_page=True)
    text = raw.decode("utf-8")
    if final != url or "</html>" not in text or 'rel="next"' in text:
        raise ValueError("Incomplete, redirected or paginated festival page")
    return text


def archive(page):
    heading, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    if clean(heading) != "Previous and Future Festivals":
        raise ValueError("Unexpected archive title")
    # The decade tiles read "View more", but the menu on this page already links every year.
    empty_page.no_next_page(re.sub(r'<a\b[^>]*\bhref="' + PATH + r'[^"?]*"[^>]*>', "<a>", page))
    items = {}
    paths = re.findall(r'href="(' + PATH + r'[^"]+-festival/)"', page)
    for path in paths:
        match = re.fullmatch(PATH + r"(\d{4})-(\d{4})/(\d{4})-festival/", path)
        if not match or not match[1] <= match[3] <= match[2]:
            raise ValueError("Unexpected archive path")
        if items.setdefault(match[3], BASE + path) != BASE + path:
            raise ValueError("Conflicting festival links")
    if not items:
        raise ValueError("No year links found")
    return items


def paragraphs(body):
    blocks = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)
    if not blocks or len(blocks) != body.count("<p") or clean(re.sub(r"<p\b[^>]*>.*?</p>", "", body, flags=re.S)):
        raise ValueError("Missing or incomplete results")
    for block in blocks:
        lines = [clean(s) for s in re.split(r"<br\s*/?>", block)]
        if any(lines):
            yield [line for line in lines if line]


def parse(text, year):
    empty_page.no_next_page(text)
    title, = re.findall(r"<h1>(.*?)</h1>", text, re.S)
    if not clean(title).startswith(year + " "):
        raise ValueError("Festival year mismatch")
    headings = list(re.finditer(r"<h[34]>(.*?)</h[34]>", text, re.S))
    if [fold(clean(h[1])) for h in headings[:3]] != ["winners", "individual trophy winners", "qualifying roopu"]:
        raise ValueError("Changed results sections")
    top, = paragraphs(text[headings[0].end():headings[1].start()])
    if not top[0].startswith("First") or not any(x.startswith("Second") for x in top) or len(top) < 3:
        raise ValueError("Missing overall placings")
    rows = [dict(category="Overall", heading="WINNERS", lines=top)]
    for heading, *lines in paragraphs(text[headings[1].end():headings[2].start()]):
        category = heading.partition("(")[0].rstrip(" :")
        if not category or not lines or not any(re.search(r"\w", re.sub(r"^\([^)]+\)", "", line)) for line in lines):
            raise ValueError("Incomplete trophy result")
        rows.append(dict(category=category, heading=heading, lines=lines))
    keys = {fold(row["category"]) for row in rows}
    if not {"poi", "haka", "whakaeke", "moteatea"} <= keys or len(keys) != len(rows):
        raise ValueError("Missing or duplicate trophy categories")
    return clean(title), rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="Four-digit festival year")
    parser.add_argument("--category", help="Exact archive category or Overall, ignoring macrons")
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[0-9]{4}", args.year) or (args.category is not None and not fold(args.category)):
            raise Invalid("Supply a four-digit year and a non-empty category if filtering")
        years = archive(get(URL))
        if args.year not in years:
            raise Invalid("Choose a linked festival year: " + ", ".join(sorted(years)))
        url = years[args.year]
        title, rows = parse(get(url), args.year)
        matches = [r for r in rows if not args.category or fold(r["category"]) == fold(args.category)]
        if not matches:
            raise Invalid("Choose a category: " + ", ".join(r["category"] for r in rows))
        meta = provenance(url, OWNER, licence="Copyright Te Matatini", latest_data=args.year)
        meta.update(festival=title, linked_years=sorted(years), total=len(rows), returned=len(matches),
                    paging_complete=True, warning=WARNING)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Te Matatini results: {exc}"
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
        print("{returned} of {total} | {festival} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["heading"], *row["lines"], sep="\n  ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
