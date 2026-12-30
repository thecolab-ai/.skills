#!/usr/bin/env python3
"""Read the NT waterfowl calendar by reserve or private land."""
import unicodedata
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


HOST = "nt.gov.au"
URL = f"https://{HOST}/leisure/hunting-and-shooting/magpie-geese-and-waterfowl/magpie-geese-and-waterfowl-season-dates"
OWNER = "Northern Territory Government"
LICENCE = "© Northern Territory Government. Restricted reuse. https://nt.gov.au/page/copyright-disclaimer-and-privacy"
NOTE = ("Published season only. Reserve closures differ. Permit, area and private land conditions apply. "
        "Current access, temporary closures and legal position unknown.")
ZONE = ZoneInfo("Australia/Darwin")
DATE = r"(\d{1,2} [A-Za-z]+ \d{4})\b"
CLOCK = r"((?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ap]m)"
MONTHS = ["August (private land only)", "September", "October", "November", "December", "January"]


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def closing(area, opening, clock, end, now):
    start = datetime.strptime(opening, "%d %B %Y").date()
    fmt = "%d %B %Y %I:%M%p" if ":" in clock else "%d %B %Y %I%p"
    stop = datetime.strptime(f"{end} {clock}", fmt).replace(tzinfo=ZONE)
    if stop.date() < start:
        raise ValueError("Closing before opening")
    record = dict(area=area, opening_date=start.isoformat(), closes_at=stop.isoformat())
    if stop <= now:
        record["warning"] = "Printed closing time has passed. Next season unknown."
    return record


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    page = re.sub(r"<(style|script)\b[^>]*>.*?</\1\s*>", " ", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page):
        raise ValueError("Incomplete calendar")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if modified > now.date():
        raise ValueError("Future page date")
    content, = re.findall(r"<h1>Magpie geese and waterfowl season dates</h1>(.*?)"
                          r"<h3>Waterfowl permit return</h3>", page, re.S)
    headings = ["Hunting season dates", "Hunting reserves", "Private land", "Hunting hours",
                "What you can hunt", "Daily bag limit"]
    parts = re.split(r"<h[23]>(" + "|".join(headings) + r")</h[23]>", content)
    if parts[1::2] != headings:
        raise ValueError("Changed season sections")
    intro, general, reserves, private, hours, species, bags = parts[::2]
    notice = text(intro + general)
    if ("hunting permit" not in notice or "parks pass" not in notice or "season will run from" not in notice
            or "permission from the landholder" not in text(private)):
        raise ValueError("Missing permit, season or private land notice")
    opening, = re.findall(r"open from " + DATE + " on the following reserves", text(reserves))
    entries = [text(x) for x in re.findall(r"<li>(.*?)</li>", reserves, re.S)]
    if len(entries) != 4 or reserves.count("<li") != len(entries):
        raise ValueError("Incomplete reserve list")
    area_count = len(entries) + 1  # Reserve listings plus the private land section.
    rows, skipped = [], []
    for number, line in enumerate(entries, 1):
        found = re.fullmatch(r"(.+ Reserve) \(closes " + CLOCK + " on " + DATE + r"\)", line)
        try:
            if not found:
                raise ValueError
            rows.append(closing(found[1], opening, found[2], found[3], now))
        except ValueError:
            skipped.append(line.split(" (")[0] or f"Reserve {number}")
    if not rows or len({r["area"] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate reserves")
    private_note = text(private)
    try:
        (area, start, clock, end), = re.findall(
            r"Hunting on (private land .*?) will open from " + DATE + " and closes at " + CLOCK + " on " + DATE,
            private_note)
        rows.append(closing(area, start, clock, end, now))
    except ValueError:
        skipped.append("Private land")
        private_note = "Private land dates unverified. Landholder permission required."
    entries = [text(x) for x in re.findall(r"<li>(.*?)</li>", hours, re.S)]
    if len(entries) != len(MONTHS) or hours.count("<li") != len(entries):
        raise ValueError("Incomplete hours")
    lines = []
    for month, line in zip(MONTHS, entries):
        if not line.startswith(month + " "):
            raise ValueError("Changed monthly hours")
        if not re.fullmatch(re.escape(month) + " - " + CLOCK + " to " + CLOCK + r"\.?", line):
            skipped.append(month + " hours")
            continue
        lines.append(line)
    if not lines:
        raise ValueError("No verifiable monthly hours")
    headers = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", species, re.S)]
    if headers != ["Scientific name", "Common name"] or species.count("<tr") != 9:
        raise ValueError("Changed species table")
    birds = []
    bodies = re.findall(r"<tr>(.*?)</tr>", species, re.S)[1:]
    if len(bodies) != 8:
        raise ValueError("Incomplete species table")
    for number, body in enumerate(bodies, 1):
        cells = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", body, re.S)]
        if len(cells) != 2 or not all(cells) or body.count("<td") != 2:
            skipped.append(next((v for v in cells if v), f"Species {number}"))
            continue
        birds.append(dict(scientific=cells[0], common=cells[1]))
    if not birds or any(len({r[key] for r in birds}) != len(birds) for key in ("scientific", "common")):
        raise ValueError("Missing or repeated species")
    if (bags.count("<li>") != 2 or not re.search(r"daily bag limit per hunter is: \d+ magpie geese \d+ waterfowl",
                                              text(bags))
            or not re.search(r"\d+ or more days.*maximum is \d+ magpie geese and \d+ other waterfowl", text(bags))):
        raise ValueError("Missing daily or away limits")
    info = dict(total=area_count, latest_data=stamp, timezone="Australia/Darwin", notice=notice,
                reserve_note=text(reserves.split("<ul")[0]), private_land=private_note,
                monthly_hours=lines, species=birds, bag_limits=text(bags), warning=NOTE)
    if skipped:
        info.update(skipped=skipped, skipped_count=len(skipped))
        info["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    if (now.date() - modified).days > 365:
        info["warning"] += " Page over a year old."
    return rows, info


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=600_000)
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", nargs="?", help="reserve or private land name substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.area) if args.area is not None else ""
        if args.area is not None and not term:
            raise Invalid("Enter an area or omit the filter")
        page = fetch_page(URL)
        rows, info = parse(page, datetime.now(ZONE))
        matches = [r for r in rows if term in plain(r["area"])]
        if not matches and term.endswith(" reserve"):
            # Allow the place name plus Reserve without its formal classification.
            matches = [r for r in rows if term == re.sub(
                r" (coastal|conservation|hunting) reserve$", " reserve", plain(r["area"]))]
        if not matches and info.get("skipped"):
            raise ValueError(info["warning"])
        if not matches:
            raise Invalid("No matching area. Dates unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Season unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(returned=len(matches), paging_complete=True, **info)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], LICENCE)
        print("Modified", meta["latest_data"], "(zone unspecified) | NT dates and hours ACST")
        print(len(matches), "of", meta["total"], "areas |", info["warning"])
        print(info["notice"])
        for row in matches:
            print(row["area"], row["opening_date"], "to", row["closes_at"], row.get("warning", ""))
        print(info["private_land"])
        print(" | ".join(info["monthly_hours"]))
        print(" | ".join(f"{r['common']} ({r['scientific']})" for r in info["species"]))
        print(info["bag_limits"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
