#!/usr/bin/env python3
"""Read daily flow map entries for the Murrumbidgee regulated river."""
import html, re, unicodedata
import argparse
from datetime import date, datetime
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://waterinsights.waternsw.com.au/api/water-source/v2/11982/river-flow-rate"
OWNER = "WaterNSW"
CREDIT = "© State of New South Wales through WaterNSW"
SOURCE = "Murrumbidgee Regulated River"
# The map response has no declared count. Verify the complete reach roster.
REACHES = {
    "400000141", "400000142", "4000001431", "4000001432", "4000001441", "4000001442",
    "400000145", "400000146", "4000001471", "4000001472", "400000148", "400000149",
    "400000150", "400000151", "400000152", "400000153", "400000154", "400000155",
    "400000156", "400000157", "400000158", "400000159", "400000160", "400000610",
    "900000600", "900000620", "900000630",
}
NOTE = ("WaterInsights map rates in megalitres per day. Observation time and quality unknown. "
        "Reaches may share a value. Do not sum. No flood or safety assessment.")


class Invalid(Exception):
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


def reach_text(value):
    # The published map uses different spellings on adjoining sections.
    value = re.sub(r"\bwagga wagga\b", "wagga", plain(value))
    value = re.sub(r"\bcarrathoo\b", "carrathool", value)
    value = re.sub(r"\bgogeldri\b", "gogeldrie", value)
    value = re.sub(r"\bpuckawidegee\b", "puckawidgee", value)
    return re.sub(r"\bck\b", "creek", value)


def matches_reach(row, term, fragment):
    if term.isdecimal():
        return term == row["reach_id"]
    if fragment in plain(row["reach_name"]):
        return True
    name = reach_text(row["reach_name"])
    return term in name or term == name.replace(" to ", " ")


def parse(data, today, skipped=None):
    if not isinstance(data, dict) or set(data) != {"water_sources"}:
        raise ValueError("Unexpected map response or pagination")
    system = data["water_sources"]
    if (system["water_sources_id"] != 11982 or system["water_source_name"] != SOURCE
            or set(system) != {"water_sources_id", "water_source_name", "resources"}
            or not isinstance(system["resources"], list)):
        raise ValueError("Wrong river system or changed map fields")
    records = system["resources"]
    if len(records) != len(REACHES):
        raise ValueError("Incomplete or changed reach list")
    if skipped is None:
        skipped = []
    rows = []
    remaining = REACHES.copy()
    for pos, rec in enumerate(records, 1):
        key = rec.get("reach_id") if isinstance(rec, dict) else None
        name = rec.get("reach_name") if isinstance(rec, dict) else None
        label = f"{key or 'row ' + str(pos)} ({name or 'unnamed'})"
        if not isinstance(key, str) or not key:
            skipped.append(label)
            continue
        if key not in remaining:
            raise ValueError("Repeated or unexpected reach")
        remaining.remove(key)
        try:
            if (set(rec) != {"reach_id", "reach_name", "flow_rate", "date"}
                    or not isinstance(name, str) or not plain(name)):
                raise ValueError("Changed fields or missing name")
            rate = rec["flow_rate"]
            if type(rate) not in (int, float) or not math.isfinite(rate) or rate < 0:
                raise ValueError("Invalid rate")
            day = date.fromisoformat(rec["date"])
            if day > today or day.isoformat() != rec["date"]:
                raise ValueError("Invalid date")
        except (ValueError, TypeError, OverflowError):
            skipped.append(label)
            continue
        rows.append(dict(rec, unit="ML/d", stale=(today-day).days > 1))
    if not rows:
        raise ValueError("No verifiable reaches")
    return rows


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reach", help="part of reach name or complete reach ID")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = reach_text(args.reach)
        if args.reach is not None and (not term or (term.isdecimal() and term != args.reach.strip())):
            raise Invalid("Supply a reach name or ID")
        body, _, final = nzfetch.fetch_bytes(URL, timeout=16, max_bytes=70_000, expect_json=True,
                                              accept="application/json,*/*",
                                              allowed_hosts={"waterinsights.waternsw.com.au"})
        if final != URL:
            raise ValueError("Redirected flow feed")
        skipped = []
        rows = parse(json.loads(body.decode("utf-8")), datetime.now(ZoneInfo("Australia/Sydney")).date(), skipped)
        fragment = plain(args.reach)
        matches = [r for r in rows if matches_reach(r, term, fragment)]
        if not matches and not skipped:
            raise Invalid("Unknown reach. Omit --reach to see names and IDs")
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(water_source=SOURCE, total=len(REACHES), returned=len(matches), paging_complete=True,
                    note=NOTE, stale=any(r["stale"] for r in matches))
        if skipped:
            meta.update(partial=True, skipped=skipped, skipped_count=len(skipped))
            meta["note"] += f" Skipped {len(skipped)} unreadable reaches: " + ", ".join(skipped)
            if not matches:
                return error_envelope(6, "No verified match in partial data. " + meta["note"], meta)
        meta["latest_data"] = max(r["date"] for r in matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify WaterInsights reaches: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(CREDIT, URL, "retrieved", m["retrieved_at"])
        print(SOURCE, m["returned"], "of", m["total"], "reaches")
        print(m["note"])
        for r in data["results"]:
            print(r["reach_id"], r["reach_name"], r["date"], r["flow_rate"], r["unit"],
                  "(stale)" if r["stale"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
