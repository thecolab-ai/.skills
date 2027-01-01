#!/usr/bin/env python3
"""Read Ministry provisional NZ road death tables, without individual crash records."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

OWNER = "Ministry for Cities, Environment, Regions and Transport"
BASE = "https://mot-analytics.gitlab.io/"
DAILY = BASE + "safety/fatals-reporting/HTML_publish_website.html"
HOLIDAY = BASE + "dev-sijin/annual_provisional_fatals/Holidays.html"
GROUPS = {"month": "Crash month", "role": "Role", "age": "Age group", "gender": "Gender", "road": "Road type"}
NOTE = ("Provisional deaths from NZ Police notifications, subject to revision. "
        "Counts are people, not crashes. Update time assumed Pacific/Auckland.")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok):
    if not ok:
        raise ValueError("Invalid report")


def content(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def section(body, level, title):
    heading = f"<h{level}>{title}</h{level}>"
    require(body.count(heading) == 1)
    return re.split(rf"<h[1-{level}]>", body.split(heading)[1], maxsplit=1)[0]


def region_key(name):
    return plain(name.replace("/", " "))


def daily(page, group, region):
    stamp = re.search(r"Updated on (\d{2}) ([A-Z][a-z]{2}) (\d{4}), (\d\d:\d\d [AP]M) "
                      r"with fatal crashes that were reported to us by the NZ Police\.", page)
    require(stamp and "Rows with all zero deaths or fatal crashes are omitted." in page)
    clock = datetime.strptime(stamp[4], "%I:%M %p")
    update = datetime(int(stamp[3]), MONTHS.index(stamp[2]) + 1, int(stamp[1]), clock.hour, clock.minute, tzinfo=NZ)
    body = section(page, 2, "By region" if region else "National")
    ytd = section(body, 3, "Deaths - year to date")
    period = f"01 Jan to {stamp[1]} {stamp[2]}"
    require(f"<h5>Deaths from {period} for each year.</h5>" in ytd)
    block = section(ytd, 4, GROUPS[group])
    widget, = re.findall(r'<div class="datatables [^"]+" id="([^"]+)"', block)
    (target, raw), = re.findall(r'<script type="application/json" data-for="([^"]+)">(.*?)</script>', block, re.S)
    require(widget == target)
    data = json.loads(raw)["x"]
    headers = re.findall(r"<th>([^<>]+)</th>", data["container"])
    labels = (["Region"] if region else []) + [GROUPS[group]] + (["Speed limit"] if group == "road" else [])
    years = headers[len(labels):]
    require(headers[:len(labels)] == labels and len(years) >= 2
            and years == [str(y) for y in range(update.year - len(years) + 1, update.year + 1)])
    columns = data["data"]
    require(isinstance(columns, list) and len(columns) == len(headers) and all(isinstance(c, list) for c in columns))
    *rows, total = zip(*columns, strict=True)
    n = len(labels)
    require(rows and total[:n] == ("Total",) + ("-",) * (n - 1))

    def count(value):
        return type(value) is int and value >= 0

    for column in columns[n:]:
        require(count(column[-1]))
        valid = [v for v in column[:-1] if count(v)]
        require(sum(valid) <= column[-1] if len(valid) < len(rows) else sum(valid) == column[-1])

    keys = Counter(r[:n] for r in rows if all(isinstance(x, str) for x in r[:n]))
    skipped, good = [], []
    for pos, row in enumerate(rows, 1):
        if (all(isinstance(x, str) and x.strip() and x != "Total" for x in row[:n])
                and keys[row[:n]] == 1 and all(map(count, row[n:]))):
            good.append(row)
        else:
            skipped.append(f"row {pos} (" + ", ".join(str(x) for x in row[:n]) + ")")
    require(good)
    rows = good
    if region:
        matches = {r[0] for r in rows if region_key(r[0]) == region_key(region)}
        require(matches or not skipped)
        if not matches:
            raise Invalid("No matching published region. All-zero rows can be omitted. Names: " +
                          ", ".join(sorted({r[0] for r in rows})))
        rows = [r for r in rows if r[0] in matches]
    results = [dict(labels=dict(zip(labels, r[:n])), deaths=dict(zip(years, r[n:]))) for r in rows]
    return update, results, dict(period=period + " in each year", skipped=skipped, breakdown=GROUPS[group],
                                 region=", ".join(sorted(matches)) if region else None,
                                 totals=dict(zip(years, map(sum, zip(*(r[n:] for r in rows))))),
                                 warning=NOTE + " All-zero rows omitted by source. Current day may be incomplete.")


def holiday_rows(table, years, skipped, group=None, summary=None):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(len(rows) == table.count("<tr") == table.count("</tr>") and len(rows) >= 2
            and "colspan" not in table and "rowspan" not in table)
    heading = [content(t) for t in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    labels = [group] if group else ["", "trend"]
    require(heading[:len(labels)] == labels and len(heading) >= len(labels) + 2)
    periods = heading[len(labels):]
    separator = "-" if years and "-" in periods[0] else "/"
    starts = [int(p.split(separator)[0]) for p in periods]
    require(starts == sorted(set(starts)) and all(1000 <= year <= 9999 for year in starts))
    require(periods == [f"{y}{separator}{y + 1}" if years else str(y) for y in starts])
    if summary:
        # Detail tables can omit national zero years and include an earlier Christmas.
        require(all(p in periods for p, n in summary["deaths"].items() if n))
        extra = set(periods) - set(summary["deaths"])
        first = int(next(iter(summary["deaths"]))[:4])
        require(not extra or (years and extra == {f"{first - 1}{separator}{first}"}))
    else:
        require(starts == list(range(starts[0], starts[0] + len(starts))))
    results, names = [], set()
    subtotals, incomplete = Counter(), set()
    for pos, row in enumerate(rows[1:], 1):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
        name = content(cells[0][1]) if cells else ""
        require(not name or name not in names)
        names.add(name)
        aligned = len(cells) == len(heading) == row.count("<td") == row.count("</td>")
        values = {}
        if aligned:
            for period, (_, value) in zip(periods, cells[len(labels):], strict=True):
                number = content(value)
                if re.fullmatch(r"[0-9]+", number):
                    values[period] = int(number)
        if summary:
            # Even a skipped row can contain readable counts for other years.
            subtotals.update(values)
            incomplete.update(set(periods) - values.keys())
        if not name or len(values) != len(periods):
            prefix = summary["holiday"] if summary else "Holiday"
            skipped.append(f"{prefix} row {pos} ({name or 'unknown'})")
            continue
        marked = []
        for period, (attrs, value) in zip(periods, cells[len(labels):], strict=True):
            colours = re.findall(r'(?<!-)color:\s*([^ !;"]+)', attrs + value, re.I)
            require(all(c in ("black", "red") for c in colours))
            if summary and "red" in colours:
                require(period in summary["marked_period_to_date"])
            if "red" in colours:
                require(period == periods[-1])
                marked.append(period)
        if summary:
            results.append(dict(holiday=summary["holiday"], labels={group.title(): name}, deaths=values,
                                marked_period_to_date=[p for p in summary["marked_period_to_date"] if p in values]))
        else:
            results.append(dict(holiday=name, deaths=values, marked_period_to_date=marked))
    if summary:
        for period, total in summary["deaths"].items():
            subtotal = subtotals[period]
            require(subtotal <= total if period in incomplete else subtotal == total)
    else:
        expected = {"Christmas - New Year"} if years else {"Easter", "Labour Weekend", "Matariki", "Sovereign’s Birthday"}
        require(len(rows) == len(expected) + 1 and names - {""} <= expected)
    return results


def holidays(page, group=None, region=None):
    times = set(re.findall(r"last update: (\d{4}-\d\d-\d\d \d\d:\d\d)", page))
    stamp, = times
    update = datetime.fromisoformat(stamp).replace(tzinfo=NZ)
    require("Holiday period fatalities" in page and "period to date figure" in page and "provisional" in page)
    pattern = r'<table class="table"[^>]*>(.*?)</table>'
    first, second, *_ = re.findall(pattern, page, re.S)
    skipped = []
    results = holiday_rows(first, True, skipped) + holiday_rows(second, False, skipped)
    require(results)
    for result in results:
        year = int(re.split(r"[-/]", list(result["deaths"])[-1])[0])
        require(year in (update.year, update.year - 1))
    info = dict(period="Official holiday periods as labelled", region=None, skipped=skipped,
                warning=NOTE + " Red figures are period to date. Holiday durations vary. "
                "No marking does not establish a final count.")
    if group:
        title = "Regions" if group == "region" else group.title()
        header = f'<h4 class="tabset">{title}</h4>'
        require(page.count(header) == 1)
        block = re.split(r"<h[1-4]\b", page.split(header)[1], maxsplit=1)[0]
        details = []
        for summary in results:
            holiday = summary["holiday"]
            christmas = holiday == "Christmas - New Year"
            tab = "Christmas" if christmas and group != "region" else holiday.removesuffix(" Weekend")
            table, = re.findall(pattern, section(block, 5, tab), re.S)
            details.extend(holiday_rows(table, christmas, skipped, group, summary))
        require(details)
        if region:
            details = [r for r in details if region_key(r["labels"]["Region"]) == region_key(region)]
            require(details or not skipped)
            if not details:
                raise Invalid("No matching published holiday region. Missing groups are unknown.")
            info["region"] = details[0]["labels"]["Region"]
        results = details
        info["breakdown"] = group.title()
        info["warning"] += " Missing groups or periods are unknown. Live markers follow the national summary."
    return update, results, info


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", choices=("ytd", "holidays"))
    parser.add_argument("--by", choices=[*GROUPS, "region"])
    parser.add_argument("--region", help="exact published region name")
    parser.add_argument("--json", action="store_true")
    url = HOLIDAY if "holidays" in argv else DAILY
    try:
        args = parser.parse_args(argv)
        holiday = args.report == "holidays"
        url = HOLIDAY if holiday else DAILY
        if holiday and (args.by not in (None, "region", "role", "gender")
                        or args.region is not None and args.by not in (None, "region")):
            raise Invalid("Choose one holiday breakdown: region, role or gender")
        if not holiday and args.by == "region":
            raise Invalid("Use ytd --region NAME to select a region")
        if args.region is not None and not region_key(args.region):
            raise Invalid("Supply a non-blank region")
        page = fetch_text(url, allowed_hosts={"mot-analytics.gitlab.io"}, timeout=15, max_bytes=5000000)
        require("</html>" in page and "\ufffd" not in page
                and not re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))""", page, re.I))
        if holiday:
            update, results, info = holidays(page, "region" if args.region else args.by, args.region)
        else:
            update, results, info = daily(page, args.by or "month", args.region)
        skipped = info["skipped"]
        info.update(skipped_count=len(skipped), partial=bool(skipped))
        if skipped:
            info["warning"] += f" Incomplete. Skipped {len(skipped)}: " + ", ".join(skipped) + "."
            if "totals" in info:
                info["warning"] += " Totals cover readable rows only."
        age = datetime.now(timezone.utc) - update
        require(age >= -timedelta(minutes=5))
        if age > timedelta(hours=36):
            info["warning"] += " Report is over 36 hours old. Current counts unknown."
        meta = provenance(url, OWNER, latest_data=update.isoformat())
        meta.update(info, unit="people", timezone="Pacific/Auckland", total=len(results), paging_complete=True)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return error_envelope(6, "Missing or changed provisional report. Death counts unknown.", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Updated", meta["latest_data"], meta["region"] or "National", meta["period"])
        print(meta["warning"])
        print(meta["total"], "readable rows in selection")
        for r in data["results"]:
            name = ", ".join(([r["holiday"]] if "holiday" in r else []) +
                             [f"{k} {v}" for k, v in r.get("labels", {}).items()])
            print(name, " | ".join(f"{p} {v}" + (" (to date)" if p in r.get("marked_period_to_date", []) else "")
                                   for p, v in r["deaths"].items()))
        if "totals" in meta:
            print("Readable subtotal" if meta["partial"] else "Total deaths", meta["totals"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
