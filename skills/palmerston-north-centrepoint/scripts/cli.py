#!/usr/bin/env python3
"""Read the 2027 programme or price categories at Centrepoint Theatre."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


ROOT = "https://www.centrepoint.co.nz"
SOURCES = {"season": "/2027-season", "add-ons": "/2027-add-ons", "prices": "/ticketing-info-2027"}
OWNER = "Centrepoint Theatre"
GROUPS = ["Adult", "Senior", "Tertiary Student", "High School Student", "Community Services Card"]


def shows(main, section):
    heading = "2027 " + section.upper()
    count = 5 if section == "season" else 2
    cards = re.split(r"<h4\b[^>]*>", main)
    if (heading not in clean(cards[0]) or len(cards) != count + 1
            or clean(main).count("MORE INFO") != count):
        raise ValueError("Unexpected show list")
    rows = []
    for card in cards[1:]:
        title, body = card.split("</h4>")
        paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body)]
        if len(paragraphs) < 2 or not paragraphs[0].startswith("by ") or not clean(title):
            raise ValueError("Missing show or date")
        start, end = [datetime.strptime(s + " 2027", "%d %B %Y").date()
                      for s in paragraphs[1].split(" - ")]
        if end < start:
            raise ValueError("Invalid run dates")
        link, = re.findall(r'<a href="(/[a-z0-9-]+)"[^>]*>\s*MORE INFO\s*</a>', body)
        rows.append(dict(show=clean(title), start=start.isoformat(), end=end.isoformat(), url=ROOT + link))
    if len({row["url"] for row in rows}) != count:
        raise ValueError("Duplicate show")
    return rows, "Published runs, including past dates. Individual sessions and availability unknown."


def prices(main):
    body, = re.findall(r"<h2[^>]*>.*?TICKET PRICES.*?</h2>(.*?)<h3[^>]*>.*?WAYS TO BOOK", main)
    lines = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body) if clean(p)]
    if (len(lines) != 14 or not lines[12].startswith("*Concession")
            or not lines[13].startswith("*Keep an eye")):
        raise ValueError("Unrecognised ticket table")
    rows = []
    for offset, label in ((0, "GENERAL"), (6, "FOR SPACE WARS IN 90 MINUTES")):
        if lines[offset] != label:
            raise ValueError("Changed price section")
        for i, group in enumerate(GROUPS, 1):
            amounts = re.fullmatch(re.escape(group) + r" \$(\d+(?:\.\d{2})?)(?: Early Bird \$(\d+(?:\.\d{2})?))?",
                                   lines[offset+i])
            if not amounts or bool(amounts[2]) != (i <= 2):
                raise ValueError("Changed concession or early bird price")
            rows.append(dict(section=label, ticket=group, nzd=float(amounts[1]),
                             early_bird_nzd=float(amounts[2]) if amounts[2] else None))
    early, = re.findall(r"EARLYBIRD PRICING (.+?) For current show times", clean(main))
    if "Booking fees may apply." not in clean(main):
        raise ValueError("Check booking conditions")
    return rows, " ".join(["NZD per ticket. Online booking fees may apply.", early, *lines[12:]])


def parse(page, section, now):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if now.year > 2027:
        raise ValueError("2027 season has ended")
    if page.count("</html>") != 1 or re.search(r"[?&]page=\d", page, re.I):
        raise ValueError("Incomplete or paged listing")
    empty_page.no_next_page(page)
    title, = re.findall(r"<title>(.*?)</title>", page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page)
    if "2027" not in title or OWNER not in title:
        raise ValueError("Wrong season")
    rows, warning = prices(main) if section == "prices" else shows(main, section)
    meta = provenance(ROOT + SOURCES[section], OWNER, licence="© Centrepoint Theatre", latest_data="2027")
    meta.update(total=len(rows), returned=len(rows), paging_complete=True, timezone="Pacific/Auckland",
                warning=warning + " Programme subject to change. Last update unknown.")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    url, owner = ROOT + SOURCES["season"], OWNER
    try:
        args = parser.parse_args(argv)
        url = ROOT + SOURCES[args.section]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.centrepoint.co.nz"}, timeout=12, max_bytes=800000, same_page=True)
        data = parse(page, args.section, nztime.now())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify Centrepoint listings: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Period", meta["latest_data"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        for row in data["results"]:
            if args.section == "prices":
                print(row["section"], row["ticket"], row["nzd"], "Early Bird",
                      row["early_bird_nzd"] if row["early_bird_nzd"] is not None else "unlisted")
            else:
                print(row["show"], row["start"], "to", row["end"], row["url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
