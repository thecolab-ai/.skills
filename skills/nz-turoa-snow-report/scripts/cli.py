#!/usr/bin/env python3
"""Retrieve the latest published Tūroa snow report as a dated snapshot."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Pure Tūroa"
HOST = "www.pureturoa.nz"
URL = "https://" + HOST + "/snow-report"
GROUPS = ("Lifts", "Snow play/terrain parks", "Eateries", "Services")
SNOW = ("Last 24hrs", "7 Days", "Lower Snow Base", "Upper Snow Base")
HIDDEN = re.compile(r"\b(?:hidden|hide|w-condition-invisible)\b|display\s*:\s*none|line-through|"
                    r"<(?:del|s|strike|script|template|noscript)\b", re.I)
ICONS = {"closed": "closed", "open": "status", "on hold": "on-hold"}


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def require(ok):
    if not ok:
        raise ValueError("Unrecognised report")


def text(value):
    return " ".join(unescape(value).split())


def field(pattern, body, optional=False):
    found, = re.findall(pattern, body, re.S)
    value = text(found)
    require((optional or value) and "\ufffd" not in value)
    return value


def label(body, pattern):
    value = field(pattern, body)
    # The page contains all three icons. Only one should be visible.
    icons = [img for img in re.findall(r"<img\b[^>]*>", body) if not HIDDEN.search(img)]
    icon, = [img for img in icons if re.search(r"_(?:closed|status|on-hold)\.svg", img)]
    require(value.lower() in ICONS and "_" + ICONS[value.lower()] + ".svg" in icon)
    return value


def report_sections(body):
    """Match each heading to its own enclosing column, including visibility."""
    stack, headings, ends = [], {}, {}
    for match in re.finditer(r"<div\b[^>]*>|</div>|<h6\b[^>]*>([^<>]*)</h6>", body):
        if match[1] is not None:
            name = text(match[1])
            require(name not in headings)
            headings[name] = (match, stack.copy())
        elif match[0] == "</div>":
            if stack:  # The report fragment starts inside the date panel.
                ends[stack.pop().start()] = match.end()
        else:
            stack.append(match)
    require(list(headings)[-7:] == ["SKI AREA", "Snow", "Road", *GROUPS])
    sections = {}
    for name in ("SKI AREA", "Snow", *GROUPS):
        heading, parents = headings[name]
        columns = [m for m in parents if re.search(r"\b(?:weather-report-halfcontent|snow-report-column)\b", m[0])]
        require(columns and columns[-1].start() in ends)
        end = ends[columns[-1].start()]
        prefix = "".join(m[0] for m in parents) + heading[0]
        if name in GROUPS:
            lists = list(re.compile(r'<div\b[^>]*role="list"[^>]*>').finditer(body, heading.end(), end))
            if len(lists) == 1:
                require(lists[0].start() in ends and ends[lists[0].start()] <= end)
                end = ends[lists[0].start()]
        sections[name] = prefix + body[heading.end():end]
    return sections


def read_group(group, section, skipped):
    rows = re.split(r'(?=<div\b[^>]*(?:role="listitem"|class="w-dyn-item"))', section)
    prefix = rows.pop(0)
    if not rows or 'role="list"' not in prefix or HIDDEN.search(prefix):
        skipped.append(group + " list")
        return [], None
    good = []
    for i, body in enumerate(rows, 1):
        name = None
        try:
            name = field(r"<h5\b[^>]*>([^<>]*)</h5>", body)
            require(body.count("lift-grid") == 1 and 'role="listitem"' in body)
            content = re.sub(r"<img\b[^>]*>", "", body)
            require(not HIDDEN.search(content))
            note = field(r"</h5>\s*<div\b[^>]*>([^<>]*)</div>", body, optional=True)
            status = label(body, r'<div class="text-size-small display-inline">([^<>]*)</div>')
            good.append(dict(section=group, name=name, reported_label=status, note=note or None))
        except ValueError:
            skipped.append(f"{group} row {i} ({name or 'unknown'})")
    names = [r["name"].casefold() for r in good]
    result = []
    for record in good:
        if names.count(record["name"].casefold()) > 1:
            skipped.append(group + " duplicate " + record["name"])
        else:
            result.append(record)
    return result, len(rows)


def read_snow(section, skipped):
    parts = section.split('<div class="layout97_item-text-wrapper">')
    if len(parts) == 1 or HIDDEN.search(parts[0]):
        skipped.append("Snow table")
        return {}
    values = {}
    seen = set()
    for i, part in enumerate(parts[1:], 1):
        key = None
        try:
            amount, name = re.findall(r"<h5\b[^>]*>([^<>]*)</h5>", part)
            key = text(name)
            require(key in SNOW)
            if key in seen:
                values.pop(key, None)
                raise ValueError
            seen.add(key)
            require(not HIDDEN.search(part) and re.fullmatch(r"\d+\s*cm", text(amount)))
            values[key] = int(text(amount)[:-2])
        except ValueError:
            skipped.append(f"Snow row {i} ({key if key in SNOW else 'unknown'})")
    skipped.extend("Missing " + name for name in SNOW if name not in seen)
    return values


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<title>Snow Report at Tūroa Ski Area Mt Ruapehu NZ</title>" in page)
    require(not re.search(r"""rel\s*=\s*['"]?next|w-pagination-next|[?&](?:\w+_)?page=""", page, re.I))
    require(page.count("Updated on:") == 1)
    updated, = re.findall(r"<div\b[^>]*>\s*<div\b[^>]*>Updated on:\s*</div>\s*"
                          r"<div [^>]*>[^<>]*</div>\s*</div>", page)
    require(not HIDDEN.search(unescape(updated))
            and not re.search(r"opacity\s*:\s*0(?:\.0+)?\s*(?![\d.])", unescape(updated), re.I))
    raw = field(r"Updated on:\s*</div>\s*<div [^>]*>([^<>]*)</div>", updated)
    stamp = datetime.strptime(raw, "%d/%m/%Y %I:%M %p").replace(tzinfo=NZ)
    require(stamp.utcoffset() == stamp.replace(fold=1).utcoffset() and stamp <= now)
    stale = stamp.date() != now.date() or now.timestamp() - stamp.timestamp() > 6 * 3600
    body, = re.findall(r'Updated on:(.*?)<div class="safety-container">', page, re.S)
    sections = report_sections(body)
    require(sum(sections[g].count("lift-grid") for g in GROUPS) == page.count("lift-grid"))
    skipped = []
    area = sections["SKI AREA"]
    try:
        require(not HIDDEN.search(re.sub(r"<img\b[^>]*>", "", area)))
        area_label = label(area, r"<h5\b[^>]*>([^<>]*)</h5>")
        area_note = field(r"<p\b[^>]*>([^<>]*)</p>", area, optional=True)
        ski_area = dict(reported_label=area_label, note=area_note or None)
    except ValueError:
        skipped.append("Ski area")
        ski_area = None
    # The depth footnote follows the grid, outside the upper-base reading.
    column = sections["Snow"]
    table, marker, footer = column.partition('<div class="margin-bottom-2"><p class="text-size-tiny">')
    if "layout97_item-text-wrapper" in footer:
        # A misplaced paragraph must never cut off a later measurement.
        table = column
    snow = read_snow(table, skipped)
    depth_note = None
    if marker:
        note = re.fullmatch(r"(Snow depth is measured [^<>]+)</p>\s*</div>\s*</div>", footer)
        if note and "\ufffd" not in text(note[1]) and not HIDDEN.search(table.split("<h6", 1)[0]):
            depth_note = text(note[1])
        else:
            skipped.append("Snow depth note")
    records, counts = [], {}
    for group in GROUPS:
        rows, total = read_group(group, sections[group], skipped)
        records.extend(rows)
        counts[group] = total
    require(records)
    meta = provenance(URL, OWNER, latest_data=stamp.isoformat())
    meta.update(timezone="Pacific/Auckland", timezone_assumed=True, stale=stale, current_conditions="unknown",
                warning=("Stale report. " if stale else "") + "Dated report only. Current operations and conditions unknown.",
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                section_totals=counts, returned=len(records), snow_depth_note=depth_note,
                total=sum(counts.values()) if None not in counts.values() else None, paging_complete=True,
                reported_ski_area=ski_area, reported_snow_cm=snow)
    return result_envelope(records, meta)


def lookup(args):
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", provenance(URL, OWNER))
    try:
        page = read_source(URL)
        return parse(page, datetime.now(NZ))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError):
        return error_envelope(6, "Unverified report, update time, paging or operating labels", provenance(URL, OWNER))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "| retrieved", m["retrieved_at"])
        print("Updated", m["latest_data"], "(Pacific/Auckland assumed)", m["warning"])
        if m["partial"]:
            print("Partial. Unknown or skipped", m["skipped_count"], ", ".join(m["skipped"]))
        area = m["reported_ski_area"]
        print("Ski area", (area["reported_label"] + " " + (area["note"] or "")) if area else "unknown")
        for key, amount in m["reported_snow_cm"].items():
            print(key, amount, "cm")
        if m["snow_depth_note"]:
            print(m["snow_depth_note"])
        print(m["returned"], "of", m["total"] if m["total"] is not None else "unknown", "facilities | no paging")
        for row in data["results"]:
            print(row["section"], row["name"], row["reported_label"], row["note"] or "—", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
