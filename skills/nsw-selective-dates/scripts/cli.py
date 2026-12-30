#!/usr/bin/env python3
"""Read NSW selective high school and opportunity class key dates."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "education.nsw.gov.au"
URL = (f"https://{HOST}/schooling/parents-and-carers/choosing-a-school-setting/"
       "selective-high-schools/application-process")
OWNER = "NSW Department of Education"
CREDIT = ("© State of New South Wales (Department of Education), 2023. "
          "CC BY 4.0 with exclusions. Extracted and reformatted.")
ENTRIES = {"shs": "Selective high school – Year 7", "oc": "Opportunity class – Year 5"}
NOTICE = ("NSW calendar dates. Opening dates do not confirm the system is accepting applications. "
          "Check the introductory notice. No individual test allocation or eligibility information.")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through|\shidden\b|display\s*:\s*none|"
                       r"visibility\s*:\s*(?:hidden|collapse)|rowspan|colspan", re.I)


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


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


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", re.sub(r"<br\s*/?>|</p>", " ", fragment))).split())


def activity_text(text):
    return re.sub(r"\bmakeup\b", "make up", plain(text))


def late_notice(page):
    # The department also answers this question outside the two date tables.
    tag = r"""<\w+\b[^>]*\sid\s*=\s*(?:"lateapp"|'lateapp'|lateapp(?=[\s>]))[^>]*>"""
    starts = list(re.finditer(tag, page, re.I))
    if not starts:
        return []
    start, = starts
    section, end, _ = page[start.start():].partition("</div>")
    paragraphs = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
    if (not end or not re.match(r"<div\s", section, re.I) or re.search(r"<div\b", section[1:], re.I)
            or WITHDRAWN.search(section) or "\ufffd" in clean(section)
            or clean(paragraphs.sub("", section)) != "Can I submit a late application?"):
        raise ValueError("Changed late application notice")
    notices = [clean(p) for p in paragraphs.findall(section)]
    if not notices or not all(notices):
        raise ValueError("Empty late application notice")
    return notices


def event(row, entry, year):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if (WITHDRAWN.search(row) or row.count("<td") != 3 or row.count("</td>") != 3 or len(cells) != 3
            or clean(cells[2]) or re.search(r"<(?!/?(?:br|p)\b)", "".join(cells))):
        raise ValueError("Changed or withdrawn activity")
    date_label, activity = map(clean, cells[:2])
    if not activity or "\ufffd" in activity or re.search(r"[*†‡]", activity):
        raise ValueError("Missing or damaged activity")
    match = re.fullmatch(r"([0-9]{1,2})(?: & ([0-9]{1,2}))? ([A-Z][a-z]+ [0-9]{4})", date_label)
    if not match:
        raise ValueError("Unknown date format")
    dates = [datetime.strptime(f"{day} {match[3]}", "%d %B %Y").date() for day in match.group(1, 2) if day]
    if (dates[0].year not in (year - 2, year - 1) or dates != sorted(set(dates))
            or ("placement" in activity.casefold() and dates[0].year != year - 1)
            or (entry == "oc" and "Selective High School" in activity)
            or (entry == "shs" and "Opportunity Class" in activity)):
        raise ValueError("Date or activity differs from intake")
    return dict(entry=entry, program=ENTRIES[entry], activity=activity,
                date_label=date_label, dates=[d.isoformat() for d in dates])


def chronological_conflicts(events):
    # The department lists each program in date order. Only isolate a
    # single outlier when removing it resolves every inverted pair.
    involved = set()
    candidates = {pos for pos, _ in events}
    for i, (pos, first) in enumerate(events):
        for later, second in events[i + 1:]:
            if first["dates"][-1] > second["dates"][0]:
                involved.update((pos, later))
                candidates.intersection_update((pos, later))
    return candidates if involved and len(candidates) == 1 else involved


def parse(page, now):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("<!--" in page or page.count("</html>") != 1 or page.count("<table") != 2 or page.count("</table>") != 2
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|pagination|>\s*Load more""", page, re.I)):
        raise ValueError("Incomplete or paginated application dates")
    stamp, = re.findall(r'name="dcterms.modified" content="([^"]+)"', page)
    visible, = re.findall(r"Last updated:</strong>\s*([^<]+)</p>", page)
    modified = datetime.fromisoformat(stamp)
    if (modified.tzinfo is None or modified.utcoffset() != modified.astimezone(now.tzinfo).utcoffset()
            or modified.date() != datetime.strptime(visible.strip(), "%d-%b-%Y").date()
            or modified > now):
        raise ValueError("Future or conflicting update dates")
    intro, = re.findall(r'<h1>Application process</h1>(.*?)<a\b[^>]*>Apply<', page, re.S)
    lead, *notices = [clean(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", intro, re.S)]
    if ("submit an application" not in lead or not notices or WITHDRAWN.search(intro)
            or any(not p or "\ufffd" in p for p in notices)):
        raise ValueError("Missing or changed submission notice")
    notices.extend(late_notice(page))
    blocks = re.findall(r"(<h3>[^<]+ entry in [0-9]{4}</h3><h4>Key dates</h4>.*?</table>)", page, re.S)
    if len(blocks) != 2:
        raise ValueError("Missing placement table")
    year = int(re.search(r"entry in ([0-9]{4})", blocks[0])[1])
    if (year > now.year + 2
            or any(int(y) != year for y in re.findall(r"entry in (\d{4})", " ".join(notices), re.I))):
        raise ValueError("Conflicting or unexpected intake")
    rows, skipped = [], []
    for entry, block in zip(ENTRIES, blocks):
        header, start, body = re.split(r"(<tbody\b[^>]*>)", block)
        columns = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
        if (not header.startswith(f"<h3>{ENTRIES[entry]} entry in {year}</h3>") or WITHDRAWN.search(header + start)
                or columns != ["Date", "Activity", ""] or "<td" in header or not re.search(r"</tbody>\s*</table>$", body)):
            raise ValueError("Changed intake heading or columns")
        raw = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        if (not raw or len(raw) != body.count("<tr") or len(raw) != body.count("</tr>")
                or sum(r.count("<td") for r in raw) != body.count("<td")):
            raise ValueError("Incomplete activity rows")
        parsed = []
        for pos, row in enumerate(raw, 1):
            try:
                parsed.append((pos, event(row, entry, year)))
            except ValueError as exc:
                cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
                skipped.append(dict(entry=entry, position=pos, activity=clean(cells[1]) if len(cells) > 1 else None,
                                    reason=str(exc)))
        counts = Counter(item["activity"].casefold() for _, item in parsed)
        unique = [(pos, item) for pos, item in parsed if counts[item["activity"].casefold()] == 1]
        conflicts = chronological_conflicts(unique)
        for pos, item in parsed:
            if pos in conflicts:
                skipped.append(dict(entry=entry, position=pos, activity=item["activity"],
                                    reason="Date conflicts with program chronology"))
            elif counts[item["activity"].casefold()] > 1:
                skipped.append(dict(entry=entry, position=pos, activity=item["activity"], reason="Duplicate activity"))
            else:
                rows.append(item)
    if not rows:
        raise ValueError("No verifiable current schedule")
    return stamp, year, notices, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", choices=ENTRIES)
    parser.add_argument("--activity", help="Part of the activity wording")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = plain(args.activity)
        if args.activity is not None and not term:
            raise Invalid("Enter nonblank activity text")
        page = read_page(URL, allowed_hosts={HOST}, timeout=20, max_bytes=700000)
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        stamp, year, notices, rows, skipped = parse(page, now)
        alternate = activity_text(args.activity)
        matches = [r for r in rows if (not args.entry or args.entry == r["entry"])
                   and (term in plain(r["activity"]) or alternate in activity_text(r["activity"]))]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=stamp)
        meta.update(total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE,
                    entry_year=year, submission_notices=notices)
        if ((now - datetime.fromisoformat(stamp)).days > 365
                or (rows and max(d for r in rows for d in r["dates"]) < now.date().isoformat())):
            meta["notice"] += " Old schedule or all listed dates have passed. Check for a newer intake."
        if not matches and any(not args.entry or s["entry"] == args.entry for s in skipped):
            return error_envelope(6, "An unreadable activity might match", meta)
        if not matches:
            return error_envelope(2, "No matching readable placement activity", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Cannot fetch placement dates. {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW placement dates ({exc})", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("partial"):
            print("Unknown entries", m["skipped"], file=sys.stderr)
    else:
        print("{licence}\n{source_url}\nEntry {entry_year} | updated {latest_data} | retrieved {retrieved_at} | "
              "{returned} of {total}".format(**m))
        print(m["notice"], *m["submission_notices"], sep="\n")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print("{program} | {date_label} | {activity}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
