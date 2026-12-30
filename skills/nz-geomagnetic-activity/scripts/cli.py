#!/usr/bin/env python3
"""Read one MANA station's half-hour H30 index for non-commercial reference."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://solartsunami.otago.ac.nz/data/"
PUBLISHER = "University of Otago Space Physics Group"
STATIONS = {"awa": "Awarua", "swa": "Swampy", "eyr": "Eyrewell",
            "qua": "Quartz Range", "bst": "Black Stump", "don": "Donnelly"}
TERMS = ("Non-commercial reference only. Do not publish or disseminate these quicklook products. "
         "Thanks to C. J. Rodger, A. T. Hendry and the University of Otago Space Physics Group "
         "for developing and maintaining MANA through the MBIE-funded Solar Tsunami project.")
HALF_HOUR = timedelta(minutes=30)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


class BadReading(ValueError):
    pass


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def stamp(when):
    return when.isoformat().replace("+00:00", "Z")


def parse(text, now, last):
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0] != "Date\tTime\tH30value":
        raise ValueError("Missing MANA station H30 columns")
    readings, skipped, conflicts = {}, [], set()
    for line, raw in enumerate(lines[1:], 2):
        try:
            day, clock, value = raw.split("\t")
            if not re.fullmatch(r"[0-9]{2}:(00|30)", clock):
                raise BadReading("unexpected time")
            when = datetime.strptime(day + " " + clock, "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
            if when > now or when.year < 1991:
                raise BadReading("invalid date or future slot")
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or not 0 < float(value) <= 10:
                raise BadReading("missing or unrecognised index")
            if when in conflicts:
                raise BadReading("conflicting timestamp")
            if when in readings:
                previous, first = readings[when]
                if previous == float(value):
                    raise BadReading("duplicate timestamp")
                del readings[when]
                conflicts.add(when)
                skipped.append({"line": first, "reason": "conflicting timestamp"})
                raise BadReading("conflicting timestamp")
            readings[when] = (float(value), line)
        except ValueError as exc:
            reason = str(exc) if isinstance(exc, BadReading) else "invalid station row"
            skipped.append({"line": line, "reason": reason})
    if not readings:
        raise ValueError("No usable H30 values in this file. Activity unknown")
    times = sorted(readings, reverse=True)
    gaps = [{"after_utc": stamp(b), "before_utc": stamp(a), "missing": (a-b)//HALF_HOUR - 1}
            for a, b in zip(times, times[1:]) if a-b > HALF_HOUR]
    stale = now - times[0] > timedelta(minutes=90)
    rows = [{"time_utc": stamp(t), "time_nz": t.astimezone(NZ).isoformat(), "h30": readings[t][0]}
            for t in times[:last]]
    return rows, dict(latest_data=stamp(times[0]), oldest_data=stamp(times[-1]),
                      stale=stale, total_rows=len(lines)-1, usable=len(times), returned=len(rows),
                      requested=last, gaps=gaps, skipped=skipped, skipped_count=len(skipped),
                      paging_complete=True, partial=bool(gaps or skipped or stale or len(rows) < last))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", help="Station name or code: " + ", ".join(STATIONS))
    parser.add_argument("--last", type=int, default=1, help="Most recent observations, 1 to 144")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        key = args.station.strip().casefold()
        code = next((k for k, name in STATIONS.items() if key == k or plain(key) == plain(name)), None)
        if not code:
            parser.error("Choose " + ", ".join(STATIONS.values()))
        if not 1 <= args.last <= 144:
            parser.error("--last must be between 1 and 144")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(ROOT + "policy.html", PUBLISHER))

    url = ROOT + code + "hplive.txt"
    try:
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"solartsunami.otago.ac.nz"},
                                           max_bytes=64000, timeout=10)
        if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested station file")
        text = raw.decode("utf-8", "replace")
        now = datetime.now(timezone.utc)
        rows, info = parse(text, now, args.last)
    except nzfetch.FetchError as exc:
        error = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            error = 6
        return error_envelope(error, str(exc), provenance(url, PUBLISHER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, PUBLISHER))
    meta = provenance(url, PUBLISHER, licence=TERMS, retrieved_at=stamp(now))
    # The dashboard advertises three days. A short file can still have a recent last row.
    info["short_file"] = info["usable"] < 144 or not text.endswith("\n")
    info["partial"] |= info["short_file"]
    meta.update(info, station=STATIONS[code], station_code=code, policy_url=ROOT + "policy.html",
                unit="dimensionless H30 index", timezone="Pacific/Auckland")
    return result_envelope(rows, meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(meta["station"], "|", meta["source_url"], "| retrieved", meta["retrieved_at"])
        print(TERMS, meta["policy_url"])
        print("{returned} of {usable} usable observations from {total_rows} rows in one file".format(**meta))
        if meta["partial"]:
            print("Partial. Short file", meta["short_file"], "Skipped", meta["skipped"], "Gaps", meta["gaps"])
        if meta["stale"]:
            print("Stale. Current activity unknown.")
        for row in data["results"]:
            print("{time_utc} | {time_nz} | H30 {h30}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
