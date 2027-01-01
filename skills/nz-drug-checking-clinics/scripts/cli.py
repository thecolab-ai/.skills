#!/usr/bin/env python3
"""Read dated drug checking sessions on The Level, including ticketed events."""
import html
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://thelevel.org.nz/clinics/data"
CALENDAR = "https://thelevel.org.nz/drug-checking-clinics/filter"
DATES = "Single And Multi Day Clinic Date And Time"
NOTE = ("Dated sessions only, excluding recurring hours. Event admission requires a ticket. "
        "Multi-day spans do not confirm continuous opening. Update date and live availability unknown. "
        "Check the linked calendar for changes and access conditions.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"thelevel.org.nz"}, max_bytes=2000000, timeout=22,
        accept="application/json,*/*", expect_json=True,
    )
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def string(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid text")
    return " ".join(value.split())


def index(records, name, skipped):
    if not isinstance(records, list) or (not records and name in ("ClinicTypes", "Regions")):
        raise ValueError("Missing " + name)
    rows, seen = {}, set()
    for pos, item in enumerate(records, 1):
        try:
            ident = string(item["id"])
            if ident in seen:
                rows.pop(ident, None)
                raise ValueError
            seen.add(ident)
            if not isinstance(item["fields"], dict):
                raise ValueError
            rows[ident] = item["fields"]
        except (ValueError, KeyError, TypeError):
            skipped.append(f"{name} row {pos} (invalid or duplicate)")
    return rows


def links(fields, name):
    values = fields.get(name, [])
    if not isinstance(values, list):
        raise ValueError("Invalid references")
    return [string(v) for v in values]


def time_utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:00(?:\.000)?Z", value):
        raise ValueError("Invalid UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def provider_names(clinic, providers, skipped):
    names = []
    raw = clinic.get("Provider Name", [])
    ids = {}
    if isinstance(raw, list):
        for value in raw:
            try:
                ids[string(value)] = None
            except ValueError:
                continue
    valid_links = isinstance(raw, list) and len(ids) == len(raw)
    if not valid_links:
        skipped.append(f"{clinic['Title']} (invalid provider links)")
    for pid in ids:
        try:
            provider = providers[pid]
            if provider["ID"] != pid or clinic["ID"] not in links(provider, "Clinic Data"):
                raise ValueError
            names.append(string(provider["Provider Name"]))
        except (KeyError, ValueError):
            skipped.append(f"{clinic['Title']} (provider {pid})")
    # Only collapse duplicates when the provider identities are complete.
    return names, tuple(ids) if valid_links and len(names) == len(ids) else ()


def parse(data, now):
    if not isinstance(data, dict) or set(data) != {
            "ClinicData", "SingleAndMultiDayClinics", "ClinicTypes", "Regions",
            "ContinuousClinics", "Providers", "SessionExceptions"}:
        raise ValueError("Unexpected calendar sections or pagination")
    skipped = []
    clinics, sessions, types, regions = (
        index(data[name], name, skipped)
        for name in ("ClinicData", "SingleAndMultiDayClinics", "ClinicTypes", "Regions"))
    if isinstance(data["Providers"], list):
        providers = index(data["Providers"], "Providers", skipped)
    else:
        providers = {}
        skipped.append("Providers (invalid table)")
    # The calendar only shows dates linked from a clinic. Check both directions.
    forward, reverse = set(), set()
    for table, field, target in ((clinics, DATES, forward), (sessions, "Clinic Data", reverse)):
        for ident, record in table.items():
            try:
                for other in links(record, field):
                    pair = (ident, other) if target is forward else (other, ident)
                    if pair in target:
                        skipped.append(f"Duplicate reference {pair[0]} / {pair[1]}")
                    target.add(pair)
            except ValueError:
                skipped.append(f"{ident} (bad references)")
    pairs = forward | reverse
    if not pairs:
        raise ValueError("No linked dates in feed")
    rows, ended, seen, by_clinic = [], 0, {}, {}
    for cid, sid in sorted(pairs):
        label = cid
        try:
            clinic = clinics[cid]
            label = string(clinic["Title"])
            times = sessions[sid]
            if (cid, sid) not in forward or (cid, sid) not in reverse or clinic["ID"] != cid:
                raise ValueError
            start = time_utc(times["Session Start Time"])
            end = time_utc(times["Session End Time"])
            if end <= start:
                raise ValueError
            start, end = start.astimezone(NZ), end.astimezone(NZ)
            if times["Date And Time"] != f"{start:%Y-%m-%d %H:%M} - {end:%Y-%m-%d %H:%M}":
                raise ValueError
            if end <= now:
                ended += 1
                continue
            region, = links(clinic, "Region Name")
            if not re.fullmatch(r"[a-zA-Z0-9]+", region):
                raise ValueError
            kind, = links(clinic, "Clinic Type Name")
            access = string(types[kind]["Clinic Type Name"])
            if access not in ("Event", "Open to public", "Drop off clinic"):
                raise ValueError
            row = dict(title=label, address=string(clinic["Address"]), access=access,
                       region=string(regions[region]["Region Name"]),
                       start=start.isoformat(), end=end.isoformat(),
                       calendar_url=CALENDAR + "?region=" + region)
        except (KeyError, ValueError, OverflowError):
            skipped.append(f"{label} (session {sid})")
            continue
        # A broken optional provider link should not suppress verified times.
        if cid not in by_clinic:
            by_clinic[cid] = provider_names(clinic, providers, skipped)
        names, provider_ids = by_clinic[cid]
        # Two independent clinic/date pairs can describe the same public listing.
        # Keep distinct providers, subtitles and access types separate.
        if provider_ids:
            key = (tuple(row.values()), provider_ids, str(clinic.get("Subtitle", "")))
            if key in seen:
                skipped.append(f"{label} (session {sid} duplicates {seen[key]})")
                continue
            seen[key] = sid
        row["providers"] = names
        rows.append(row)
    return sorted(rows, key=lambda r: (r["start"], r["title"])), dict(
        total=len(rows), linked_dates=len(pairs), ended=ended, paging_complete=True,
        partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="exact region ignoring case and macrons")
    parser.add_argument("--search", help="part of a clinic name, event name or address")
    parser.add_argument("--events", action="store_true", help="only Event clinics (ticket required)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "NZ Drug Foundation")
    try:
        args = parser.parse_args(argv)
        if args.region is not None and not plain(args.region.strip()):
            raise Invalid("Enter a region name")
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter part of a clinic name or address")
        data = fetch_json(URL)
        now = now or datetime.now(timezone.utc)
        meta = provenance(URL, "NZ Drug Foundation", retrieved_at=now.isoformat(),
                          licence="Copyright NZ Drug Foundation. No open licence identified.")
        rows, summary = parse(data, now)
        matches = [r for r in rows if (not args.events or r["access"] == "Event")
                   and (term in plain(r["title"]) or term in plain(r["address"]))
                   and (not args.region or plain(args.region.strip()) == plain(r["region"]))]
        meta.update(**summary, returned=len(matches), calendar=CALENDAR, updated_date=None,
                    timezone="Pacific/Auckland", note=NOTE)
        if not matches and summary["partial"]:
            return error_envelope(6, "No verifiable match in partial calendar. Check skipped entries", meta)
        if not rows:
            meta["note"] = "No current or future dated sessions listed. Recurring services unknown. " + NOTE
        elif not matches:
            raise Invalid("No matching verified dated session. Recurring clinics and skipped dates excluded")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify the clinic calendar: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], CALENDAR, file=sys.stderr)
        if m.get("partial"):
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print("NZ Drug Foundation", URL, "retrieved", m["retrieved_at"])
        print(m["note"])
        print(m["returned"], "of", m["total"], "verified current or future dated sessions, one feed, Pacific/Auckland")
        if m["partial"]:
            print("Partial feed. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["start"], "to", row["end"], row["title"], row["access"], sep=" | ")
            print(row["region"], row["address"], row["calendar_url"], sep=" | ")
            if row["providers"]:
                print("Provided by", ", ".join(row["providers"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
