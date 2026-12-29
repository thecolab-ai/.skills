#!/usr/bin/env python3
"""Read public skating hours and admission prices at Dunedin Ice Stadium."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://www.dunedinicestadium.co.nz/"
OWNER = "Dunedin Ice Stadium"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Friday Night Disco", "Saturday", "Sunday"]
HOURS = "Public Skate Hours"
PRICES = "Public Skate Admission Prices"
NOTE = ("Published panels only. Year, update date, current operation, unlisted periods "
        "and price validity unknown. Do not infer openings from gaps.")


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


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).replace("\u200b", "").split())


def panels(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ('rel="canonical" href="' + URL.rstrip("/") + '"' not in page or "</html>" not in page
            or "\ufffd" in page or "page-numbers" in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next(?=[\s>]))""", page, re.I)):
        raise ValueError("Incomplete or unexpected venue page")
    parts = re.findall(r'data-testid="richTextElement">(.*?)</div>', page, re.S)
    blocks = [[clean(line) for line in re.findall(r"<(?:p|h[1-6])\b.*?</(?:p|h[1-6])>", part, re.S)]
              for part in parts]
    if not blocks:
        raise ValueError("Missing venue panels")
    return blocks


def section(blocks, start, stop):
    first, = [i for i, block in enumerate(blocks) if block and block[0].startswith(start)]
    last, = [i for i, block in enumerate(blocks) if block and block[0].startswith(stop)]
    if last <= first:
        raise ValueError("Missing or reordered venue information")
    return blocks[first:last]


def session(value):
    key = plain(value).rstrip(".")
    aliases = {plain(d[:3]): d for d in DAYS if " " not in d}
    aliases.update(tues="Tuesday", thur="Thursday", thurs="Thursday", disco="Friday Night Disco")
    return aliases.get(key, key.title())


def equipment(blocks):
    for heading, content in zip(blocks, blocks[1:]):
        if heading == ["We Provide"]:
            return [s for s in re.split(r"(?<=[.!?])\s+", " ".join(content))
                    if re.search(r"\b(?:helmets?|hire skates|skating aids?)\b", s, re.I)]
    return []


def prices(blocks, skipped):
    header, labels, rates = section(blocks, PRICES, "Getting Here")
    if (header != [PRICES] or len(labels) != len(rates) or len(labels) < 3 or rates[1] != ""
            or not labels[0].startswith("Preschool") or not labels[1].startswith("(Must be accompanied")
            or len(set(labels)) != len(labels)):
        raise ValueError("Changed price columns")
    labels = [labels[0] + " " + labels[1], *labels[2:]]
    rates = [rates[0], *rates[2:]]
    rows = []
    for i, (label, rate) in enumerate(zip(labels, rates), 1):
        if not label or not re.fullmatch(r"\$\d+(?:\.\d\d)?(?:pp)?", rate):
            skipped.append(label or f"Admission row {i}")
        else:
            rows.append(dict(admission=label, price=rate))
    return rows


def hours(blocks, today, day, skipped=None):
    # Check that yearless Monday-Sunday labels are plausible around retrieval.
    # Return only the venue's labels, never an inferred year.
    monday = today - timedelta(days=today.weekday())
    window = {}
    for w in range(-5, 6):
        start = monday + timedelta(weeks=w)
        end = start + timedelta(days=6)
        window[f"{start.day} {start:%b} - {end.day} {end:%b}"] = w
    schedule = section(blocks, HOURS, "Upcoming Stick & Puck")
    rows, notes, weeks = [], [], []
    if skipped is None:
        skipped = []
    listed = 0
    while schedule:
        block = schedule.pop(0)
        if not block:
            raise ValueError("Empty hours panel")
        span = block[0].removeprefix(HOURS).strip()
        if len(block) == 1 and span in window:
            if weeks and window[span] <= window[weeks[-1]]:
                raise ValueError("Repeated or reversed weeks")
            weeks.append(span)
            continue
        if block == DAYS:
            if not weeks or listed != (len(weeks) - 1) * len(DAYS):
                raise ValueError("Week label and hours disagree")
            times = schedule.pop(0)
            if len(times) != len(DAYS):
                raise ValueError("Incomplete hours")
            listed += len(times)
            for label, period in zip(DAYS, times):
                if period != "CLOSED":
                    try:
                        start, end = period.split(" - ")
                        if not all(re.fullmatch(r"\d{1,2}:\d{2}[ap]m", t, re.I) for t in (start, end)):
                            raise ValueError("Malformed session times")
                        if datetime.strptime(start, "%I:%M%p") >= datetime.strptime(end, "%I:%M%p"):
                            raise ValueError("Reversed session times")
                    except ValueError:
                        skipped.append(f"{weeks[-1]} {label}")
                        continue
                rows.append(dict(week=weeks[-1], session=label, hours=period))
            continue
        if (len(block) != 1 or not 20 <= len(block[0]) <= 400 or "@" in block[0]
                or not re.search(r"\b(?:closed|reopen|opening hours|closure)\b", block[0], re.I)):
            raise ValueError("Unknown note, date range or weekday layout")
        notes.append(block[0])
    if not weeks or listed != len(weeks) * len(DAYS):
        raise ValueError("Stale or incomplete public skate hours")
    if window[weeks[-1]] < 0:
        notes.append("All posted weeks appear to be past. Current hours unknown.")
    return [r for r in rows if not day or r["session"].startswith(day)], listed, notes


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["www.dunedinicestadium.co.nz"], timeout=14, max_bytes=2000000,
                                         expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected venue redirect")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--prices", action="store_true", help="Admission price panel instead of hours")
    options.add_argument("--day", type=session, choices=DAYS, help="Weekday, abbreviation or Friday Night Disco")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        page = fetch_page(url)
        blocks = panels(page)
        skipped = []
        if args.prices:
            rows = prices(blocks, skipped)
            total, notes = len(rows) + len(skipped), []
        else:
            rows, total, notes = hours(blocks, datetime.now(NZ).date(), args.day, skipped)
        if not rows:
            raise ValueError("No verifiable selected rows. Skipped " + ", ".join(skipped))
        meta = provenance(url, OWNER)
        meta.update(listed=total, returned=len(rows), paging_complete=True, partial=True,
                    skipped_count=len(skipped), skipped=skipped, equipment=equipment(blocks),
                    warning=NOTE, notices=notes, time_zone="Pacific/Auckland", currency="NZD")
        result = result_envelope(rows, meta)
    except (ValueError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify skating panel: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(rows)}/{total} | Pacific/Auckland | NZD")
        print(NOTE)
        if skipped:
            print(f"Skipped {len(skipped)}:", ", ".join(skipped))
        for notice in notes + meta["equipment"]:
            print(notice)
        for row in rows:
            print(*row.values(), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
