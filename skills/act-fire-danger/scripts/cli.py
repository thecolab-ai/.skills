#!/usr/bin/env python3
"""Read the ACT Emergency Services Agency fire danger forecast for Canberra."""
import argparse
import html
import unicodedata
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

SOURCE = "https://esa.act.gov.au/"
OWNER = "ACT Emergency Services Agency"
LICENCE = "No open licence identified for the homepage forecast"
ZONE = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
RATINGS = {"moderate", "high", "extreme", "catastrophic", "no rating"}
NOTICE = ("Issue time unknown. Forecasts may change or lag. "
          "Fire bans, warnings and permits are separate.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(block, name):
    values = re.findall(r'<div class="fire-danger-display__' + name + r'">([^<]+)</div>', block)
    if (block.count(f'class="fire-danger-display__{name}"') != 1
            or len(values) != 1 or not values[0].strip()):
        raise ValueError(f"Missing or duplicate {name}")
    return values[0].strip()


def day_arg(value):
    key = plain(value)
    if key in ("today", "tomorrow", "day after tomorrow") or key in map(str.lower, WEEKDAYS):
        return key
    if re.fullmatch(r"\d{4} \d\d \d\d", key):
        try:
            return date.fromisoformat(key.replace(" ", "-"))
        except ValueError:
            pass
    raise InputError("Use today, tomorrow, day after tomorrow, a weekday or YYYY-MM-DD")


def target_day(key, today):
    if isinstance(key, date):
        return key
    relative = {"today": 0, "tomorrow": 1, "day after tomorrow": 2}
    if key in relative:
        return today + timedelta(days=relative[key])
    return today + timedelta(days=(WEEKDAYS.index(key.title()) - today.weekday()) % 7)


def dated(block, day, offset):
    try:
        return (field(block, "date-day-name") == (WEEKDAYS[day.weekday()] if offset else "Today")
                and field(block, "date-day-number") in {str(day.day), f"{day.day:02}"}
                and field(block, "date-month") == MONTHS[day.month - 1])
    except ValueError:
        return False


def forecast(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r'rel\s*=\s*["\x27]?next\b', page, re.I):
        raise ValueError("Incomplete or paginated page")
    links = re.findall(r'<a ([^>]*)class="fire-danger-display__date-link">(.*?)</a>', page, re.S)
    if len(links) != 4 or page.count('class="fire-danger-display__date-link"') != 4:
        raise ValueError("Expected one four-day ACT forecast")
    marker = 'class="fire-danger-display__date-forecast"'
    if page.count(marker) != sum(block.count(marker) for _, block in links):
        raise ValueError("Undated rating outside the ACT forecast links")
    # Require three independent date labels to anchor the calendar, even across New Year.
    starts = [today - timedelta(days=i) for i in range(4)]
    candidates = [start for start in starts if sum(
        dated(block, start + timedelta(days=i), i) for i, (_, block) in enumerate(links)) >= 3]
    if len(candidates) != 1:
        raise ValueError("Stale or inconsistent ACT forecast dates")
    start = candidates[0]
    rows, skipped = [], []
    for offset, (attrs, block) in enumerate(links):
        day = start + timedelta(days=offset)
        try:
            if not dated(block, day, offset):
                raise ValueError("Inconsistent date label")
            rating = field(block, "date-forecast")
            state = rating.casefold().replace(" ", "-")
            expected = f'href="/be-emergency-ready/fire-danger-ratings?watermelon-state={state}#watermelon"'
            if rating.casefold() not in RATINGS or attrs.strip() != expected:
                raise ValueError("Unknown or inconsistent ACT rating")
            if offset == 0 and field(page, "today-risk-text") != rating:
                raise ValueError("Conflicting ACT ratings for today")
        except ValueError as exc:
            skipped.append(dict(date=day.isoformat(), reason=str(exc)))
            continue
        rows.append(dict(date=day.isoformat(), fire_danger=rating))
    if not rows:
        raise ValueError("No verifiable ACT ratings")
    return rows, start, skipped


def parse(page, today):
    page = visible_html(page)
    return forecast(page, today)[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", type=day_arg, help="Canberra day, weekday or YYYY-MM-DD (default all four days)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={"esa.act.gov.au"}, timeout=12, max_bytes=2000000)
        if final != SOURCE:
            raise ValueError("Redirect changed the ACT forecast page")
        page = raw.decode("utf-8-sig")
        retrieved = datetime.now(timezone.utc)
        today = retrieved.astimezone(ZoneInfo(ZONE)).date()
        rows, start, skipped = forecast(page, today)
        end = start + timedelta(days=3)
        selected = rows
        if args.day:
            target = target_day(args.day, today)
            if target < today or target > today + timedelta(days=3):
                raise InputError(f"{target} is outside the four-day Canberra forecast window")
            selected = [r for r in rows if r["date"] == target.isoformat()]
            if not selected:
                raise ValueError(f"No verified rating for {target}")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, retrieved_at=retrieved.isoformat())
        meta.update(time_zone=ZONE, territory="ACT", issue_time=None, forecast_start=start.isoformat(),
                    forecast_end=end.isoformat(), total=4, returned=len(selected),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, warning=NOTICE)
        if start != today:
            meta["warning"] += " Stale forecast block. Check the printed dates and confirm current ratings with ESA."
        return result_envelope(selected, meta)
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        prefix = "network error: " if code in (4, 5) else ""
        return error_envelope(code, prefix + str(exc), provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {SOURCE} | retrieved {meta['retrieved_at']}")
        print(f"ACT fire danger | {meta['returned']} of {meta['total']} days | Canberra dates ({ZONE})")
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], "unverified days", *meta["skipped"])
        for row in data["results"]:
            print(row["date"], row["fire_danger"])
        print(meta["warning"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
