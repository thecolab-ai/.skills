#!/usr/bin/env python3
"""Read the Takapuna PumpHouse programme or one listed show's details."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "pumphouse.co.nz"
BASE = "https://" + HOST + "/whats-on/"
OWNER = "The PumpHouse Theatre"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
HIDDEN = re.compile(r"<(?:template|script|noscript|s|strike|del)\b|\bhidden\b|display\s*:\s*none|line-through|\ufffd", re.I)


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


def require(ok):
    if not ok:
        raise ValueError("Unverified programme")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def fetch(url):
    page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700000)
    retrieved = datetime.now(timezone.utc)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and not re.search(
        NEXT_REL + r"""|/page/\d|[?&]page=|load more|pagination""", page, re.I))
    graph, = re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    info, = [item for item in json.loads(graph)["@graph"] if item["@type"] == "WebPage"]
    kind = "dateModified" if "dateModified" in info else "datePublished"
    stamp = info[kind]
    require(info["url"] == url and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", stamp)
            and datetime.fromisoformat(stamp) <= retrieved)
    main, = re.findall(r'<main id="main">(.*?)</main>', page, re.S)
    return page, main, stamp, kind, retrieved


def season(raw):
    parts = re.split(r"\s*[-–]\s*", raw)
    require(len(parts) <= 2)
    end = datetime.strptime(parts[-1], "%d %B %Y").date()
    first = parts[0].split()
    start = datetime.strptime(" ".join(first + parts[-1].split()[len(first):]), "%d %B %Y").date()
    require(start <= end)
    return start, end


def programme(main, today):
    require('class="showgrid-a"' in main)
    cards = re.findall(r"<article\b.*?</article>", main, re.S)
    outside = re.sub(r"<article\b.*?</article>", "", main, flags=re.S)
    require(cards and not HIDDEN.search(outside) and not re.search(r'<article|</article|showtitle|/show/', outside))
    require(len(cards) == main.count("<article") == main.count("</article>"))
    parsed, skipped = [], []
    for pos, card in enumerate(cards, 1):
        title = f"Card {pos}"
        try:
            (url, name), = re.findall(r'<h2 class="showtitle"><a href="([^"]+)">(.*?)</a></h2>', card, re.S)
            title = text(name) or title
            require(text(name) and not HIDDEN.search(card) and card.count('class="showtitle"') == 1)
            raw, = re.findall(r'<div class="showdate">([^<]+)</div>', card)
            start, end = season(text(raw))
            match = re.fullmatch(re.escape(BASE) + "show/(" + SLUG + ")/", url)
            require(match or re.fullmatch("https://pumphouse[.]co[.]nz/" + SLUG + "/", url))
            subtitle = re.findall(r'<div class="playwright">(.*?)</div>', card, re.S)
            require(len(subtitle) <= 1)
            parsed.append(dict(title=title, subtitle=text(subtitle[0]) if subtitle else None, url=url,
                               show=match[1] if match else None, dates=text(raw), start=start.isoformat(),
                               end=end.isoformat(), ended=end < today))
        except ValueError:
            skipped.append(title)
    counts = Counter(row["url"] for row in parsed)
    skipped.extend(row["title"] for row in parsed if counts[row["url"]] > 1)
    rows = [row for row in parsed if counts[row["url"]] == 1]
    require(rows)
    return rows, skipped


def lines(raw, skipped=None):
    # Keep one line per printed price pair, including its unit or booking condition.
    def price_table(match):
        table = match[0]
        for pos, row in enumerate(re.findall(r"<tr>.*?</tr>", table, re.S), 1):
            cells = [text(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
            if (len(cells) != 2 or not cells[0] or not re.fullmatch(
                    r"\$\d+(?:\.\d{2})?(?: per booking)?|\d+(?:\.\d+)?%|Free", cells[1])):
                require(skipped is not None)
                skipped.append(f"Price row {pos}: " + (cells[0] if cells else "unreadable"))
                table = table.replace(row, "", 1)
        require("<tr>" in table)
        return table

    require(raw.count("<tr") == sum(t.count("<tr") for t in re.findall(r"<table\b.*?</table>", raw, re.S)))
    raw = re.sub(r"<table\b.*?</table>", price_table, raw, flags=re.S)
    require(raw.count("<td") == 2 * raw.count("<tr>") == raw.count("</td>"))
    require(raw.count("<tr") == raw.count("</tr>") == raw.count("<tr>"))
    split = re.split(r"<br\s*/?>|</(?:p|tr|h3)>", raw.replace("</td>", " </td>"), flags=re.I)
    values = [text(part) for part in split if text(part)]
    require(values)
    return values


def check_dates(dates, row, skipped):
    # A compact performance line omits the year. Test each year in the season.
    start, end = (datetime.fromisoformat(row[k]).date() for k in ("start", "end"))
    verified = []
    for pos, line in enumerate(dates, 1):
        match = re.match(r"([A-Za-z]{3}), ([A-Za-z]{3}) (\d+)\b", line)
        if not match:
            verified.append(line)
            continue
        weekday, month, day = match.groups()
        for year in range(start.year, end.year + 1):
            try:
                performance = datetime.strptime(f"{day} {month} {year:04}", "%d %b %Y").date()
            except ValueError:
                continue
            if start <= performance <= end and performance.strftime("%a") == weekday:
                verified.append(line)
                break
        else:
            skipped.append(f"Performance {pos}: {line} conflicts with season or weekday")
    require(any(re.search(r"\d", line) for line in verified))
    return verified


def show_information(description, warnings):
    info = {"runtime": None, "age_recommendation": None}
    age_notes = [text(p) for p in re.findall(r"<p>(.*?)</p>", description, re.S)
                 if not HIDDEN.search(p) and re.search(r"<strong>[^<]*workshop for adults \(\d+\+\)", p, re.I)]
    if age_notes:
        info["workshop_age_notes"] = age_notes
    boxes = re.findall(r'<div class="greybox notop nobot">\s*<h2>SHOW INFORMATION</h2>(.*?)</div>',
                       description, re.S)
    if not boxes:
        return info
    for key, label in (("runtime", "Runtime"), ("age_recommendation", "Age Recommendation")):
        matches = list(re.finditer(r'<p\b[^>]*><strong>' + label + r'</strong>\s*<br\s*/?>(.*?)</p>',
                                   boxes[0], re.S | re.I))
        if matches:
            if len(boxes) == len(matches) == 1 and not HIDDEN.search(matches[0][0]) and text(matches[0][1]):
                info[key] = text(re.sub(r"<br\s*/?>", " ", matches[0][1], flags=re.I))
            else:
                warnings.append(f"Could not verify {label}.")
    return info


def details(row, page, main, skipped):
    name, = re.findall(r'<h1 class="showtitle">(.*?)</h1>', page, re.S)
    require(text(name) == row["title"])
    before, marker, description = main.partition("<h2>How to get tickets</h2>")
    require(marker and not HIDDEN.search(before))
    description = re.sub(r"<(template|script|style|noscript)\b.*?</\1>", "", description, flags=re.I | re.S)
    (schedule, venue, prices), = re.findall(
        r'<h2>Dates and times</h2>\s*<div class="dates">(.*?)</div>\s*'
        r'<h2>Venue</h2>\s*<p>(.*?)</p>\s*<h2>Prices</h2>\s*<div class="prices">(.*?)</div>\s*$',
        before, re.S)
    require(text(venue) and "<h2" not in schedule + venue + prices)
    dates = check_dates(lines(schedule), row, skipped)
    charges = lines(prices, skipped)
    # A booking fee can be the only dollar amount left after a lost ticket table.
    fee_start = next((i for i, line in enumerate(charges)
                      if re.search(r"\b(?:additional fees|booking fee|card processing fee)\b", line, re.I)), len(charges))
    tickets, fees = charges[:fee_start], charges[fee_start:]
    require(any(re.search(r"\$[0-9]|\bfree\b", line, re.I) for line in tickets))
    if fees:
        require(any(re.search(r"\$[0-9]|[0-9]%", line) for line in fees))
    warnings = []
    # Outdoor seasons can include indoor performances. Keep the venue label
    # and flag exceptions without assigning them to particular dates.
    if "outdoor" in plain(text(venue)):
        paragraphs = [text(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", description, re.S)
                      if not HIDDEN.search(p)]
        if any(re.search(r"\bindoor (?:matin[eé]es?|shows?|performances?)\b", p, re.I) for p in paragraphs):
            warnings.append("The description also lists indoor performances. Check the venue for each date.")
        if any(re.search(r"\bweather\b.*?\bmoved? (?:inside|indoors)\b", p, re.I) for p in paragraphs):
            warnings.append("The description mentions a move indoors depending on the weather.")
    for age in re.findall(r"under (\d+)", text(prices), re.I):
        if re.search(r"\b" + age + r" and under\b", text(main), re.I):
            warnings.append(f"Prices say under {age}, description says {age} and under. Age cutoff unknown.")
    months = {datetime.fromisoformat(row[k]).strftime("%B") for k in ("start", "end")}
    for line in charges:
        if "preview" in line.casefold() and any(
                datetime(2000, m, 1).strftime("%B") in line and datetime(2000, m, 1).strftime("%B") not in months
                for m in range(1, 13)):
            warnings.append("Preview wording names a different month from the listed season. Applicability unknown.")
    return dict(venue=text(venue), dates_and_times=dates, prices_and_fees=charges, warnings=warnings,
                **show_information(description, warnings))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--title", help="Part of the listing title or subtitle")
    group.add_argument("--show", help="Show identifier from programme. Waits 10 seconds between pages.")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    url = BASE
    try:
        args = parser.parse_args(argv)
        term = plain(args.title or "")
        if args.title is not None and not any(c.isalnum() for c in term):
            raise Invalid("Supply title text")
        if args.show is not None and not re.fullmatch(SLUG, args.show):
            raise Invalid("Supply a listed show identifier")
        _, main, stamp, kind, retrieved = fetch(url)
        rows, skipped = programme(main, retrieved.astimezone(NZ).date())
        listed = len(rows) + len(skipped)
        selected = [r for r in rows if (term in plain(r["title"]) or term in plain(r["subtitle"]))
                    and (not args.show or args.show == r["show"])]
        if not selected and skipped:
            raise ValueError("An unreadable listing may match")
        if args.show and selected:
            row, = selected
            url = row["url"]
            time.sleep(10)  # PumpHouse robots.txt crawl delay.
            page, main, changed, field, taken = fetch(url)
            row.update(details(row, page, main, skipped), page_date=changed, date_field=field, retrieved_at=taken.isoformat())
        meta = provenance(BASE, OWNER, latest_data=stamp, retrieved_at=retrieved.isoformat())
        meta.update(date_field=kind, currency="NZD", timezone="Pacific/Auckland", listed=listed,
                    skipped=skipped, skipped_count=len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or any(r.get("warnings") for r in selected)),
                    match="matched" if selected else ("unknown" if skipped else "no match"),
                    warning="Page edits do not date the programme feed. Freshness unknown. Season ranges are not "
                            "daily schedules. No confirmation of availability, eligibility or final charges.")
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify PumpHouse data", provenance(url, OWNER))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
