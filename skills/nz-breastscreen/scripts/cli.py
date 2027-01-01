#!/usr/bin/env python3
"""Read Health NZ's published mobile BreastScreen visits."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.healthnz.govt.nz"
URL = "https://www.healthnz.govt.nz/health-topics/keeping-healthy/cancer-screening/breast-screening/breast-screening-clinic-locations"
OWNER = "Health New Zealand | Te Whatu Ora"
REGIONS = {"Waitematā Northland", "Auckland", "Counties Manukau", "Midland", "Coast to Coast",
           "Central", "South", "Otago and Southland"}
NOTICE = ("Mobile schedule only. Page may be outdated. NZ local dates and venues can change. "
          "TBC means unconfirmed. Hours, daily operation, eligibility and appointment availability unknown. "
          "Count is distinct schedule rows, not visits.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)
PAGE_LINK = re.compile(r"""<a\b[^>]*\shref\s*=\s*["']?[^"'\s>]*(?:\?|&(?:amp;)?)page=\d""", re.I)
HIDDEN = re.compile(r"<(?:del|strike|s|template|script|style)\b|<[^>]*(?:\shidden\b|aria-hidden=.true|"
                    r"display\s*:\s*none|visibility\s*:\s*hidden|line-through)|\ufffd", re.I)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def parse_day(text):
    try:
        return datetime.strptime(text, "%d %B %Y").date()
    except ValueError:
        return datetime.strptime(text, "%d %b %Y").date()


def windows(label, year):
    raw = re.sub(r"Dates and location subject to possible change\.", "", label, flags=re.I)
    raw = re.sub(r"(\d)(?:st|nd|rd|th) ", r"\1 ", raw.strip().rstrip("."))
    values = []
    for period in raw.split(" and "):
        if "TBC" in period.upper():
            values.append(dict(published=period, start=None, end=None, past=None))
            continue
        try:
            start, end = map(parse_day, period.split(" to "))
            if end < start or int(year) not in (start.year, end.year):
                raise ValueError("Inconsistent date window")
        except ValueError:
            values.append(dict(published=period, start=None, end=None, past=None))
            continue
        values.append(dict(published=period, start=start.isoformat(), end=end.isoformat(),
                           past=end < datetime.now(NZ).date()))
    return values


def row_cells(raw):
    cells = re.compile(r"<(t[dh])\b[^>]*>(.*?)</\1>", re.S)
    fields = [clean(m[2]) for m in cells.finditer(raw)]
    intact = (len(fields) == 3 and len(re.findall(r"</?t[dh]\b", raw)) == 6
              and not HIDDEN.search(raw) and "colspan" not in raw and not clean(cells.sub("", raw)))
    return fields, intact


def schedule(region, body, skipped):
    table, = re.findall(r"<table\b[^>]*>.*?</table>", body, re.S)
    row_pattern = r"<tr\b[^>]*>.*?</tr>"
    matches = re.findall(row_pattern, table, re.S)
    shell = re.sub(row_pattern, "", table, flags=re.S)
    if (len(matches) != table.count("<tr") or len(matches) != table.count("</tr>") or clean(shell)
            or HIDDEN.search(shell) or "rowspan" in table):
        raise ValueError("Incomplete visit rows")
    header, *rows = matches
    labels, intact = row_cells(header)
    if not intact or labels != ["Community", "Location", "Dates"]:
        raise ValueError("Unexpected mobile unit headings")
    note = clean(body.split("<table")[0]).replace(" external link", "") or None
    year = None
    seen = {}
    for pos, raw in enumerate(rows, 1):
        fields, intact = row_cells(raw)
        town = fields[0] if fields else ""
        # A damaged heading must not leave the previous year in force.
        is_year = re.fullmatch("20[0-9]{2}", town)
        if is_year or (not any(fields[1:]) and ("<strong" in raw or town.startswith("20"))):
            if not intact or any(fields[1:]) or not is_year:
                raise ValueError("Changed year heading in " + region)
            year = town
            continue
        if not year:
            raise ValueError("Missing year heading in " + region)
        if not intact or not town:
            skipped.append(f"{region} / row {pos} / {town or 'unknown community'}")
            continue
        _, location, dates = fields
        key = town, location, dates
        if key in seen:
            seen[key]["year_headings"].append(year)
            continue
        visits = windows(dates, year)
        seen[key] = dict(region=region, community=town, location=location, published_dates=dates,
                         windows=visits, year_headings=[year], region_note=note)
    if not seen and not re.fullmatch(r"<table\b[^>]*>\s*<thead>\s*</thead>\s*"
                                     r"(?:<tbody>\s*</tbody>\s*)?</table>", shell):
        raise ValueError("Unexpected regional schedule content")
    return list(seen.values())


def parse(page, empty=None, info=None):
    if info is None:
        info = {}
    skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("<!--" in page or "</html>" not in page or NEXT_LINK.search(page) or PAGE_LINK.search(page)
            or re.search(r">Load more<", page, re.I)):
        raise ValueError("Incomplete mobile schedule")
    stamp, = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"', page)
    if date.fromisoformat(stamp) > datetime.now(NZ).date():
        raise ValueError("Future page update")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    block, = [b for h, b in zip(parts[1::2], parts[2::2]) if clean(h) == "Mobile breast screening units"]
    headings = re.split(r'<h3 class="accordion-header">(.*?)</h3>', block, flags=re.S)
    if (len(headings[1::2]) != len(REGIONS) or set(map(clean, headings[1::2])) != REGIONS
            or block.count("<table") != len(REGIONS)):
        raise ValueError("Missing or duplicate region")
    for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", headings[0], re.S):
        if "freephoning" in paragraph and not HIDDEN.search(paragraph):
            phone = re.search(r'href="tel:(\d+)">(0800[\d ]+)</a>', paragraph)
            if phone and phone[1] == phone[2].replace(" ", ""):
                info["schedule_phone"] = phone[2]
    rows = []
    for h, b in zip(headings[1::2], headings[2::2]):
        region = clean(h)
        visits = schedule(region, b, skipped)
        if not visits and empty is not None:
            empty.append(region)
        rows.extend(visits)
    if not rows:
        raise ValueError("Missing mobile visit rows")
    if skipped:
        info.update(partial=True, skipped_count=len(skipped), skipped=skipped)
    return stamp, rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="region, community or location")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Supply non-empty search text")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected redirect away from the requested page.")
        page = body.decode("utf-8")
        empty = []
        info = {}
        stamp, rows = parse(page, empty, info)
        selected = [r for r in rows if any(term in plain(x) for x in [r["region"], r["community"], r["location"]])]
        if not selected:
            if empty or info.get("partial"):
                missing = empty + info.get("skipped", [])
                raise ValueError("No verified match on incomplete schedule. Missing rows for " + ", ".join(missing))
            raise Invalid("No mobile listing matches. Other visits unknown.")
        meta = provenance(URL, OWNER, latest_data=stamp, licence="© Health NZ or Crown. CC BY 4.0 with exclusions. Reformatted.")
        meta.update(info, page_updated=stamp, timezone="Pacific/Auckland", listed=len(rows), returned=len(selected), total=len(selected),
                    paging_complete=True, notice=NOTICE)
        if empty:
            meta["partial"] = True
        data = result_envelope(selected, meta)
        warnings = [f"{area} has no visit rows. Schedule unknown. Confirm visits with Health NZ." for area in empty]
        if meta.get("skipped"):
            warnings.append(f"Skipped {meta['skipped_count']} unreadable rows: " + ", ".join(meta["skipped"]))
        for row in rows:
            place = f"{row['region']} / {row['community']}"
            if not row["location"]:
                warnings.append(f"{place}: venue unknown")
            if any(v["past"] is None and "TBC" not in v["published"].upper() for v in row["windows"]):
                warnings.append(f"{place}: unverified dates, past status unknown ({row['published_dates']})")
        if warnings:
            data["warnings"] = warnings
        return data
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify clinic schedules ({exc}). Check Health NZ.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| updated", meta["page_updated"], "|", meta["total"], "of", meta["listed"], "rows")
        print(NOTICE)
        if "schedule_phone" in meta:
            print("Mobile schedule enquiries", meta["schedule_phone"])
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["region"], "|", row["community"], "|", row["location"])
            if row["region_note"]:
                print(row["region_note"])
            if len(row["year_headings"]) > 1:
                print("Repeated under", *row["year_headings"])
            for visit in row["windows"]:
                print("  ", visit["published"], "(past status unknown)" if visit["past"] is None else "(past)" if visit["past"] else "")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
