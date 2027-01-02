#!/usr/bin/env python3
"""What Work and Income has changed in its policy manual, by date, topic or word."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import re
import sys

import mapguide
from kit import Changed, InputError, Parser, failure, run
from mapguide import nzfetch, plain

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime  # noqa: E402

HOME = "https://map.workandincome.govt.nz/map/index.html"
ARCHIVE = "https://map.workandincome.govt.nz/map/changes/map-changes.html"
YEAR = "https://map.workandincome.govt.nz/map/changes/map-changes-in-{}.html"
DAY = re.compile(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})\b")
MAX_YEARS = 6


def today():
    return nztime.now().date()


def days_in(text):
    found = []
    for words in DAY.findall(text):
        try:
            day = datetime.strptime(" ".join(words), "%d %B %Y").date().isoformat()
        except ValueError:
            continue
        if day not in found:
            found.append(day)
    return found


def front_page(content):
    """The front page marks dates and topics with paragraph classes. Turn them into the archive's headings."""
    for node in content.walk():
        kind = (node.attrs.get("class") or "").split()
        if node.tag == "p" and "home-date" in kind:
            node.tag = "h2"
        elif node.tag == "p" and {"map-homechangetopic", "map-homechangetopictop"} & set(kind):
            node.tag = "h3"
        elif node.tag == "p" and "map-statute" in kind and mapguide.text_of(node) in ("", "."):
            node.children = []


def entries(page, url):
    """(entries, unreadable date headings) of the front page or one year's page."""
    found, odd, day, entry = [], [], None, None
    for section in page["sections"]:
        if section["level"] == 1:
            continue
        if section["level"] <= 2:
            if plain(section["heading"]) == "whats new" and not section["lines"]:
                continue
            read = days_in(section["heading"]) if DAY.fullmatch(section["heading"].strip(" .")) else []
            day, entry = (read[0] if read else None), None
            if not day:
                odd.append(section["heading"])
                continue
        if not day:
            continue
        if section["level"] > 3 and entry:
            entry["lines"].append(section["heading"])
        elif section["level"] >= 3 or section["lines"]:
            entry = {"change_date": day, "topic": section["heading"] if section["level"] > 2 else None, "lines": [], "links": [],
                     "source_url": url}
            found.append(entry)
        if entry:
            for line in section["lines"]:
                marker = re.fullmatch(r"\[table (\d+)\]", line.strip())
                if marker:
                    table = section["tables"][int(marker[1]) - 1]
                    entry["lines"].extend(" | ".join(row) for row in table)
                else:
                    entry["lines"].append(line)
            entry["links"] += [link for link in section["links"] if link not in entry["links"]]
    for entry in found:
        entry["dates_in_text"] = days_in(" ".join([entry["topic"] or "", *entry["lines"]]))
    return found, odd


def ask_date(name, value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError(f"give {name} as YYYY-MM-DD") from None


def changes(args):
    now = today()
    until = ask_date("--until", args.until) if args.until else now
    if not 1 <= args.limit <= 500 or args.days is not None and not 1 <= args.days <= 2000:
        raise InputError("--limit must be 1 to 500 and --days 1 to 2000")
    if until > now:
        raise InputError("--until is in the future")
    if until.year < 1999:
        raise InputError("the archive starts in 1999")
    since = ask_date("--since", args.since) if args.since else until - timedelta(days=(args.days or 7) - 1)
    if args.since and args.days:
        raise InputError("use --since or --days, not both")
    if since > until:
        raise InputError("--since is after --until")
    if since > now:
        raise InputError("--since is in the future")
    if args.match is not None and not plain(args.match):
        raise InputError("give a word to look for")
    wanted = list(range(min(until, now).year, since.year - 1, -1))
    if len(wanted) > MAX_YEARS:
        raise InputError(f"ask for at most {MAX_YEARS} calendar years at a time")
    listing = mapguide.page(ARCHIVE)
    listed = {int(y) for s in listing["sections"] for link in s["links"] for y in re.findall(r"/map-changes-in-(\d{4})\.html$", link["url"])}
    if len(listed) < 2:
        raise Changed("the archive page no longer lists the years")
    if since.year < min(listed):
        raise InputError(f"the archive starts in {min(listed)}")
    missing = [y for y in wanted if y not in listed and y != now.year]
    if missing:
        raise Changed(f"the archive no longer lists {missing}")
    sources = [(HOME, front_page)] + [(YEAR.format(y), None) for y in wanted if y in listed]
    found, failed, errors, odd, read = [], [], [], [], []
    for url, prepare in sources:
        try:
            page = mapguide.page(url, prepare)
            if url != HOME and url[-9:-5] not in page["title"]:
                raise Changed(f"the page at {url} is titled {page['title']!r}")
            more, bad = entries(page, url)
            if not more:
                raise Changed(f"no dated changes on {url}")
        except (nzfetch.FetchError, ValueError) as exc:
            errors.append(exc)
            failed.append({"url": url, "reason": failure(exc)[1]})
            continue
        found += more
        read.append(url)
        odd += [f"{heading!r} on {url}" for heading in bad]
    if not read:
        raise errors[0]
    unique, seen = [], set()
    for entry in found:  # an entry stays on the front page for a while after it reaches the archive
        key = (entry["change_date"], plain(entry["topic"] or ""), plain(" ".join(entry["lines"])))
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    unique.sort(key=lambda e: e["change_date"], reverse=True)
    latest = unique[0]["change_date"]
    hits = [e for e in unique if since.isoformat() <= e["change_date"] <= until.isoformat()]
    in_range = len(hits)
    if args.match:
        words = plain(args.match).split()
        hits = [e for e in hits if holds(words, e)]
    if not hits and errors:  # the missing page may hold it, so this is not "nothing changed"
        raise errors[0]
    if not hits and odd:
        raise Changed("nothing found, but some changes have unreadable dates: " + "; ".join(odd))
    shown = hits[:args.limit]
    meta = {"source_url": HOME, "latest_data": latest, "latest_data_meaning": "the newest dated change on the pages that were read",
            "since": since.isoformat(), "until": until.isoformat(), "date_basis": "the day MSD lists the manual change under, New Zealand time",
            "changes_in_range": in_range, "matched": len(hits), "returned": len(shown), "truncated": len(shown) < len(hits),
            "partial": bool(failed or odd or len(shown) < len(hits)), "pages_read": read, "failed": failed, "unreadable_dates": odd,
            "warnings": ["A listed change can be a correction, a new link or a page removed. It does not by itself mean that a rate or rule changed."]}
    if not hits:
        meta["warnings"].append("No listed change " + ("matches in" if in_range else "falls in") + f" this period. The newest listed change is {latest}.")
    if failed:
        meta["warnings"].append("PARTIAL: could not read " + "; ".join(f"{f['url']} ({f['reason']})" for f in failed))
    if odd:
        meta["warnings"].append("PARTIAL: changes under these unreadable dates are left out: " + "; ".join(odd))
    if meta["truncated"]:
        meta["warnings"].append(f"PARTIAL: showing the newest {len(shown)} of {len(hits)}. Raise --limit or narrow the dates.")
    return shown, meta


def holds(words, entry):
    have = plain(" ".join([entry["topic"] or "", *entry["lines"]])).split()
    return all(any(h.startswith(w) for h in have) for w in words)


def show(payload):
    last = None
    for row in payload["results"]:
        if row["change_date"] != last:
            last = row["change_date"]
            print(f"\n{last}")
        print(f"\n  {row['topic'] or '(no topic given)'}")
        for line in row["lines"]:
            print("    " + line)
        for link in row["links"]:
            print(f"      {link['text']}: {link['url']}")
    if not payload["results"]:
        print("No listed changes.")
    else:
        print(f"\n{payload['meta']['returned']} of {payload['meta']['matched']} changes, "
              f"{payload['meta']['since']} to {payload['meta']['until']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("changes", help="changes to the manual, newest first")
    listing.add_argument("--days", type=int, help="look back this many days (default 7)")
    listing.add_argument("--since", metavar="YYYY-MM-DD", help="first day, instead of --days")
    listing.add_argument("--until", metavar="YYYY-MM-DD", help="last day (default today)")
    listing.add_argument("--match", metavar="WORDS", help="only changes that hold all these words")
    listing.add_argument("--limit", type=int, default=50, help="most changes to show (default 50, up to 500)")
    listing.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, changes, show, source_url=HOME, publisher=mapguide.PUBLISHER, licence=mapguide.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
