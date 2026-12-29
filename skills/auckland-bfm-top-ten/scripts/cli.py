#!/usr/bin/env python3
"""Read one dated 95bFM Top Ten chart."""
import unicodedata
import argparse
import html
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
import nztime

URL = "https://95bfm.com/top10"
OWNER = "95bFM"
COLUMNS = ["counter", "last-week", "field-artist", "title", "field-asset-is-nz"]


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def parse(page, requested, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r'\brel\s*=\s*["\x27]?next\b', page, re.I) or "\ufffd" in page:
        raise ValueError("Incomplete or paged chart")
    tag = '<h1 id="page-title" class="title">' if requested else '<h2 class="block-title">'
    label, = re.findall(tag + r"([A-Za-z]+, \d{1,2} [A-Za-z]+ \d{4})</h[12]>", page)
    day = datetime.strptime(label, "%A, %d %B %Y").date()
    if not label.startswith(day.strftime("%A,")) or day > today or (requested and day != requested):
        raise ValueError("Chart date mismatch or future date")
    table, = re.findall(r'<table\s+class="views-table cols-5 table">(.*?)</table>', page, re.S)
    headers = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    expected = ["", "Last wk", "Artist", "Title", "NZ Artist?"] if requested else [
        "This wk", "Last wk", "Artist", "Title", "NZ Artist"]
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if headers != expected or body.count("<tr") != 10 or len(entries) != 10:
        raise ValueError("Changed headings or incomplete chart")
    rows = []
    songs = set()
    skipped = []
    for pos, entry in enumerate(entries, 1):
        cells = re.findall(r'<td\s+class="views-field views-field-([^"]+)">(.*?)</td>', entry, re.S)
        if [field for field, _ in cells] != COLUMNS or entry.count("<td") != 5:
            skipped.append(pos)
            continue
        rank, previous, artist, title, mark = [clean(value) for _, value in cells]
        if (rank != str(pos) or not re.fullmatch(r"-|[1-9]|10", previous)
                or not artist or not title or mark not in ("✓", "") or (artist, title) in songs):
            skipped.append(pos)
            continue
        songs.add((artist, title))
        rows.append(dict(rank=pos, last_week_label=previous, artist=artist, title=title, nz_artist_mark=mark or None))
    if not rows:
        raise ValueError("No readable chart positions")
    return day, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Exact station chart date YYYY-MM-DD in Auckland")
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--query", help="Part of an artist or track title")
    search.add_argument("--artist", help="Match the entire artist credit")
    parser.add_argument("--json", action="store_true")
    url = URL
    retry = None
    try:
        args = parser.parse_args(argv)
        term = plain(args.artist if args.artist is not None else args.query)
        if (args.query is not None or args.artist is not None) and not term:
            raise Invalid("Enter an artist or title")
        today = nztime.now().date()
        requested = None
        if args.date is not None:
            try:
                requested = datetime.strptime(args.date, "%Y-%m-%d").date()
            except ValueError as exc:
                raise Invalid("Use YYYY-MM-DD") from exc
            if requested.isoformat() != args.date or requested > today:
                raise Invalid("Expected an exact non-future date")
            url = f"https://95bfm.com/top-10/{requested:%A}-{requested.day}-{requested:%B-%Y}".lower()
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"95bfm.com"}, timeout=16, max_bytes=700000)
        if final != url:
            raise ValueError("Unexpected chart redirect")
        day, rows, skipped = parse(raw.decode("utf-8"), requested, today)
        if args.artist is not None:
            matches = [r for r in rows if term == plain(r["artist"])]
        else:
            matches = [r for r in rows if term in plain(r["artist"]) or term in plain(r["title"])]
        stale = (today - day).days >= 7
        note = ("Older chart, at least seven days old. " if stale else "")
        note += "Station chart for the published date only. Current rankings unknown."
        meta = provenance(url, OWNER, licence="No open licence identified", latest_data=day.isoformat())
        if skipped:
            note += f" Skipped {len(skipped)} unreadable or repeated positions: {', '.join(map(str, skipped))}."
        meta.update(as_of_nz=today.isoformat(), stale=stale, total=len(rows) + len(skipped), returned=len(matches),
                    skipped_count=len(skipped), skipped_positions=skipped, paging_complete=True, warning=note)
        if not matches:
            if skipped:
                return error_envelope(6, f"Cannot verify matches on {day}. {note}", meta)
            raise Invalid(f"No match on chart dated {day}")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify 95bFM chart: {exc}"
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
        print("{latest_data} | {returned} of {total} | NZ date {as_of_nz}".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(row["rank"], row["artist"], row["title"], "last week " + row["last_week_label"],
                  "NZ artist " + (row["nz_artist_mark"] or "unmarked"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
