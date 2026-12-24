#!/usr/bin/env python3
"""Read trail grades and status labels at Christchurch Adventure Park."""
import argparse
import unicodedata
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "christchurchadventurepark.com"
TRAILS = "https://" + HOST + "/bike/trail-information"
PARK = "https://" + HOST + "/park-status"
OWNER = "Christchurch Adventure Park"
WARNING = ("Undated snapshots of separate boards. Update times, current access and safety unknown. "
           "Boards can disagree and trail labels do not establish lift or park access.")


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
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())
    if not text:
        raise ValueError("Empty name, grade or status")
    return text


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=800000, same_page=True)
    if (re.findall(r'rel="canonical" href="([^"]+)"', page) != [url]
            or "</html>" not in page or "\ufffd" in page or re.search("load more", page, re.I)):
        raise ValueError("Incomplete, wrong or paged status board")
    empty_page.no_next_page(page)
    return page


def park_labels(page):
    board, = re.findall(r"<h2>CURRENT PARK STATUS</h2>(.*?)</section>", page, re.S)
    items = board.split('<div class="park-status-item">')[1:]
    labels = {}
    for item in items:
        name, = re.findall(r'<div class="heading">([^<]+)</div>', item)
        # Keep any qualifiers inside a status element along with the main label.
        label, = re.findall(r'<div class="status [^"]+">(.*?)</div>|<a [^>]*class="status [^"]+"[^>]*>(.*?)</a>',
                            item, re.S)
        key = clean(name)
        if key in labels:
            raise ValueError("Duplicate park label")
        labels[key] = clean("".join(label))
    if (not {"LIFT", "TRAILS", "Uphill Track"} <= labels.keys()
            or len(items) != board.count('class="status ')):
        raise ValueError("Incomplete park board")
    return labels


def trails(page):
    board, = re.findall(r'<div class="trail-status-list">(.*?)<h2>Trail Difficulty\s*</h2>', page, re.S)
    rows = []
    for item in board.split('<div class="list-item ')[1:]:
        if "data-fire-level=" in item and 'class="tract-name fire-level-desc"' in item:
            continue
        level, = re.findall(r'<div class="track-level">\s*<img [^>]+alt="([^"]+)"', item)
        number, = re.findall(r'<div class="tract-number">([1-9]\d*)</div>', item)
        name, = re.findall(r'<div class="tract-name">([^<]+)</div>', item)
        label, = re.findall(r'<div class="tract-status">\s*<img [^>]+alt="([^"]+)"', item)
        rows.append(dict(number=int(number), name=clean(name), grade=clean(level), trail_label=clean(label)))
    if (not rows or len(rows) != len({r["number"] for r in rows})
            or len(rows) != board.count('class="tract-name"') or len(rows) != board.count('class="tract-status"')):
        raise ValueError("Missing or duplicate trail data")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of trail name")
    parser.add_argument("--grade", help="exact difficulty label")
    parser.add_argument("--number", type=int, help="published trail number")
    parser.add_argument("--json", action="store_true")
    url = TRAILS
    try:
        args = parser.parse_args(argv)
        for arg in (args.name, args.grade):
            if arg is not None and not plain(arg.strip()):
                raise Invalid("Provide a nonempty trail name or difficulty")
        if args.number is not None and args.number < 1:
            raise Invalid("Use a positive trail number")
        listed = trails(fetch(TRAILS))
        meta = provenance(TRAILS, OWNER)
        rows = [r for r in listed if (args.number is None or args.number == r["number"])
                and (not args.name or plain(args.name.strip()) in plain(r["name"]))
                and (not args.grade or plain(args.grade.strip()) == plain(r["grade"]))]
        if not rows:
            raise Invalid("No matching trail listing. Check name, number and full difficulty label.")
        url = PARK
        board = park_labels(fetch(PARK))
        meta.update(park_source=PARK, park_retrieved_at=provenance(PARK, OWNER)["retrieved_at"],
                    park_labels=board, listed=len(listed), returned=len(rows), partial=True,
                    paging_complete=True, warning=WARNING)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify status board: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(WARNING)
        print(PARK, "retrieved", meta["park_retrieved_at"])
        print(" | ".join(f"{key} {value}" for key, value in board.items()))
        print(f"{TRAILS} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} trails")
        for r in rows:
            print(r["number"], r["name"], r["grade"], r["trail_label"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
