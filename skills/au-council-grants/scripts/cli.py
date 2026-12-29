#!/usr/bin/env python3
"""Read one council's public SmartyGrants round index."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

PORTALS = {
    "sydney": ("City of Sydney", "https://cityofsydney.smartygrants.com.au/"),
    "melbourne": ("City of Melbourne", "https://melbourne.smartygrants.com.au/"),
    "brisbane": ("Brisbane City Council", "https://brisbane.smartygrants.com.au/"),
    "adelaide": ("City of Adelaide", "https://cityofadelaide.smartygrants.com.au/"),
    "perth": ("City of Perth", "https://perth.smartygrants.com.au/"),
}
OFFSETS = {"AWST": 8, "ACST": 9.5, "ACDT": 10.5, "AEST": 10, "AEDT": 11}
CURRENT = '<h2 id="sgCurrentRounds">Current Rounds</h2>'
UPCOMING = re.compile(r'<div class="chooseformheader">\s*<h2 id="sgUpcomingRounds">Upcoming Rounds</h2>\s*</div>')
CARD = re.compile(
    r'<div class="chooseform">\s*'
    r'<h3><a href="/([\w.-]+)"( aria-labelledby="sgUpcomingRounds")?>([^<]+)</a></h3>\s*'
    r'<div class="sg-indent">\s*<div>([^<]+)</div>\s*'
    r'(?:<div>([^<]+)</div>\s*)?'
    r'<div><a href="/\1">Find out more about [^<]+</a></div>\s*</div>\s*</div>'
)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def city_key(value):
    name = plain(value)
    return next((key for key, (title, _) in PORTALS.items() if plain(title) == name), name)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def instant(text):
    """Use the printed zone, including when a deadline falls outside today's DST period."""
    match = re.fullmatch(
        r"(midnight \(end of day\)|\d{1,2}:\d{2}[ap]m) (\d{1,2} [A-Za-z]+ \d{4}) \(([A-Z]+)\)\.", text
    )
    if not match or match[3] not in OFFSETS:
        raise ValueError("Unrecognised submission date or time zone")
    clock, day, zone = match.groups()
    if clock.startswith("midnight"):
        stamp = datetime.strptime(day, "%d %B %Y") + timedelta(days=1)
    else:
        stamp = datetime.strptime(day + " " + clock, "%d %B %Y %I:%M%p")
    return stamp.replace(tzinfo=timezone(timedelta(hours=OFFSETS[zone])))


def parse(page, city, now, skipped=None, empty=None):
    page = visible_html(page, keep_scripts=True)
    if skipped is None:
        skipped = []
    council, url = PORTALS[city]
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (f"<h1>{council}</h1>" not in page
            or not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r'(?i)rel\s*=\s*["\']?next\b|[?&](?:amp;)?page=|pagination', page)):
        raise ValueError("Unexpected council, incomplete page or pagination")
    if CURRENT not in page:
        sections = re.findall(r'<main id="main-content" tabindex="-1">(.*?)</main>', page, re.S)
        if len(sections) != 1:
            raise ValueError("Missing or repeated council listing")
        visible = re.sub(r"<script\b.*?</script>", "", sections[0], flags=re.S)
        message = f"<p>There are no rounds available for {council} at the moment.</p>"
        if (re.findall(r"<h1\b[^>]*>(.*?)</h1>", visible, re.S) == [council]
                and not re.search(r"unavailable|unable to load|error loading", visible, re.I)
                and visible.count("<h2>Rounds</h2>") == 1
                and visible.split("<h2>Rounds</h2>")[1].strip() == message
                and not re.search(r'chooseform|sg-indent|sgUpcomingRounds|sgCurrentRounds', visible)):
            return []
        raise ValueError("Cannot verify the council's round index")
    if page.count(CURRENT) != 1:
        raise ValueError("Ambiguous current rounds")
    listing, end, tail = page.split(CURRENT)[1].partition("<script")
    sections = UPCOMING.split(listing)
    after = re.sub(r"<script\b.*?</script>", "", end + tail.split("</main>", 1)[0], flags=re.S)
    if (re.search(r"unavailable|unable to load|error loading", after, re.I)
            or page.count('class="sg-indent"') != listing.count('class="sg-indent"')):
        raise ValueError("Unexpected content after round index")
    if not end or "</main>" not in tail or len(sections) > 2:
        raise ValueError("Round index changed or truncated")

    rows = []
    for upcoming, section in enumerate(sections):
        remaining = section.strip()
        if not remaining and empty is not None:
            empty.append("upcoming" if upcoming else "current")

        while remaining:
            # Isolate a complete card before interpreting its submission lines.
            block = re.match(r'<div class="chooseform">.*?</div>\s*</div>\s*</div>', remaining, re.S)
            if not block or block[0].count('class="chooseform"') != 1:
                raise ValueError("Unexpected round markup or missing submission information")
            remaining = remaining[block.end():].strip()
            card = CARD.fullmatch(block[0])
            if not card:
                heading = re.search(r"<h3>(.*?)</h3>", block[0], re.S)
                name = html.unescape(re.sub(r"<[^>]*>", "", heading[1])).strip() if heading else ""
                skipped.append(name or f"round {len(rows) + len(skipped) + 1}")
                continue
            path, label, title, opening, closing = card.groups()
            title, opening = html.unescape(title).strip(), html.unescape(opening).strip()
            closing = html.unescape(closing).strip() if closing is not None else None
            if not title or path in (".", "..") or bool(label) != bool(upcoming):
                skipped.append(title or path)
                continue
            try:
                if upcoming:
                    prefix = f"Submissions for the {title} will open at "
                    if not opening.startswith(prefix):
                        raise ValueError
                    start = instant(opening[len(prefix):])
                    if start <= now:
                        raise ValueError
                elif opening != "Submissions are now open.":
                    raise ValueError
                if closing is not None:
                    if not closing.startswith("Submissions close "):
                        raise ValueError
                    finish = instant(closing.removeprefix("Submissions close "))
                    if finish <= now or (upcoming and finish <= start):
                        raise ValueError
            except (ValueError, OverflowError):
                skipped.append(title)
                continue
            rows.append(dict(section="upcoming" if upcoming else "current", title=title,
                             opening=opening, closing=closing, url=url + path))
    # Never choose a deadline by document order when valid cards share a URL.
    counts = Counter(row["url"] for row in rows)
    skipped.extend(row["title"] for row in rows if counts[row["url"]] > 1)
    rows = [row for row in rows if counts[row["url"]] == 1]
    if not rows and not skipped:
        raise ValueError("Missing round cards and no verified empty notice")
    if len(rows) + len(skipped) != page.count('class="chooseform"'):
        raise ValueError("Unparsed round outside the index")
    return rows


def read_text(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts=[urlsplit(url).hostname], timeout=10, max_bytes=2_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def main(argv=None, *, now=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("city", choices=PORTALS, type=city_key)
    parser.add_argument("--find", help="match all words in the round title")
    parser.add_argument("--json", action="store_true")
    council, url = PORTALS["sydney"]
    try:
        args = parser.parse_args(argv)
        council, url = PORTALS[args.city]
        terms = plain(args.find).split()
        if args.find is not None and not terms:
            raise InputError("Supply round title words")
        page = read_text(url)
        skipped, empty = [], []
        rows = parse(page, args.city, now or datetime.now(timezone.utc), skipped, empty)
        if skipped and not rows:
            raise ValueError(f"No verifiable rounds. Skipped {len(skipped)} rounds: " + ", ".join(skipped))
        total = len(rows) + len(skipped)
        if terms and rows:
            rows = [r for r in rows if all(t in plain(r["title"]) for t in terms)]
            if not rows:
                if skipped:
                    raise ValueError(f"Cannot verify match. Skipped {len(skipped)} rounds: " + ", ".join(skipped))
                raise InputError("No matching title on this index. Try fewer words.")
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        if "--json" in argv:
            payload = error_envelope(code, message, provenance(url, council),
                                     retry_after=getattr(exc, "retry_after", None))
            print(json.dumps(payload))
        else:
            print(f"{url} — {message}", file=sys.stderr)
        return code

    meta = provenance(url, council)
    meta.update(total=total, returned=len(rows), paging_complete=True, pages=1,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not rows and not skipped:
        meta["notice"] = "No rounds listed. Check with the council for other funding."
    elif empty:
        meta["notice"] = "No " + empty[0] + " rounds listed. Check with the council for other funding."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{council} — {len(rows)} rounds returned — {url} — {meta['retrieved_at']}")
        if "notice" in meta:
            print(meta["notice"])
        if skipped:
            print(f"Skipped {len(skipped)} stale or inconsistent listings. Availability unknown:", ", ".join(skipped))
        for row in rows:
            print(f"\n[{row['section']}] {row['title']}\n{row['opening']}",
                  row["closing"] or "Closing date unknown.", row["url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
