#!/usr/bin/env python3
"""Read the in-season Beach Watch table and sample dates on the DEP map."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.derwentestuary.org.au/beach-watch/"
OWNER = "Derwent Estuary Program"
ZONE = "Australia/Hobart"
LICENCE = "Copyright Derwent Estuary Program. Non-commercial reproduction unless authorised."
NOTE = ("Forecasts are predictions. Samples are historical and may be more than a week old. "
        "No safety assessment. See DEP for warnings, including after heavy rain and near drains.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def map_samples(page, today):
    markers = {}
    for popup in re.findall(r'var marker_beach\d+ = [^\n]*?\.bindPopup\("([^"\n]+)"\);', page):
        name = text(single(r"<h4>(.*?)</h4>", popup))
        forecast = text(single(r"Forecast for today</strong> <span class='value'>(.*?)</span>", popup))
        grade = text(single(r"Long-term rating</strong> <span class='value'>(.*?)</span>", popup))
        result = text(single(r"Latest result</strong> <span class='value'>(.*?)</span>", popup))
        label = single(r"Based on samples on ([^.]+)\.", popup)
        sampled = datetime.strptime(label, "%d %b %Y").date()
        if not name or name in markers or sampled > today:
            raise ValueError("Invalid map entry or sample date")
        markers[name] = (forecast, grade, result, sampled)
    if len(markers) != page.count("var marker_beach"):
        raise ValueError("Incomplete map results")
    return markers


def parse(page, today):
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Missing or incomplete Beach Watch page")
    if today.month not in (12, 1, 2, 3) or "The RWQ season is now open" not in text(page):
        raise ValueError("No verified in-season Beach Watch data")
    count = int(single(r"tests water quality at (\d+) swimming sites", page))
    timestamp = single(r'<h2>Beach Watch <span class="subdued">([^<]+)</span></h2>', page)
    day = datetime.strptime(timestamp, "%d %B %Y").date()
    if day != today:
        raise ValueError(f"Forecast date {day} does not match today in Hobart")
    table = single(r'id="table-beach">[^<]*<button[^>]*>[^<]*</button>\s*'
                   r'<table class="in-season">(.*?)</table>', page)
    head, body = single(r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>", table)
    if text(head) != "Location Long-term rating Weekly sample result Pollution forecast for today":
        raise ValueError("Unexpected Beach Watch headings")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    markers = map_samples(page, today)
    if not count or len(rows) != count or len(markers) != count or body.count("<td") != count * 4:
        raise ValueError("Site count mismatch between DEP table, map and stated total")
    results = []
    for row in rows:
        site, grade, result, forecast = map(text, re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S))
        if (site not in markers or grade not in ("Good", "Fair", "Poor", "N/A")
                or result not in ("Pass", "Retest", "Fail", "N/A")
                or forecast not in ("Likely", "Possible", "Unlikely", "N/A")):
            raise ValueError("Unknown or duplicate site or unexpected label")
        prediction, rating, sample, sampled = markers.pop(site)
        if (prediction.removeprefix("Pollution ").casefold(), rating, sample) != (forecast.casefold(), grade, result):
            raise ValueError("Beach Watch map and table disagree")
        results.append(dict(site=site, long_term_rating=grade, weekly_result=result,
                            sample_date=sampled.isoformat(), forecast_date=day.isoformat(),
                            pollution_forecast=forecast))
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="part of a Beach Watch site name")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.site is not None and not args.site.strip():
            raise InputError("Supply a site name")
        zone = ZoneInfo(ZONE)
        page = nzfetch.fetch_text(SOURCE, allowed_hosts={"www.derwentestuary.org.au"}, timeout=12, max_bytes=500_000)
        rows = parse(page, datetime.now(zone).date())
        listed = len(rows)
        if args.site:
            rows = [r for r in rows if args.site.strip().casefold() in r["site"].casefold()]
            if not rows:
                raise InputError("No matching swimming site. Conditions unknown.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=rows[0]["forecast_date"])
        meta.update(timezone=ZONE, listed=listed, returned=len(rows), paging_complete=True, warning=NOTE)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified Beach Watch data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} of {listed} swimming sites | {ZONE}\n{NOTE}")
            for r in rows:
                print(f"{r['site']} | Pollution forecast {r['forecast_date']}: {r['pollution_forecast']} | "
                      f"Weekly sample {r['sample_date']}: {r['weekly_result']} | Long term: {r['long_term_rating']}")
            print(SOURCE, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
