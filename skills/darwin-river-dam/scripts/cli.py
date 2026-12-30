#!/usr/bin/env python3
"""Read one dated Darwin River Dam storage percentage from Power and Water."""
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.powerwater.com.au/about/what-we-do/water-supply/darwin-water-supply/darwin-river-dam"
OWNER = "Power and Water Corporation"
LICENCE = "Private use only. See https://www.powerwater.com.au/disclaimer"
ACST = timezone(timedelta(hours=9, minutes=30))
NOTE = ("Published percentage of capacity for a Darwin date (ACST). Time of measurement, "
        "live storage, spill and flood conditions unknown. Dates may be missing or repeated.")


# This parser reads one page. Reject evidence of a continuation.
PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])"""
    r"""|\bhref\s*=\s*["']?\?page=[1-9]\d*\b""", re.I
)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(page, today):
    if PAGING.search(page):
        raise ValueError("Paged dam readings")
    if ('Darwin River Dam level</h2>' not in page or "Current dam capacity" not in page
            or not re.search(r'id="current-amount">\s*%</div>', page) or "</html>" not in page):
        raise ValueError("Missing or incomplete dam capacity widget")
    block, = re.findall(r'var requestResponsvariable\s*=\s*(\{.*?\})\s*;\s*</script>', page, re.S)
    series = json.loads(block)["PWCDamLevels"]
    recent, older = series["Levels"], series["previousLevels"]
    if not isinstance(recent, list) or len(recent) != 3 or not isinstance(older, list) or not older:
        raise ValueError("Missing recent or historical dam readings")
    levels, skipped, incomplete = {}, [], set()
    for name, rows in (("Levels", recent), ("previousLevels", older)):
        valid = 0
        for index, row in enumerate(rows, 1):
            stamp = row.get("date") if isinstance(row, dict) else None
            try:
                day = date.fromisoformat(stamp)
                value = row["level"]
                if (isinstance(row["damid"], bool) or row["damid"] != 1
                        or row["damName"] != "Darwin River Dam" or day > today
                        or day.isoformat() != stamp or not re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}", value)):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                skipped.append(f"{name} #{index} ({stamp or 'undated'})")
                if isinstance(stamp, str):
                    incomplete.add(stamp)
                continue
            levels.setdefault(day, []).append(value)
            valid += 1
        if not valid and len(rows) > 1:
            raise ValueError(f"No usable readings in {name}")
    section = page.split('Darwin River Dam level</h2>', 1)[1].split('var requestResponsvariable', 1)[0]
    alerts = [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())
              for s in re.findall(r'role="alert">(.*?)</div>', section, re.S)]
    if len(alerts) != section.count('role="alert"') or not all(alerts):
        raise ValueError("Incomplete alert in dam widget")
    return levels, alerts, skipped, incomplete


def reading(day, readings, incomplete):
    conflict = len(set(readings)) > 1
    row = dict(date=day.isoformat(), capacity_percent=None if conflict else float(readings[0]),
               published_percentages=readings, conflicting=conflict)
    if row["date"] in incomplete:
        row.update(capacity_percent=None, incomplete=True)
    return row


def lookup(args, page, now):
    levels, alerts, skipped, incomplete = parse(page, now.date())
    latest = max(levels)
    day = args.date or latest
    meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=latest.isoformat(), retrieved_at=now.isoformat())
    meta.update(earliest_data=min(levels).isoformat(), total_readings=sum(map(len, levels.values())),
                listed_dates=len(levels), matched_readings=len(levels.get(day, [])), paging_complete=True,
                alerts=alerts, note=NOTE)
    if (now.date() - latest).days > 2:
        meta["note"] = f"Latest entry {latest} is over two days old. " + NOTE
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta["note"] += (f" Skipped {len(skipped)} unreadable readings: " + ", ".join(skipped)
                         + ". Dates and counts refer to usable readings only.")
    if day not in levels:
        if skipped:
            return error_envelope(6, f"Cannot verify {day}. {meta['note']}", meta)
        return error_envelope(2, f"{day} is absent from the published chart "
                                 f"({meta['earliest_data']} to {latest}). Capacity unknown", meta)
    if args.date is None:
        # Match calendar dates directly. Fixed chart offsets drift over gaps and duplicates.
        meta["previous_years"] = [
            reading(d, levels[d], incomplete) for d in sorted(levels, reverse=True)
            if (d.month, d.day) == (day.month, day.day) and day.year - d.year in (1, 2)
        ]
    return result_envelope([reading(day, levels[day], incomplete)], meta)


def print_reading(row):
    label = "unknown, conflicting entries " if row["conflicting"] else ""
    if row.get("incomplete") and not row["conflicting"]:
        label = "unknown, incomplete entries "
    values = ", ".join(v + "%" for v in row["published_percentages"])
    print(f"Darwin River Dam · {row['date']} · {label}{values}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", type=date.fromisoformat, help="published date YYYY-MM-DD (default latest)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={"www.powerwater.com.au"}, timeout=18, max_bytes=3000000)
        if final.partition("#")[0].removesuffix("/") != SOURCE:
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        data = lookup(args, page, datetime.now(ACST))
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Dam data unavailable: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc) if code == 2 else f"Check dam widget: {exc}"
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        for alert in data["meta"].get("alerts", []):
            print("Source alert:", alert, file=sys.stderr)
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        for alert in meta["alerts"]:
            print("Source alert:", alert)
        print_reading(row)
        for previous in meta.get("previous_years", []):
            print_reading(previous)
        print(f"{meta['matched_readings']} of {meta['total_readings']} readings · "
              f"{meta['listed_dates']} dates · latest {meta['latest_data']}")
        print(meta["note"])
        print(f"{OWNER} · {SOURCE} · retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
