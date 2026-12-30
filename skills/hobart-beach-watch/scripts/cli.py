#!/usr/bin/env python3
"""Read the in-season Beach Watch table and sample dates on the DEP map."""
import argparse
import unicodedata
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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def site_key(value):
    return plain(re.sub(r"[()]", " ", value))


def matches_site(site, term):
    name = site_key(site)
    # "Nutgrove west" and "Nutgrove Beach (west)" refer to the same end.
    return term in name or term in re.sub(r" beach (?=north$|south$|east$|west$|mid$)", " ", name)


def map_samples(page, today):
    markers = {}
    for popup in re.findall(r'var marker_beach\d+ = [^\n]*?\.bindPopup\("([^"\n]+)"\);', page):
        try:
            name = text(single(r"<h4>(.*?)</h4>", popup))
        except ValueError:
            continue
        if not name or name in markers:
            markers[name] = None
            continue
        try:
            forecast = text(single(r"Forecast for today</strong> <span class='value'>(.*?)</span>", popup))
            grade = text(single(r"Long-term rating</strong> <span class='value'>(.*?)</span>", popup))
            result = text(single(r"Latest result</strong> <span class='value'>(.*?)</span>", popup))
        except ValueError:
            markers[name] = None
            continue
        labels = re.findall(r"Based on samples on ([^.]+)\.", popup)
        try:
            sampled = datetime.strptime(labels[0], "%d %b %Y").date() if len(labels) == 1 else None
        except ValueError:
            sampled = None
        markers[name] = None if sampled and sampled > today else (forecast, grade, result, sampled)
    return markers


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = []
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Missing or incomplete Beach Watch page")
    if today.month not in (12, 1, 2, 3) or "The RWQ season is now open" not in text(page):
        raise ValueError("No verified in-season Beach Watch data")
    count = int(single(r"tests water quality at (\d+) swimming sites", page))
    timestamp = single(r'<h2>Beach Watch <span class="subdued">([^<]+)</span></h2>', page)
    day = datetime.strptime(timestamp, "%d %B %Y").date()
    season_start = today.replace(year=today.year - (today.month != 12), month=12, day=1)
    if not season_start <= day <= today:
        raise ValueError(f"Forecast date {day} outside this season through today in Hobart")
    table = single(r'id="table-beach">[^<]*<button[^>]*>[^<]*</button>\s*'
                   r'<table class="in-season">(.*?)</table>', page)
    head, body = single(r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>", table)
    if text(head) != "Location Long-term rating Weekly sample result Pollution forecast for today":
        raise ValueError("Unexpected Beach Watch headings")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    markers = map_samples(page, today)
    if not count or len(rows) != count or page.count("var marker_beach") > count:
        raise ValueError("Site count mismatch between DEP table, map and stated total")
    results = []
    cells = [[text(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in rows]
    names = []
    for row, values in zip(rows, cells):
        # A short row may start with a grade instead of the location.
        has_location = len(values) == 4 or row.lstrip().startswith('<td class="location"')
        names.append(values[0] if values and has_location else "")
    for number, (site, values, row) in enumerate(zip(names, cells, rows), 1):
        marker = markers.get(site)
        if (not site or len(values) != 4 or row.count("<td") != 4 or row.count("</td>") != 4
                or names.count(site) != 1 or not marker):
            skipped.append(site or f"table row {number}")
            continue
        _, grade, result, forecast = values
        prediction, rating, sample, sampled = marker
        if (prediction.removeprefix("Pollution ").casefold(), rating, sample) != (forecast.casefold(), grade, result):
            skipped.append(site)
            continue
        grade = grade if grade in ("Good", "Fair", "Poor", "N/A") else None
        result = result if result in ("Pass", "Retest", "Fail", "N/A") else None
        forecast = forecast if forecast in ("Likely", "Possible", "Unlikely", "N/A") else None
        results.append(dict(site=site, long_term_rating=grade, weekly_result=result,
                            sample_date=sampled.isoformat() if sampled else None, forecast_date=day.isoformat(),
                            pollution_forecast=forecast))
    if not any(r["long_term_rating"] or r["weekly_result"] or r["pollution_forecast"] for r in results):
        raise ValueError("No readable Beach Watch labels")
    return results, day.isoformat()


def fetch_page():
    body, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={"www.derwentestuary.org.au"}, timeout=12, max_bytes=500_000,
                                         expect_json=False)
    if final.partition("#")[0].removesuffix("/") != SOURCE.removesuffix("/"):
        raise ValueError("Unexpected Beach Watch redirect")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="part of a Beach Watch site name")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        term = site_key(args.site or "")
        if args.site is not None and not term:
            raise InputError("Supply a site name")
        zone = ZoneInfo(ZONE)
        page = fetch_page()
        today = datetime.now(zone).date()
        skipped = []
        rows, forecast_date = parse(page, today, skipped)
        listed = len(rows) + len(skipped)
        unknown = [f"{r['site']} ({key.replace('_', ' ')})" for r in rows
                   for key in ("long_term_rating", "weekly_result", "pollution_forecast", "sample_date")
                   if r[key] is None]
        if args.site:
            rows = [r for r in rows if matches_site(r["site"], term)]
            if not rows and skipped:
                raise ValueError("Incomplete listing. Unverified sites include " + ", ".join(skipped))
            if not rows:
                raise InputError("No matching swimming site. Conditions unknown.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=forecast_date)
        warning = NOTE
        if skipped:
            warning = f"Skipped {len(skipped)} unverified sites: " + ", ".join(skipped) + ". " + warning
        if unknown:
            warning = f"Fields unknown ({len(unknown)}): " + ", ".join(unknown) + ". " + warning
        if meta["latest_data"] != today.isoformat():
            warning = f"Past forecast for {meta['latest_data']} only. Today's forecast unknown. " + warning
        meta.update(partial=bool(unknown or skipped), unknown_count=len(unknown), timezone=ZONE,
                    skipped_count=len(skipped), skipped_sites=skipped, listed=listed, returned=len(rows),
                    paging_complete=True, warning=warning)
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
            print(f"{OWNER} | {len(rows)} of {listed} swimming sites | {ZONE}\n{warning}")
            for r in rows:
                print(f"{r['site']} | Pollution forecast {r['forecast_date']}: {r['pollution_forecast'] or 'unknown'} | "
                      f"Weekly sample {r['sample_date'] or 'date unknown'}: {r['weekly_result'] or 'unknown'} | Long term: {r['long_term_rating'] or 'unknown'}")
            print(SOURCE, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
