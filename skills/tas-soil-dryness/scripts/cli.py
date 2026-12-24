#!/usr/bin/env python3
"""Read daily Tasmanian rain, Soil Dryness Index and Forest Drought Factor observations."""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

SOURCE = "https://www.fire.tas.gov.au/fire-danger-rating/drought-sdi-table/"
PUBLISHER = "Tasmania Fire Service"
CREDIT = "© Tasmania Fire Service. Issued by the Bureau of Meteorology, Hobart."
LICENCE = "Personal non-commercial use only. No redistribution."
NOTICE = ("Rain to 9am and Soil Dryness Index (SDI) in mm. Forest Drought Factor (DF) is unitless. "
          "Station names may be shortened by the source. Observations only. No fire danger forecasts.")
COUNT = 84
ZONE = "Australia/Hobart"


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


def parse(html, now):
    if (html.count("<PRE>") != 1 or "</html>" not in html or "\ufffd" in html or
            re.search(r"""rel=['"]next""", html, re.I)):
        raise ValueError("Missing or paged TFS bulletin")
    body, = re.findall(r"<PRE>(.*?)</PRE>", html, re.S)
    lines = [line.rstrip() for line in body.splitlines() if line.strip()]
    if len(lines) != 6 + COUNT:
        raise ValueError("Unexpected TFS station count")
    header = [" ".join(s.split()) for s in lines[:6]]
    if header[1:] != ["* Issued by the Bureau of Meteorology, Hobart *", "Station Rain SDI Forest",
                      "to 9am mm DF", "mm", "------------------------ ------ --------- ------"]:
        raise ValueError("Changed observation columns")
    stamp = re.fullmatch(r"[*]{5} SOIL DRYNESS INDEX [*]{5} for 9am (\d{1,2}) / (\d{1,2}) / (\d{4})", header[0])
    if not stamp:
        raise ValueError("Missing 9am date")
    day, month, year = map(int, stamp.groups())
    observed = date(year, month, day)
    yesterday = observed == now.date() - timedelta(days=1)
    if observed > now.date() or (observed == now.date() and now.hour < 9):
        raise ValueError("Future TFS daily table")
    rows = []
    for index, line in enumerate(lines[6:], 1):
        station = line[:24].strip()
        fields = [line[a:b].strip() for a, b in ((25, 31), (32, 41), (42, 48))]
        if (len(line) != 48 or not station or any(line[i] != " " for i in (24, 31, 41))
                or not all(re.fullmatch(r"[0-9]+\.[0-9]", s) for s in fields)):
            raise ValueError("Missing or shifted station measurement")
        rain, sdi, df = map(float, fields)
        rows.append(dict(station=station, source_row=index, rain_to_9am_mm=rain,
                         soil_dryness_index_mm=sdi, forest_drought_factor=df))
    labels = Counter(r["station"].casefold() for r in rows)
    for row in rows:
        row["ambiguous_label"] = labels[row["station"].casefold()] > 1
    return observed.isoformat(), yesterday, rows


def lookup(args):
    if args.station is not None and not plain(args.station):
        raise InputError("Supply station text")
    page = nzfetch.fetch_text(SOURCE, timeout=15, allowed_hosts={"www.fire.tas.gov.au"}, max_bytes=700000)
    now = datetime.now(ZoneInfo(ZONE))
    day, yesterday, rows = parse(page, now)
    selected = rows
    if args.station:
        selected = [r for r in rows if plain(args.station) in plain(r["station"])]
        if not selected:
            raise InputError("No matching station label on this daily table")
    warning = ("Previous day only. " if yesterday else "") + NOTICE
    if day < now.date().isoformat() and (not yesterday or now.hour >= 12):
        warning += " Stale observations. Current readings unknown."
    if any(row["ambiguous_label"] for row in selected):
        warning += " Repeated station label. Keep each marked row separate. Station identity unknown."
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=day)
    meta.update(total=len(rows), returned=len(selected), paging_complete=True, attribution=CREDIT,
                warning=warning,
                previous_day=yesterday, observation_time="09:00", time_zone=ZONE, zone_assumed=True)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="substring of the printed station name")
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['returned']} of {meta['total']} station rows | {meta['latest_data']} 9am (Hobart time assumed)")
        print(f"Retrieved {meta['retrieved_at']} | {SOURCE}")
        print(CREDIT, LICENCE, meta["warning"], sep="\n")
        for r in payload["results"]:
            flag = " (ambiguous label)" if r["ambiguous_label"] else ""
            print(f"Row {r['source_row']} {r['station']}{flag} | rain {r['rain_to_9am_mm']} mm | SDI {r['soil_dryness_index_mm']} mm | "
                  f"forest DF {r['forest_drought_factor']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
