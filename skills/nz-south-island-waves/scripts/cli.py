#!/usr/bin/env python3
"""Read the last six hours of raw South Island Waves measurements."""
import argparse
import html
import unicodedata
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
import math
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "southislandwaves.co.nz"
DIRECTORY = "https://southislandwaves.co.nz/wp-json/waves/v1/list?type=all"
DOWNLOAD = "https://southislandwaves.co.nz/wp-admin/admin-ajax.php?"
OWNER = "South Island Waves"
WARNING = ("Raw observations may contain spikes. Quality flags are as published, not interpreted. "
           "Coverage is partial. No navigation or safety guidance.")
REQUIRED = {"Time (UNIX/UTC)", "Timestamp (UTC)", "BuoyID", "buoy_id", "Hsig (m)", "Tp (s)",
            "Tm (s)", "Dp (deg)", "Dm (deg)", "QF_waves"}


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


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z")


def stations(data):
    if not isinstance(data, list):
        raise ValueError("Missing station directory")
    choices, skipped = [], []
    ids = Counter(r["id"] for r in data if isinstance(r, dict) and isinstance(r.get("id"), str))
    for pos, entry in enumerate(data, 1):
        try:
            if entry["is_enabled"] == "2" or entry["drifting"] == "1":
                continue
            if entry["download_enabled"] == "0" or entry["download_requires_details"] == "1":
                continue
            key, label = entry["id"], entry["web_display_name"]
            if (entry["is_enabled"] != "1" or entry["drifting"] != "0"
                    or entry["download_enabled"] != "1" or entry["download_requires_details"] != "0"
                    or not re.fullmatch(r"[0-9]{1,10}", key) or ids[key] != 1
                    or not isinstance(label, str) or not label.strip()):
                raise ValueError
            terms = entry["download_text"]
            if not isinstance(terms, str):
                raise ValueError
            choices.append(dict(id=key, station=label.strip(), terms=terms.strip() or None))
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
    if not choices and data:
        raise ValueError("No verifiable public buoy downloads")
    return choices, skipped


def number(raw, low, high):
    try:
        value = float(raw)
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def flag(value):
    return value if value and re.fullmatch(r"[0-9]{1,3}", value) else None


def observations(text, key, start, end):
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    fields = [k.strip() for k in next(reader, [])]
    if not REQUIRED.issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError("Missing or repeated wave CSV columns")
    data = [r for r in reader if r]
    times = Counter(r[fields.index("Time (UNIX/UTC)")] for r in data if len(r) > fields.index("Time (UNIX/UTC)"))
    results, skipped, odd_width = [], [], []
    for line, values in enumerate(data, 2):
        r = dict(zip(fields, values))
        try:
            epoch = int(r["Time (UNIX/UTC)"])
            instant = datetime.strptime(r["Timestamp (UTC)"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
            if (r["buoy_id"] != key or not r["BuoyID"].strip() or not start <= epoch <= end
                    or instant.timestamp() != epoch or times[str(epoch)] != 1):
                raise ValueError
            same_width = len(values) == len(fields)
            if not same_width:
                odd_width.append(line)
            # Some rows have extra, unlabelled trailing fields. Trust the common wave
            # columns before the verified buoy_id only. Never infer the SST position.
            if not same_width and any(fields.index(k) > fields.index("buoy_id") for k in REQUIRED):
                raise ValueError
            reading = dict(time_utc=stamp(epoch), device=r["BuoyID"],
                           significant_height_m=number(r["Hsig (m)"], 0, 100),
                           peak_period_s=number(r["Tp (s)"], 0, 300),
                           mean_period_s=number(r["Tm (s)"], 0, 300),
                           peak_from_deg=number(r["Dp (deg)"], 0, 360),
                           mean_from_deg=number(r["Dm (deg)"], 0, 360),
                           wave_flag=flag(r["QF_waves"]),
                           sea_surface_c=number(r.get("SST (degC)"), -5, 50) if same_width else None,
                           temperature_flag=flag(r.get("QF_sst")) if same_width else None)
            if reading["significant_height_m"] is None and reading["sea_surface_c"] is None:
                raise ValueError
            results.append(reading)
        except (ValueError, KeyError):
            skipped.append(line)
    if not data and text.endswith("\n"):
        return [], dict(total_rows=0, returned=0, skipped=[], skipped_count=0, width_mismatch=[],
                        gaps_after_utc=[], stale=False, latest_data=None)
    if not results:
        raise ValueError("No readable observations in the last six hours. Conditions unknown")
    results.sort(key=lambda r: r["time_utc"], reverse=True)
    gaps = [b["time_utc"] for a, b in zip(results, results[1:])
            if (datetime.fromisoformat(a["time_utc"][:-1]) - datetime.fromisoformat(b["time_utc"][:-1])
                ).total_seconds() > 5400]
    return results, dict(total_rows=len(data), returned=len(results), skipped=skipped, skipped_count=len(skipped),
                         width_mismatch=odd_width, gaps_after_utc=gaps,
                         stale=results[0]["time_utc"] < stamp(end-7200), latest_data=results[0]["time_utc"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", help="Unique part of station name or numeric download ID")
    parser.add_argument("--json", action="store_true")
    url = DIRECTORY
    meta = provenance(url, OWNER)
    try:
        query = parser.parse_args(argv).station.strip().casefold()
        if not plain(query):
            raise Invalid("Supply a station name or ID")
        entries, skipped = stations(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=12, max_bytes=300_000, same_page=True))
        found = [e for e in entries if (query == e["id"] if query.isdigit() else plain(query) in plain(e["station"]))]
        meta.update(skipped_directory_positions=skipped)
        if not entries:
            meta.update(returned=0, paging_complete=True, warning="No buoys listed. Conditions unknown. " + WARNING)
            return result_envelope([], meta)
        if not found and skipped:
            raise ValueError(f"No verified match. Unreadable directory positions {skipped}")
        if len(found) != 1:
            raise Invalid("Choose one eligible buoy from " +
                          ", ".join(e["id"] + " " + e["station"] for e in entries))
        entry = found[0]
        end = int(time.time())
        start = end - 21600
        url = DOWNLOAD + urlencode(dict(action="waf_rest_list_buoy_datapoints_csv", id=entry["id"],
                                        start=start, end=end))
        text = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        meta = provenance(url, OWNER, licence=entry["terms"])
        meta.update(station=entry["station"], station_id=entry["id"], directory_url=DIRECTORY,
                    skipped_directory_positions=skipped, start_utc=stamp(start), end_utc=stamp(end),
                    partial=True, warning=WARNING, paging_complete=True)
        if not text.strip():
            return error_envelope(5, "Empty buoy download. Conditions unknown", meta)
        rows, summary = observations(text, entry["id"], start, end)
        meta.update(summary)
        if not rows:
            meta["warning"] = "No observations listed for the last six hours. Conditions unknown. " + WARNING
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, f"{exc}. If unreachable try a home connection.", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m.get("station", "No station"), "|", m["source_url"], "| retrieved", m["retrieved_at"])
        print(OWNER, m.get("licence", "No station licence supplied"), m["warning"])
        if "total_rows" not in m:
            return 0
        print("{returned} readings from {total_rows} records in one file | skipped {skipped} | "
              "width changes {width_mismatch} | gaps after {gaps_after_utc} | "
              "skipped directory positions {skipped_directory_positions}".format(**m))
        if m["stale"]:
            print("Stale. Current conditions unknown.")
        for row in data["results"]:
            print("{time_utc} {device} | significant height {significant_height_m} m | peak {peak_period_s} s "
                  "from {peak_from_deg}° | mean {mean_period_s} s from {mean_from_deg}° | wave flag {wave_flag} "
                  "| SST {sea_surface_c} °C flag {temperature_flag}".format(
                      **{k: v if v is not None else "unknown" for k, v in row.items()}))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
