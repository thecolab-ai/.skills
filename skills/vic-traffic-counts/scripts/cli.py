#!/usr/bin/env python3
"""Find Victorian telemetry sites and sum recorded vehicles by direction on a listed date."""
import unicodedata
import html
import argparse
import csv
import io
import json
import re
import sys
import zipfile
import zlib
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "opendata.transport.vic.gov.au"
NAME = "telemetry-traffic-counts-and-classification"
API = f"https://{HOST}/api/3/action/"
PACKAGE = API + "package_show?id=" + NAME
SITES_ID = "a9603aae-c1e7-4c48-9c52-40ce353295d3"
SITES = API + "datastore_search?resource_id=" + SITES_ID + "&limit=500"
OWNER = "Department of Transport and Planning Victoria"
HEADER = "date,time_bin,site,heading,vehicle_class,speed_bin,volume".split(",")
WARNING = ("Partial observations only. Missing directions, classes or quarter hours are unknown. "
           "Time bins use source labels, time zone unspecified. A site can be listed without counts.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True)
    if data["success"] is not True or data.get("error"):
        raise ValueError("unsuccessful CKAN reply")
    return data["result"]


def directory(info, today):
    if info["name"] != NAME or info["license_id"] != "CC-BY-4.0":
        raise ValueError("changed dataset or licence")
    if info.get("num_resources", len(info["resources"])) != len(info["resources"]):
        raise ValueError("incomplete resource list")
    resource, = [r for r in info["resources"] if r["id"] == SITES_ID]
    updated = date.fromisoformat(resource["dataset_last_updated_date"][:10])
    if (resource["name"] != "Telemetry Sites" or resource["datastore_contains_all_records_of_source_file"] is not True
            or updated > today):
        raise ValueError("future or incomplete site directory")
    data = fetch(SITES)
    records = data["records"]
    if (data["resource_id"] != SITES_ID or data["total_was_estimated"] is not False
            or type(data["total"]) is not int or not isinstance(records, list) or len(records) != data["total"]):
        raise ValueError("incomplete site list")
    sites = {}
    for row in records:
        site, name = row["site"], row["site_description"]
        if not re.fullmatch("[0-9]+", site) or site in sites or (name is not None and
                (not isinstance(name, str) or not name.strip())):
            raise ValueError("invalid or duplicate site")
        sites[site] = {"site": site, "description": name}
    return sites, updated.isoformat()


def archive(info, day, today):
    options = {}
    for r in info["resources"]:
        if r["id"] == SITES_ID:
            continue
        start, end = [date.fromisoformat(r[k][:10]) for k in ("reporting_period_start", "reporting_period_end")]
        if r["format"] not in ("CSV", "ZIP") or start in options or start > end or start.day != 1 or end.replace(day=1) != start:
            raise ValueError("changed monthly archive listing")
        options[start] = r
    if not options:
        if info.get("num_resources") != 1:
            raise ValueError("no monthly archives")
        return None
    month = day.replace(day=1) if day else max(options)
    if month not in options:
        raise Invalid("month outside listed telemetry archives")
    item = options[month]
    url = item["url"]
    if not url.startswith(f"https://{HOST}/dataset/") or not url.endswith(".zip"):
        raise ValueError("changed archive URL")
    updated = date.fromisoformat(item["dataset_last_updated_date"][:10])
    end = date.fromisoformat(item["reporting_period_end"][:10])
    if not end <= updated <= today:
        raise ValueError("invalid archive update date")
    raw = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=30, max_bytes=20_000_000, same_page=True)[0]
    if len(raw) != item["size"]:
        raise ValueError("archive size differs from catalogue")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {}
        for member in z.infolist():
            match = re.fullmatch(r"TELEMETRYDATA_([0-9]{8})\.csv", member.filename)
            if not match or not 0 < member.file_size <= 16_000_000:
                raise ValueError("unexpected daily file or size")
            stamp = datetime.strptime(match[1], "%Y%m%d").date()
            if stamp in files or not month <= stamp <= end:
                raise ValueError("duplicate or misdated daily file")
            files[stamp] = member
        if not files:
            raise ValueError("empty archive")
        selected = day or max(files)
        if selected not in files:
            raise Invalid(f"no file for {selected} in the published archive")
        body = z.read(files[selected]).decode("utf-8-sig")
    return body, selected.isoformat(), url, updated.isoformat()


def volumes(body, site, day):
    reader = csv.reader(io.StringIO(body), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("unexpected daily CSV header")
    listed = False
    seen, periods, classes = set(), defaultdict(set), defaultdict(Counter)
    for stamp, clock, key, heading, kind, speed, volume in reader:
        if stamp != day or not re.fullmatch("[0-9]+", key):
            raise ValueError("wrong date or invalid site")
        listed = True
        if key != site:
            continue
        identity = (clock, heading, kind, speed)
        if (identity in seen or not re.fullmatch(r"([0-9]|1[0-9]|2[0-3]):(00|15|30|45)", clock)
                or not all(v.strip() for v in identity) or not re.fullmatch("[0-9]+", volume)):
            raise ValueError("duplicate or invalid telemetry bin")
        seen.add(identity)
        periods[heading].add(clock)
        classes[heading][kind] += int(volume)
    if listed and not seen:
        raise Invalid(f"site {site} has no observations for {day}")
    return [dict(heading=heading, vehicles=sum(counts.values()), observed_quarter_hours=len(periods[heading]),
                 vehicles_by_class=counts) for heading, counts in sorted(classes.items())]


def lookup(args):
    day = None
    if args.command == "counts" and args.date is not None:
        try:
            day = date.fromisoformat(args.date)
            if args.date != day.isoformat():
                raise ValueError
        except ValueError:
            raise Invalid("date must be YYYY-MM-DD") from None
    today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
    info = fetch(PACKAGE)
    sites, stamp = directory(info, today)
    found = selected = None
    if args.command == "sites" or not sites:
        search = args.search if args.command == "sites" else None
        query = plain(search) if search is not None else None
        rows = [v for k, v in sites.items() if query is None or (search or "").strip() == k or query in plain(v["description"])]
        if (sites and not rows) or query == "":
            raise Invalid("give a listed site ID or part of a description")
        meta = provenance(SITES, OWNER, licence="CC BY 4.0", latest_data=stamp)
    else:
        if args.site not in sites:
            raise Invalid("unknown site, check sites")
        found = archive(info, day, today)
        body, selected, url, updated = found or (None, None, PACKAGE, None)
        rows = volumes(body, args.site, selected) if found else []
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=selected)
        meta.update(**sites[args.site], archive_updated=updated, site_source=SITES, site_updated=stamp)
    meta.update(total=len(rows), listed_sites=len(sites), paging_complete=True, partial=True, warning=WARNING)
    if not sites:
        meta["warning"] += " No sites listed in the directory. Traffic coverage is unknown."
    elif not rows:
        meta["warning"] += (" The daily file lists no observations. Traffic is unknown." if found else
                            " No monthly archives are listed. Traffic is unknown.")
    if (today - date.fromisoformat(stamp)).days > 180:
        meta["warning"] += " Site directory over 180 days old."
    if selected and not day and (today - date.fromisoformat(selected)).days > 14:
        meta["warning"] += " Latest daily file over 14 days old. More recent counts unknown."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    sites = commands.add_parser("sites")
    sites.add_argument("search", nargs="?")
    counts = commands.add_parser("counts")
    counts.add_argument("site")
    counts.add_argument("date", nargs="?", help="YYYY-MM-DD or omit for newest listed file")
    for command in [sites, counts]:
        command.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            m = data["meta"]
            print(OWNER, "| CC BY 4.0 |", m.get("latest_data", "date unknown"), "| retrieved", m["retrieved_at"], m["source_url"])
            print(m["warning"])
            if "site" in m:
                print(m["site"], m["description"] or "unknown", "| headings", m["total"], "| archive updated", m["archive_updated"] or "unknown")
                print("Site directory", m["site_updated"], SITES)
                for r in data["results"]:
                    print(r["heading"], r["vehicles"], "vehicles across", r["observed_quarter_hours"],
                          "quarter hours", dict(r["vehicles_by_class"]))
            else:
                print(m["total"], "matches of", m["listed_sites"], "listed sites, all pages")
                for r in data["results"]:
                    print(r["site"], r["description"] or "unknown")
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "missing Australia/Melbourne time zone"
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        code, message = 6, f"cannot verify telemetry: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(PACKAGE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
