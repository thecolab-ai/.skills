#!/usr/bin/env python3
"""Read the 2027 Hamilton Arts Festival lineup."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Hamilton Arts Festival"
HOME = "https://hamiltonartsfestival.co.nz/"
LINEUP = HOME + "events-2027"
NOTE = ("2027 lineup. Preserve separate days. Update time, session details, "
        "ticket availability and cancellations unknown. External links unverified.")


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


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=["hamiltonartsfestival.co.nz"], timeout=14, max_bytes=700000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or requested.query != landed.query):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def fetch(url):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", fetch_page(url), flags=re.I | re.S)
    relations = re.findall(r'''\srel\s*=\s*("[^"]*"|'[^']*'|[^\s/>]+)''', page, re.I)
    has_next = any("next" in rel.strip("\"'").lower().split() for rel in relations)
    if "</html>" not in page or "\ufffd" in page or "w-pagination-next" in page or has_next:
        raise ValueError("Incomplete or paged festival site")
    return page


def event(card):
    title, = re.findall(r'<h3 [^>]+>([^<]+)</h3>', card)
    category, = re.findall(r'<div fs-list-field="category"(?: class="w-dyn-bind-empty")?>([^<]*)</div>', card)
    flag, = re.findall(r'<div class="event-flag"><div[^>]*>([^<]*)</div>', card)
    link, = re.findall(r'<a href="([^"]*)" class="event-link w-inline-block">', card)
    button, = re.findall(r'<a href="([^"]*)" class="button w-button">', card)
    if not plain(title) or link != button:
        raise ValueError("Missing title or inconsistent event links")
    if link != "#" and not re.fullmatch(r"https://haftokk-premier\.eventfinda\.co\.nz//?2027/[\w-]+/hamilton", link):
        raise ValueError("Unexpected event link")
    dates = []
    for raw in re.findall(r'<div fs-list-field="dates">([^<]+)</div>', card):
        day = datetime.strptime(raw + " 2027", "%a %d %b %Y").date()
        if day.strftime("%a") != raw[:3]:
            raise ValueError("Date and weekday disagree")
        dates.append(day.isoformat())
    if not dates or len(set(dates)) != len(dates) or len(dates) != card.count('class="event-date-item '):
        raise ValueError("Incomplete or repeated dates")
    summaries = re.findall(r'<div class="text-size-small">([^<]*)</div>', card)
    description = html.unescape(summaries[0]).strip() if len(summaries) == 1 and plain(summaries[0]) else None
    return dict(title=html.unescape(title).strip(), category=html.unescape(category).strip() or None,
                dates=sorted(dates), flag=html.unescape(flag).strip() or None,
                listing_url=None if link == "#" else link, description=description)


def parse(page, home, skipped):
    total, = re.findall(r'\b(\d+) EVENTS<br', home)
    if ">2027 Lineup</h1>" not in page or "</main>" not in page:
        raise ValueError("Missing 2027 lineup")
    cards = page.split("</main>")[0].split('class="event-item w-dyn-item"')[1:]
    if not cards and re.search(r"event-link|event-date-item|unable to load|failed to load|unavailable", page, re.I):
        raise ValueError("Unverified empty lineup")
    if int(total) != len(cards):
        raise ValueError("Lineup disagrees with advertised event count")
    rows = []
    seen = set()
    for index, card in enumerate(cards, 1):
        try:
            row = event(card)
            if row["title"] in seen:
                raise ValueError("Repeated event title")
        except ValueError:
            heading = re.search(r'<h3[^>]*>([^<]+)</h3>', card)
            name = html.unescape(heading[1]).strip() if heading else ""
            skipped.append(name or f"Event #{index}")
            continue
        seen.add(row["title"])
        rows.append(row)
    if cards and not rows:
        raise ValueError("No verifiable lineup cards")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", help="One listed day, YYYY-MM-DD in 2027")
    parser.add_argument("--category", help="Exact printed category, case insensitive")
    parser.add_argument("--title", help="Part of the show title")
    parser.add_argument("--search", help="Phrase in the title or festival description")
    parser.add_argument("--json", action="store_true")
    url = LINEUP
    skipped = []
    try:
        args = parser.parse_args(argv)
        if args.on is not None:
            try:
                day = datetime.strptime(args.on, "%Y-%m-%d").date()
                if day.year != 2027 or day.isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD in 2027")
        if any(s is not None and not plain(s) for s in (args.title, args.category, args.search)):
            raise Invalid("Supply nonblank filters")
        title, category, search = map(plain, (args.title, args.category, args.search))
        listed = parse(fetch(LINEUP), fetch(HOME), skipped)
        total = len(listed) + len(skipped)
        rows = [r for r in listed if (not args.on or args.on in r["dates"])
                and (not category or category == plain(r["category"]))
                and (not title or title in plain(r["title"]))]
        if search:
            # Missing summaries only prevent a decision when the title doesn't match.
            skipped.extend(r["title"] for r in rows if not r["description"] and search not in plain(r["title"]))
            rows = [r for r in rows if search in plain(r["title"]) or search in plain(r["description"])]
        if total and not rows:
            if skipped:
                raise ValueError("Cannot verify a match with unreadable events")
            raise Invalid("No matching 2027 events on the checked lineup cards.")
        latest = max((r["dates"][-1] for r in listed), default=None)
        warning = NOTE
        if not total:
            warning += " No events listed. Programme unknown."
        elif skipped:
            warning += f" Skipped {len(skipped)}: {', '.join(skipped)}."
        elif datetime.now(NZ).date().isoformat() > latest:
            warning = "Historical lineup. " + warning
        missing = [r["title"] for r in rows if not r["description"]]
        if missing:
            warning += f" Description unavailable for: {', '.join(missing)}."
        meta = provenance(url, OWNER, latest_data=None if skipped else latest)
        meta.update(advertised_count_url=HOME, listed=total, returned=len(rows),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    partial=True, warning=warning, time_zone="Pacific/Auckland")
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify 2027 lineup: {exc}"
        meta = provenance(url, OWNER)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
            msg += f". Skipped {len(skipped)}: {', '.join(skipped)}"
        result = error_envelope(code, msg, meta, retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print(warning)
        for r in rows:
            print(r["title"], r["category"] or "Category unknown", ", ".join(r["dates"]),
                  *([r["flag"]] if r["flag"] else []), r["listing_url"] or "Link unknown", sep=" | ")
            if r["description"]:
                print(" ", r["description"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
