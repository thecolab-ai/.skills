#!/usr/bin/env python3
"""Read aggregate counts from the Queensland Social Housing Register."""
import argparse
import time
import html
import unicodedata
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.data.qld.gov.au"
SLUG = "social-housing-register"
URL = ROOT + "/dataset/" + SLUG
OWNER = "Queensland Department of Housing and Public Works"
AEST = timezone(timedelta(hours=10))
QUERY = ('SELECT "LocalGovtAuthority", "ApplicationListStatusDesc", "ApplicationListCategory", '
         '"RehousingListDesc", COUNT(*) AS applications, COUNT("PeopleonApplication") AS populated, '
         'SUM("PeopleonApplication") AS people, MIN("PeopleonApplication") AS smallest '
         'FROM "{resource}" GROUP BY 1,2,3,4')
NOTE = ("First location preference. Includes active and inactive applications. Counts of people on "
        "applications may include repeats. Only observed groups shown. Wait times unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def request(action, **params):
    url = ROOT + "/api/3/action/" + action + "?" + urlencode(params)
    page = nzfetch.fetch_text(url, allowed_hosts={"www.data.qld.gov.au"}, timeout=15, max_bytes=800_000, same_page=True)
    data = empty_page.no_error(json.loads(page))
    if not isinstance(data, dict) or data["success"] is not True or "error" in data or not isinstance(data["result"], dict):
        raise ValueError(f"unverified {action} response")
    return data["result"]


def release(data, today):
    files = data["resources"]
    if (data["name"] != SLUG or data["license_id"] != "CC-BY-4.0" or not files
            or len(files) != data["num_resources"]):
        raise ValueError("changed licence or incomplete resource list")
    pairs = {}
    for item in files:
        match = re.fullmatch(r"Social Housing Register at (\d{1,2} [A-Za-z]+ \d{4})\s*-\s*"
                             r"(Data File|Explanatory Notes)(?:\.csv)?", item["name"], re.I)
        if not match:
            raise ValueError("unrecognised register resource")
        day, month, year = match[1].split()
        stamp = datetime.strptime(f"{day} {month[:3]} {year}", "%d %b %Y").date()
        if (stamp.month, stamp.day) not in ((3, 31), (6, 30), (9, 30), (12, 31)):
            raise ValueError("expected a quarter end")
        kind = match[2].lower()
        pair = pairs.setdefault(stamp, {})
        if kind in pair:
            raise ValueError("duplicate release")
        pair[kind] = item
    latest = max(pairs)
    if latest > today:
        raise ValueError(f"future register {latest}")
    data_file = pairs[latest]["data file"]
    notes = pairs[latest]["explanatory notes"]
    for entry in (data_file, notes):
        if (entry["format"] != "CSV" or not re.fullmatch(r"[a-f0-9-]{36}", entry["id"])
                or not entry["url"].startswith(ROOT + "/dataset/")
                or f'/resource/{entry["id"]}/download/' not in entry["url"]):
            raise ValueError("unexpected register file")
    if data_file["datastore_active"] is not True:
        raise ValueError("latest data unavailable in DataStore")
    return latest.isoformat(), data_file, notes["url"]


def groups(resource):
    time.sleep(10)
    count = request("datastore_search", limit=0, resource_id=resource)
    total = count["total"]
    if (count["resource_id"] != resource or count["total_was_estimated"] is not False
            or type(total) is not int or total < 0):
        raise ValueError("missing exact application count")
    sql = QUERY.format(resource=resource)
    time.sleep(10)
    reply = request("datastore_search_sql", sql=sql)
    if reply["sql"] != sql or reply.get("records_truncated") or not isinstance(reply["records"], list):
        raise ValueError("empty or incomplete register summary")
    seen = set()
    rows = []
    for row in reply["records"]:
        area = row["LocalGovtAuthority"]
        status = row["ApplicationListStatusDesc"]
        need = row["ApplicationListCategory"]
        key = (area, status, need)
        if (not isinstance(area, str) or not area.strip() or area != area.strip() or key in seen
                or status not in ("ACTIVE", "INACTIVE") or need not in ("Very High", "High")
                or row["RehousingListDesc"] != "Housing Register Applicants"):
            raise ValueError("changed or duplicate register group")
        seen.add(key)
        n, people = row["applications"], row["people"]
        if (not all(type(v) is int and v > 0 for v in (n, people, row["populated"], row["smallest"]))
                or row["populated"] != n or people < n * row["smallest"]):
            raise ValueError("missing or inconsistent applicant figures")
        rows.append((area, status, need, n, people))
    if sum(r[3] for r in rows) != total:
        raise ValueError("grouped application figures disagree with register count")
    return total, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--council", help="part of the first preference council name, default statewide totals")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        term = plain(args.council)
        if args.council is not None and not term:
            raise InvalidInput("enter a council name")
        data = request("package_show", id=SLUG)
        today = datetime.now(AEST).date()
        stamp, source, notes = release(data, today)
        total, groups_found = groups(source["id"])
        applications, people = Counter(), Counter()
        for area, status, need, n, listed in groups_found:
            if term in plain(area):
                key = (area if term else "Queensland", status, need)
                applications[key] += n
                people[key] += listed
        if total and not applications:
            raise InvalidInput("no matching first preference council in this release")
        rows = [dict(area=k[0], application_status=k[1], assessed_need=k[2],
                     applications=applications[k], people_on_applications=people[k]) for k in sorted(applications)]
        meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp)
        meta.update(data_file=source["url"], explanatory_notes=notes, register_applications=total,
                    matched_applications=sum(applications.values()), matched_people_on_applications=sum(people.values()),
                    returned=len(rows), paging_complete=True, note=NOTE)
        if not total:
            meta["note"] += " No applications listed in this release. Current demand and eligibility are unknown."
        if (today - datetime.fromisoformat(stamp).date()).days > 185:
            meta["note"] += " The register is over 185 days old."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify Queensland register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} · {meta['latest_data']} · {meta['matched_applications']:,} of "
              f"{meta['register_applications']:,} applications · {meta['matched_people_on_applications']:,} people listed")
        print(meta["note"])
        for row in data["results"]:
            print("{area} | {application_status} | {assessed_need} | {applications:,} applications | "
                  "{people_on_applications:,} people listed".format(**row))
        print(f"{URL}\nCC BY 4.0 · retrieved {meta['retrieved_at']}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
