#!/usr/bin/env python3
"""Search the Art News Aotearoa exhibitions index and check a listing by slug."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Art News New Zealand Limited"
HOST = "artnews.co.nz"
URL = "https://artnews.co.nz/exhibitions/"
WARNING = ("Partial directory, first page only. Index may be capped. Page modification times only. "
           "Listings may have ended. Check local dates and openings with the venue.")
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
    return " ".join(re.findall(r"\w+", plain(value)))


def read(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=14, max_bytes=2000000)
    page = raw.decode("utf-8")
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if final != url or "</html>" not in page or not datetime.fromisoformat(modified).tzinfo:
        raise ValueError("Incomplete, redirected or undated page")
    return page, modified


def listing(card):
    classes = card.split('"', 1)[0].split()
    regions = [c[7:] for c in classes if c.startswith("region-")]
    heading = re.search(r'<h1 [^>]+><a href="([^"]+)">(.*?)</a></h1>', card, re.S)
    if ("category-exhibitions" not in classes or len(regions) != 1 or not regions[0]
            or len(re.findall(r"<h1\b", card, re.I)) != 1 or not heading):
        return None
    link, title = heading[1], clean(heading[2])
    if not title or not re.fullmatch(r"https://artnews\.co\.nz/[a-z0-9-]+/", link):
        return None
    return dict(title=title, region=regions[0], slug=link.split("/")[-2], url=link)


def index(page, skipped_names=None):
    prefix, *cards = page.split(" e-loop-item e-loop-item-")
    if "<h1 " in prefix:
        raise ValueError("Incomplete exhibition cards")
    parsed = [listing(card) for card in cards]
    counts = Counter(row["slug"] for row in parsed if row)
    rows, skipped = [], []
    for position, row in enumerate(parsed, 1):
        if row is None or counts[row["slug"]] > 1:
            skipped.append(position)
            if skipped_names is not None:
                heading = re.search(r"<h[12]\b[^>]*>(.*?)</h[12]>", cards[position-1], re.S)
                name = clean(heading[1])[:120] if heading else ""
                skipped_names.append(f"{position} ({name or 'unlabelled'})")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable exhibition cards")
    return rows, skipped


def linked_domain(chunk, line):
    """Verify the displayed host locally without visiting the external link."""
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", line, re.I):
        return False
    link = re.fullmatch(r"""<a\s+href=(["'])https?://([^/?#"'\s]+)(?:[/?#][^"']*)?\1[^>]*>[^<]+</a>""",
                        chunk.strip(), re.I)
    return link and link[2].lower().removeprefix("www.") == line.lower().removeprefix("www.")


def detail(row):
    page, modified = read(row["url"])
    title = re.search(r'<h1 [^>]*>(.*?)</h1>', page, re.S)
    notes = page.rsplit('class="wp-block-group article-footnotes ', 1)
    if not title or clean(title[1]) != row["title"] or len(notes) != 2:
        raise ValueError("Cannot verify listing title or footer")
    footer, end, _ = notes[1].partition("</div>")
    lines, titles, sites = [], {}, set()
    for p in re.findall(r"<p[^>]*>(.*?)</p>", footer, re.S):
        for chunk in re.split(r"<br\s*/?>", p):
            line = clean(chunk)
            if line:
                if re.fullmatch(r"<em>.*</em>", chunk.strip(), re.S):
                    titles[len(lines)] = line
                if linked_domain(chunk, line):
                    sites.add(len(lines))
                lines.append(line)
    while lines and re.match(r"^(?:WORDS|PHOTOS?|IMAGES?)\s*:", lines[-1], re.I):
        lines.pop()
    date_range = (r"\d{1,2}(?: [A-Za-z]+(?: \d{4})?)? ?[–—-] ?\d{1,2} [A-Za-z]+ \d{4}"
                  r"|\d{1,2} [A-Za-z]+ \d{4} ?[–—-] ?ONGOING")
    dates = [i for i, line in enumerate(lines) if re.fullmatch(date_range, line, re.I)]
    if len(dates) == 1:
        pos = dates[0]
        date, place, title = lines[pos], lines[pos+1:], titles.get(pos-1)
    elif (not dates and row["region"] == "online" and len(lines) == 3 and 2 in sites
          and titles.get(0) == lines[0]
          and [fold(v) for v in row["title"].rsplit(" @ ", 1)] == [fold(v) for v in lines[:2]]):
        # Undated online footer: emphasised show name, publisher, linked domain.
        date, place, title = None, lines[1:], lines[0]
    else:
        raise ValueError("Expected one exhibition date range in the footer")
    if not end or not 2 <= len(place) <= 4 or any(len(item) > 100 for item in place):
        raise ValueError("Unrecognised venue")
    row.update(dates=date, venue_lines=place, modified=modified)
    if title:
        row["exhibition_title"] = title


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="Region code or label from the directory")
    parser.add_argument("--query", help="Text in the listing heading")
    parser.add_argument("--show", help="Exact slug to retrieve dates and venue")
    parser.add_argument("--json", action="store_true")
    retry = None
    info = {}
    skip_note = ""
    try:
        args = parser.parse_args(argv)
        for value in (args.query, args.region, args.show):
            if value is not None and not fold(value):
                raise Invalid("Empty filter")
        page, modified = read(URL)
        skipped_names = []
        rows, skipped = index(page, skipped_names)
        regions = sorted({r["region"] for r in rows})
        if skipped:
            skip_note = f" Cards skipped ({len(skipped)}) at positions " + ", ".join(skipped_names) + "."
        info = dict(total_on_page=len(rows) + len(skipped), returned=0, paging_complete=False,
                    partial=True, skipped_count=len(skipped), skipped_positions=skipped, latest_data=modified,
                    skipped=skipped_names, available_regions=regions, region=args.region, query=args.query,
                    warning=WARNING + skip_note)
        region = fold(args.region)
        if region == "auckland and northland":
            region = "auckland northland"
        if args.region and region not in map(fold, regions) and not skipped:
            raise Invalid("Choose a region from " + ", ".join(regions))
        matches = [r for r in rows if (not args.region or region == fold(r["region"]))
                   and (not args.query or fold(args.query) in fold(r["title"]))
                   and (not args.show or args.show == r["slug"])]
        if not matches:
            if skipped:
                raise ValueError("No verified match in incomplete index")
            raise Invalid("No matching verified cards on the first page")
        if args.show:
            detail(matches[0])
        meta = provenance(URL, OWNER, licence="Copyright Art News")
        meta.update(info, returned=len(matches))
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify exhibition listing: {exc}"
    return error_envelope(code, message + skip_note, dict(provenance(URL, OWNER), **info), retry_after=retry)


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
        print("{returned} of {total_on_page} | page modified {latest_data} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["title"], row["region"], row["slug"], row["url"], sep=" | ")
            if "dates" in row:
                if "exhibition_title" in row:
                    print(row["exhibition_title"])
                print(row["dates"] or "Dates not listed in footer", *row["venue_lines"],
                      "modified " + row["modified"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
