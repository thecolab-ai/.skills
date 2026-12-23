#!/usr/bin/env python3
"""Read one Universities New Zealand national scholarship directory."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.universitiesnz.ac.nz"
BASE = f"https://{HOST}"
OWNER = "Universities New Zealand – Te Pōkai Tara"
NOTE = ("Directory only. Update date, current availability and application status unknown. "
        "No year assumed. Check the award page and regulations for applicable deadlines.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def key(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if c.isalnum())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def details(heading, body, today):
    title = clean(heading)
    links = re.findall(r'<a [^>]*href="([^"]+)"', heading)
    url = urljoin(BASE, html.unescape(links[0])) if links else None
    if (len(links) > 1 or (url and not url.startswith(BASE + "/"))
            or heading.count("<a ") != len(links) or not key(title) or not clean(body)):
        raise ValueError("Invalid scholarship name, body or link")
    lines = [clean(s) for s in re.split(r"<br\s*/?>|</(?:p|div)>", body)]
    schedule = []
    review = []
    dates = []
    for line in lines:
        if "under review" in line.casefold() or "not being offered" in line.casefold():
            review.append(line)
        elif re.fullmatch(r"Round \d+", line):
            schedule.append(line)
        elif re.match(r"Applications (?:open:|close:|will close on |for .+ will open on )", line):
            if line.endswith(":"):
                raise ValueError("Missing application date")
            schedule.append(line)
            for dated in re.findall(r"\b\d{1,2} [A-Za-z]+ \d{4}\b", line):
                dates.append(datetime.strptime(dated, "%d %B %Y").date())
    has_apply = "Apply online" in clean(body)
    if schedule or has_apply:
        opens = sum(" open" in s for s in schedule)
        closes = sum(" close" in s for s in schedule)
        rounds = sum(s.startswith("Round ") for s in schedule)
        if (not closes or (opens != closes and not (opens == 0 and closes == 1 and
                "two application rounds" in clean(body))) or (rounds and rounds != closes)):
            raise ValueError("Incomplete or changed application rounds")
    warnings = []
    if any(d < today for d in dates):
        warnings.append("Includes past dates. Do not roll these forward.")
    if not schedule and not review:
        warnings.append("No application window identified in the directory.")
    return dict(name=title, award_url=url, application_lines=schedule, review_notices=review, warnings=warnings)


def parse(body, level, today):
    path = "/scholarships/" + level + "-scholarships"
    if (f"<h1>{level.capitalize()} scholarships</h1>" not in body or "</html>" not in body or "\ufffd" in body
            or re.search(r'rel="next"|class="[^"]*pager|[?&]page=', body)):
        raise ValueError("Incomplete or paged scholarship listing")
    articles = re.findall(r'<article [^>]*about="' + re.escape(path) + r'"[^>]*>(.*?)</article>', body, re.S)
    if len(articles) != 1 or articles[0].count("<h2>Scholarships</h2>") != 1:
        raise ValueError("Unexpected scholarship directory")
    content = articles[0].split("<h2>Scholarships</h2>")[1]
    chunks = re.split(r'<h3[^>]*>(.*?)</h3>', content, flags=re.S)
    if (clean(chunks[0]) or len(chunks) // 2 != content.count("<h3")
            or any(clean(h) for h in re.findall(r'<h[12456][^>]*>(.*?)</h[12456]>', content, re.S))):
        raise ValueError("Changed scholarship headings")
    rows = []
    for title, block in zip(chunks[1::2], chunks[2::2]):
        if not clean(title) and not clean(block):
            continue
        rows.append(details(title, block, today))
    if not rows or len({key(r["name"]) for r in rows}) != len(rows):
        raise ValueError("Empty directory or duplicate scholarship")
    return rows


def run(argv):
    meta = provenance(BASE + "/scholarships-and-awards", OWNER, licence="Copyright Universities New Zealand")
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("level", choices=("undergraduate", "postgraduate"))
    parser.add_argument("--name", help="part of the name as listed")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not key(args.name):
            raise InvalidInput("Supply a non-empty scholarship name")
        meta["source_url"] = BASE + "/scholarships/" + args.level + "-scholarships"
        body = nzfetch.fetch_text(meta["source_url"], timeout=14, allowed_hosts={HOST}, max_bytes=500_000)
        rows = parse(body, args.level, datetime.now(NZ).date())
        selected = [r for r in rows if not args.name or key(args.name) in key(r["name"])]
        if not selected:
            raise InvalidInput("No matching name in this directory. Availability unknown.")
        meta.update(level=args.level, note=NOTE, total=len(rows), returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} {m['level']} entries • {NOTE}")
        for r in result["results"]:
            print("\n" + r["name"])
            for line in r["application_lines"] + r["review_notices"] + r["warnings"]:
                print(line)
            if r["award_url"]:
                print(r["award_url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
