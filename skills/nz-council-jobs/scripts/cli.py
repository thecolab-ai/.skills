#!/usr/bin/env python3
"""Read New Zealand local government vacancies advertised on LGJobs."""
import argparse
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "lgjobs.careercentre.net.nz"
ROOT = "https://" + HOST
BOARD = ROOT + "/Job"
FEED = BOARD + "/Rss"
OWNER = "Taituarā – Local Government Professionals Aotearoa"
NOTE = ("LGJobs listings only. No feed update time or closing hour supplied. "
        "Dates are NZ local. Availability is unknown, including for listings closing today.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(item, tag):
    nodes = item.findall(tag)
    if len(nodes) != 1 or len(nodes[0]) or not (nodes[0].text or "").strip():
        raise ValueError(f"Missing or changed job field {tag}")
    return " ".join(nodes[0].text.split())


def parse(feed, board, today):
    counts = re.findall(r"<strong>(\d+) Vacanc(?:ies|y)</strong>", board)
    if len(counts) != 1 or "</html>" not in board.lower():
        raise ValueError("Missing or incomplete LGJobs vacancy count")
    root = ET.fromstring(feed)
    channel = root.find("channel")
    if (root.tag != "rss" or len(root.findall("channel")) != 1 or
            field(channel, "link").rstrip("/") != ROOT or field(channel, "title") != "Jobs"):
        raise ValueError("Unexpected LGJobs feed")
    items = channel.findall("item")
    if not items or len(items) != int(counts[0]):
        raise ValueError(f"Board advertises {counts[0]} vacancies but RSS returned {len(items)}. Coverage unknown.")
    rows = []
    paths = set()
    ids = set()
    for item in items:
        url = urlsplit(field(item, "link"))
        path = url.path.lower()
        if (url.scheme != "https" or url.netloc not in {HOST, "www.bigsplash.co.nz"}
                or not re.fullmatch(r"/job/[a-z0-9-]+/[a-z0-9-]+/[0-9]+", path)):
            raise ValueError("Unexpected job link")
        job_id = path.rsplit("/", 1)[1]
        if job_id in ids:
            raise ValueError("Duplicate job ID")
        ids.add(job_id)
        paths.add(path)
        closing = date.fromisoformat(field(item, "closingDate"))
        rows.append(dict(job_id=job_id, title=field(item, "title"), location=field(item, "location"),
                         job_type=field(item, "jobType"), closing_date=closing.isoformat(),
                         closing_date_passed=closing < today, url=ROOT + path))
    first_page = re.findall(r'<h2><a href="(/job/[^"]+)"', board)
    if not first_page or not set(first_page).issubset(paths):
        raise ValueError("LGJobs listing links and RSS disagree")
    if all(row["closing_date_passed"] for row in rows):
        raise ValueError("Stale feed. All advertised closing dates have passed.")
    return rows


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if c.isalnum())


def select(rows, args):
    for key in ("location", "job_type", "title"):
        value = getattr(args, key)
        if value is None:
            continue
        query = normal(value)
        if not query:
            raise InputError(f"Enter a non-empty {key}")
        if key == "title":
            rows = [r for r in rows if query in normal(r[key])]
        else:
            labels = {part.strip() for r in rows for part in r[key].split(",")}
            if query not in {normal(label) for label in labels}:
                raise InputError(f"Unknown {key} for this selection. Available: {', '.join(sorted(labels))}")
            rows = [r for r in rows if query in {normal(part) for part in r[key].split(",")}]
        if not rows:
            raise InputError("No matching title in the selected LGJobs listings")
    return rows


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=3_000_000)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    find = parser.add_subparsers(required=True).add_parser("find", help="read the current LGJobs feed")
    find.add_argument("--title", help="part of the advertised title")
    find.add_argument("--location", help="one location label, e.g. Nelson")
    find.add_argument("--job-type", help="exact employment type, e.g. Permanent Full Time")
    find.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        feed, board = fetch(FEED), fetch(BOARD)
        today = datetime.now(NZ).date()
        rows = parse(feed, board, today)
        selected = select(rows, args)
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        message = str(exc)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(FEED, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(FEED, OWNER)
    meta.update(board_url=BOARD, board_total=len(rows), matched=len(selected), paging_complete=True,
                today_nz=today.isoformat(), timezone="Pacific/Auckland", note=NOTE)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"{len(selected)} of {len(rows)} LGJobs listings | {today} NZ | {NOTE}")
        for row in selected:
            past = " (date passed)" if row["closing_date_passed"] else ""
            print(f"{row['title']} | {row['location']} | {row['job_type']} | "
                  f"closing date {row['closing_date']}{past}\n{row['url']}")
        print(OWNER, FEED, meta["retrieved_at"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
