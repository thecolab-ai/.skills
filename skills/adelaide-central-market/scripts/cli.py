#!/usr/bin/env python3
"""Read the Adelaide Central Market trader index and individual stall hours."""
import argparse
import unicodedata
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "adelaidecentralmarket.com.au"
ROOT = f"https://{HOST}"
DIRECTORY = ROOT + "/trader-directory/"
OWNER = "Adelaide Central Market Authority"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Page modification dates only. Current trading unknown. Weekly hours are local to "
        "Adelaide (ACST/ACDT) and may change for holidays or special events.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    return nzfetch.fetch_text(url, timeout=15, max_bytes=1500000, allowed_hosts={HOST}, same_page=True)


def modified(page):
    matches = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if len(matches) != 1 or "</html>" not in page:
        raise ValueError("Incomplete market page or missing modification date")
    stamp = datetime.fromisoformat(matches[0].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid market page date")
    return stamp.isoformat()


def parse_index(page):
    date = modified(page)
    marker = "var acmaTraders = "
    if page.count(marker) != 1:
        raise ValueError("Missing or ambiguous market directory")
    script = page.split(marker)[1]
    index, stop = json.JSONDecoder().raw_decode(script)
    empty_page.no_error(index)
    empty_page.next_page(page)  # The index spans the paged cards. This refuses a page that says part of it did not load.
    if not script[stop:].startswith(";") or not isinstance(index, dict) or not isinstance(index.get("traders"), list):
        raise ValueError("Changed directory format")
    rows = {}
    for item in index["traders"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid directory row")
        name, url, cats = (item.get(k) for k in ("title", "url", "categories"))
        match = re.fullmatch(re.escape(ROOT) + r"/traders/([a-z0-9-]+)/", url) if isinstance(url, str) else None
        if (not match or match[1] in rows or not isinstance(name, str) or not name.strip()
                or not isinstance(cats, list) or not cats or any(not isinstance(c, str) or not c.strip() for c in cats)):
            raise ValueError("Invalid or duplicate trader listing")
        rows[match[1]] = dict(slug=match[1], name=name, categories=cats, url=url)
    # The search index spans the paged cards. Cross-check the number of pages.
    size = re.search(r'data-grid-type="trader-list"[^>]+data-per-page="(\d+)"', page)
    pages = re.findall(r'class="acma-pagination-btn" href="[^"]+\?pg=(\d+)"', page)
    if not size or not pages or not int(size[1]) or (len(rows) - 1) // int(size[1]) + 1 != max(map(int, pages)):
        raise ValueError("Directory index and page count disagree")
    return date, rows


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())



def parse_profile(page, row):
    date = modified(page)
    empty_page.whole_list(page)
    titles = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    if (f'<link rel="canonical" href="{row["url"]}"' not in page or len(titles) != 1
            or plain(clean(titles[0])) != plain(row["name"])):
        raise ValueError("Profile does not match the trader directory")
    stalls = [clean(m[2]) for m in re.finditer(
        r'<(a|span) class="button-sm"[^>]*>STALL\b([^<]*)</\1>', page)]
    if len(stalls) > 1 or (stalls and not stalls[0]):
        raise ValueError("Stall label empty or ambiguous")
    sections = re.findall(r"<h4>Stall Hours</h4>(.*?)<h4>Contact Details</h4>", page, re.S)
    if len(sections) != 1:
        raise ValueError("Cannot identify the weekly stall hours")
    cells = [clean(p) for p in re.findall(r"<p>(.*?)</p>", sections[0], re.S)]
    if len(cells) != 14 or [d.title() for d in cells[::2]] != DAYS or not all(cells):
        raise ValueError("Incomplete or changed weekly hours")
    return date, dict(row, stall=stalls[0] if stalls else None, weekly_hours=dict(zip(DAYS, cells[1::2])))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--name", help="trader name substring")
    group.add_argument("--category", help="category substring")
    group.add_argument("--trader", help="exact directory slug for one stall profile")
    parser.add_argument("--json", action="store_true")
    source = DIRECTORY
    try:
        args = parser.parse_args(argv)
        if any(x is not None and not plain(x) for x in (args.name, args.category, args.trader)):
            raise InputError("Supply a non-empty search value")
        directory_date, rows = parse_index(fetch(source))
        date = directory_date
        if args.trader:
            if args.trader not in rows:
                raise InputError("Unknown trader slug. Use --name to find a directory slug.")
            row = rows[args.trader]
            source = row["url"]
            date, profile = parse_profile(fetch(source), row)
            results = [profile]
        else:
            term = plain((args.category or args.name or "").strip())
            results = [r for r in rows.values() if any(term in plain(s)
                       for s in (r["categories"] if args.category else [r["name"]]))]
            if not results:
                raise InputError("No matching trader in the market directory. Try a shorter search.")
        meta = provenance(source, OWNER, latest_data=date)
        meta.update(directory_url=DIRECTORY, directory_modified=directory_date, latest_data_kind="page modified",
                    total_indexed=len(rows), returned=len(results), paging_complete=True,
                    time_zone="Australia/Adelaide", note=NOTE)
        data = result_envelope(results, meta)
    except (InputError, nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error fetching market data: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(source, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {source} · modified {date} · retrieved {meta['retrieved_at']}")
        print(f"{len(results)} of {len(rows)} indexed traders · {NOTE}")
        for row in results:
            print(f"{row['name']} ({row['slug']}) · {' / '.join(row['categories'])} · {row['url']}")
            if "stall" in row:
                print(f"Stall {row['stall'] or 'unknown'}")
                for day, hours in row["weekly_hours"].items():
                    print(f"  {day}  {hours}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
