#!/usr/bin/env python3
"""Read Tasmania Parks and Wildlife Service site alerts."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://parks.tas.gov.au/explore-our-parks/know-before-you-go/alerts"
OWNER = "Tasmania Parks and Wildlife Service"
LICENCE = "Copyright Tasmanian Government. Non-commercial use only, acknowledge owner and source."
WARNING = ("Published notices only. Reviews may be old and some notices apply in the future. "
           "Current conditions and access are unknown. Search matches can miss broader restrictions.")
SECTION = '<div class="section">'
BODY = '<div class="alert-listing">'


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(fragment):
    fragment = re.sub(r"</?(?:span|a|strong|em|i)\b[^>]*>", "", fragment, flags=re.I)
    plain = html.unescape(re.sub(r"<[^>]*>", " ", fragment))
    return " ".join(plain.replace("\u200b", "").split())


def day(label):
    return datetime.strptime(label, "%d/%m/%Y").date().isoformat()


def notice(section):
    header, _, body = section.partition(BODY)
    match = re.search(r"<h3><b>(.*?)</b>(.*?)</h3><p>Applies from ([0-9/]+)(?:, until ([0-9/]+))?</p>",
                      header, re.S)
    content, marker, tail = body.partition("<p>Last reviewed ")
    reviewed, end, extra = tail.partition("</p>")
    if not match or not marker or not end or text(extra):
        raise ValueError("Missing or unexpected alert fields")
    kind, title = text(match[1]).rstrip(":"), text(match[2])
    start = day(match[3])
    until = day(match[4]) if match[4] else None
    review = datetime.strptime(reviewed, "%d/%m/%Y %I:%M %p")
    message, separator, places = content.partition("<b>Locations affected:</b>")
    locations = text(places).strip("; ")
    if not kind or not title or not text(message) or (separator and not locations) or (until and until < start):
        raise ValueError("Incomplete alert or invalid period")
    return dict(category=kind, title=title, applies_from=start, until=until,
                last_reviewed=review.isoformat(timespec="minutes"),
                message=text(message), locations_affected=locations or None)


def parse(page):
    start = '<div class="alert-listings__wrapper">'
    board, end, _ = page.partition(start)[2].partition('<div class="ms-clear">')
    if not end or "</html>" not in page or page.count(start) != 1 or ">Site Alerts</h2>" not in board:
        raise ValueError("Missing or incomplete site alerts section")
    if re.search(r'pagination|rel="next"|load more|next page|ms-paging', board, re.I):
        raise ValueError("Alert pagination changed")
    sections = board.split(SECTION)[1:]
    if not sections or any(board.count(key) != len(sections) for key in
                           (BODY, "<h3>", "Applies from ", "Last reviewed ", "Show more/less")):
        raise ValueError("Missing or inconsistent alerts. Coverage unknown.")
    return [notice(s) for s in sections]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of category, title, text or affected places")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    retry = None
    try:
        query = parser.parse_args(argv).search
        if query is not None and not query.strip():
            raise InputError("Supply a non-empty search term")
        page = nzfetch.fetch_text(URL, allowed_hosts={"parks.tas.gov.au"}, timeout=12, max_bytes=3_000_000)
        rows = parse(page)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=max(r["last_reviewed"] for r in rows))
        meta.update(listed=len(rows), paging_complete=True, timezone="Australia/Hobart", warning=WARNING)
        if query:
            needle = " ".join(query.casefold().split())
            rows = [r for r in rows if any(needle in (r[k] or "").casefold()
                    for k in ("category", "title", "message", "locations_affected"))]
            if not rows:
                raise InputError("No matching notice text. Access and conditions unknown.")
        meta["returned"] = len(rows)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Alert page error: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} of {meta['listed']} notices | Australia/Hobart")
            print(WARNING)
            for row in rows:
                print(f"\n{row['category']} | {row['title']}")
                print(f"From {row['applies_from']} | Until {row['until'] or 'unspecified'} | Reviewed {row['last_reviewed']}")
                print(row["message"])
                if row["locations_affected"]:
                    print("Locations affected:", row["locations_affected"])
            print(LICENCE, URL, meta["retrieved_at"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
