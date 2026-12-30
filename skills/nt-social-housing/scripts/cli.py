#!/usr/bin/env python3
"""Read the NT's published urban social housing wait estimates and application counts."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://nt.gov.au/property/social-housing/apply-for-housing/apply-for-public-housing/waiting-list"
OWNER = "Northern Territory Government"
LICENCE = "Copyright NT Government. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
ACST = timezone(timedelta(hours=9, minutes=30))
OTHER = {"Alice Springs", "Palmerston", "Katherine", "Nhulunbuy", "Tennant Creek"}
SIZES = ["1 bedroom", "2 bedroom", "≥3 bedroom"]
GROUPS = ["General", "Priority"]
NOTES = {
    "waits": "Published urban estimates in years covering department and community provider allocations. "
             "Actual waits vary by circumstances, supply and demand. No individual forecast.",
    "applications": "Urban applications to the department only. Excludes applications directly to community housing "
                    "providers. Counts of applications, not people or vacant homes.",
}


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split()).replace("≥ ", "≥")


def region_values(values, sizes, waits):
    if len(values) != 2 * len(sizes):
        raise ValueError("Missing bedroom cells")
    if waits:
        for value in values:
            span = re.fullmatch(r"(\d+)(?:[-–](\d+)|\+)", value)
            if not span or (span[2] and int(span[1]) >= int(span[2])):
                raise ValueError("Unexpected wait estimate")
    else:
        if not all(re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)", v) for v in values):
            raise ValueError("Unknown application count")
        values = [int(v.replace(",", "")) for v in values]
        if any(sum(values[i:i+3]) != values[i+3] for i in (0, 4)):
            raise ValueError("Inconsistent regional application totals")
    return {group: dict(zip(sizes, values[i*len(sizes):])) for i, group in enumerate(GROUPS)}


def grid(table, kind, details):
    waits = kind == "waits"
    sizes = SIZES if waits else SIZES + ["Total"]
    title = "Estimated wait times for social housing (years)" if waits else "Applications for social housing"
    suffix = "wait times" if waits else "applications"
    rows = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)
        row = [clean(c) for c in cells]
        if len(cells) != len(re.findall(r"<t[dh]\b", tr)) or len(cells) != len(re.findall(r"</t[dh]>", tr)):
            row = row[:1]
        rows.append(row)
    if (rows[:3] != [[title], ["Region", f"General {suffix}", f"Priority {suffix}"], sizes * 2]
            or len(rows) != len(re.findall(r"<tr\b", table))):
        raise ValueError(f"Changed {kind} columns or units")
    expected = OTHER | ({"Darwin/Casuarina"} if waits else {"Darwin region", "Total"})
    for row in rows[3:]:
        # A dropped leading cell can move a wait band or count into the region column.
        if len(row) == 2 * len(sizes) and re.fullmatch(r"[0-9,–+\-]+", row[0]):
            row.insert(0, "")
    names = [row[0] for row in rows[3:] if row and row[0]]
    if len(rows[3:]) != len(expected) or len(names) != len(set(names)) or not set(names) <= expected:
        raise ValueError(f"Missing or changed {kind} regions")
    result = {}
    for number, row in enumerate(rows[3:], 1):
        if not row or not row[0]:
            details["skipped"].append(f"{kind}: row {number} (missing region)")
            continue
        region, *values = row
        try:
            result[region] = region_values(values, sizes, waits)
        except ValueError:
            details["skipped"].append(f"{kind}: {region}")
    totals = result.pop("Total", None)
    if not result:
        raise ValueError(f"No verifiable {kind} regions")
    # Only expose the printed totals when both axes can be checked.
    if totals and len(result) == len(expected) - 1:
        for group in GROUPS:
            for size in sizes:
                if sum(row[group][size] for row in result.values()) != totals[group][size]:
                    raise ValueError("Application column totals disagree")
        details["application_totals"] = totals
    return result


def parse(page, today, details=None):
    if details is None:
        details = {}
    details["skipped"] = []
    visible = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    blocks = re.split(r"<table\b[^>]*>(.*?)</table>", visible, flags=re.S)
    if len(blocks) < 5 or "</html>" not in visible or NEXT_LINK.search(visible):
        raise ValueError("Incomplete housing tables")
    wait, apps = clean(blocks[0]), clean(blocks[2])
    if ("and community housing providers." not in wait
            or "excludes applications made directly to community housing providers" not in apps
            or any("general and priority applicants only" not in text for text in (wait, apps))):
        raise ValueError("Housing coverage notes changed")
    dates = []
    for phrase, text in [("estimated waiting times", wait), ("current applications", apps)]:
        matches = re.findall(phrase + r" for urban social housing as of (\d{1,2} [A-Za-z]+ \d{4})\.", text)
        if len(matches) != 1:
            raise ValueError("Unknown housing snapshot date")
        dates.append(datetime.strptime(matches[0], "%d %B %Y").date())
    if dates[0] != dates[1] or dates[0] > today:
        raise ValueError("Inconsistent or future housing snapshot date")
    return dates[0], {"waits": grid(blocks[1], "waits", details),
                      "applications": grid(blocks[3], "applications", details)}


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"nt.gov.au"}, timeout=16, max_bytes=500000)
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=NOTES)
    parser.add_argument("--region", help="published region contains this text")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.region)
        if args.region is not None and not term:
            raise InputError("--region must not be blank")
        page = fetch_page(SOURCE)
        now = datetime.now(ACST)
        details = {}
        snapshot, tables = parse(page, now.date(), details)
        table = tables[args.kind]
        rows = [dict(region=name, **groups) for name, groups in table.items() if term in plain(name)]
        if not rows and details["skipped"]:
            raise ValueError("Cannot verify match with skipped rows: " + ", ".join(details["skipped"]))
        if not rows:
            raise InputError("No matching urban region in the selected table")
        note = NOTES[args.kind] + " General and priority lists only. Historical snapshot. Current figures unknown."
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=snapshot.isoformat(), retrieved_at=now.isoformat())
        meta.update(measure=args.kind, unit="years" if args.kind == "waits" else "applications",
                    total_regions=len(OTHER) + 1, matched_regions=len(rows), paging_complete=True, note=note)
        if details["skipped"]:
            meta.update(skipped=details["skipped"], skipped_count=len(details["skipped"]))
        if args.kind == "applications" and "application_totals" in details:
            meta["all_regions_totals"] = details["application_totals"]
        data = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"NT housing tables unavailable: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {SOURCE} · retrieved {meta['retrieved_at']}")
        print(f"As of {snapshot} · {len(rows)} of {meta['total_regions']} regions on one page. {note}")
        if meta.get("skipped"):
            print(f"Skipped {meta['skipped_count']}: " + ", ".join(meta["skipped"]))
        display = list(rows)
        if "all_regions_totals" in meta:
            display.append(dict(region="Published total (all urban regions)", **meta["all_regions_totals"]))
        for row in display:
            print(row["region"])
            for group in GROUPS:
                print("  " + group + " · " + " · ".join(f"{size}: {v}" for size, v in row[group].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
