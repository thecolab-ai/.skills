#!/usr/bin/env python3
"""Read NSW Registry fees and processing time tables by topic."""
import argparse
from datetime import date, datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.nsw.gov.au/departments-and-agencies/births-deaths-marriages/fees-and-processing-times"
OWNER = "NSW Registry of Births, Deaths & Marriages"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
# Expected section titles and table widths in source order.
TOPICS = {
    "newborn": ("Birth certificates: newborn babies", (2,)),
    "birth": ("Birth certificates", (3, 3, 3)),
    "marriage": ("Marriage certificates", (3, 3, 3)),
    "single-status": ("Single status certificates", (3,)),
    "family-history": ("Family history certificates", (2,)),
    "death": ("Death certificates", (3,)),
    "beneficiaries": ("Beneficiaries Search (Section 50)", (3,)),
    "relationship": ("Registered relationship", (3, 3, 3, 3)),
    "name": ("Change of name registration", (3,)),
    "name-replacement": ("Change of name replacement certificate", (3,)),
    "sex": ("Change of sex", (3,)),
    "adoption": ("Adoption certificates", (2,)),
    "parent": ("Adding or removal of a parent", (3, 3)),
    "weddings": ("Registry weddings", (3,)),
    "original": ("Application for original registration documentation", (2,)),
    "pregnancy-loss": ("Recognition of early pregnancy loss certificate", (2,)),
    "disaster": ("In the event of a natural disaster", (2,)),
    "corrections": ("Corrections to a certificate", (2,)),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", "").split())


def table(fragment, width, topic):
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", fragment, re.S)
    if len(lines) < 2 or len(lines) != fragment.count("<tr") or re.search(r"(row|col)span", fragment):
        raise ValueError("Incomplete or merged table")
    rows = []
    for line in lines:
        cells = [clean(c) for _, c in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", line, re.S)]
        if (len(cells) != width or clean(line) != " ".join(filter(None, cells))
                or not all(cells[:2]) or (not cells[-1] and "passport office" not in cells[0])):
            raise ValueError("Missing or unexpected registry cell")
        rows.append([c or None for c in cells])
    if width == 3:
        if topic == "weddings":
            if rows[0] != ["Ceremony type", "Venue", "Fees"]:
                raise ValueError("Changed ceremony columns")
        elif not (rows[0][1].startswith("Standard service") and rows[0][2].startswith("Priority service")):
            raise ValueError("Changed service columns")
    if topic in ("birth", "marriage", "death", "single-status", "name-replacement"):
        if not re.fullmatch(r"Standard service \$[0-9]+(?:\.[0-9]{2})?", rows[0][1]):
            raise ValueError("Missing standard fee")
        if "only" not in rows[0][0] and "$" not in rows[0][2]:
            raise ValueError("Missing priority fee")
        if not all(any(row[0].startswith(channel) for row in rows)
                   for channel in ("Postal application", "Via Service NSW")):
            raise ValueError("Missing application channel")
    if topic not in ("pregnancy-loss", "corrections", "disaster") and not re.search(r"\$[0-9]", fragment):
        raise ValueError("Missing fee")
    return rows


def section(topic, fragment):
    title, widths = TOPICS[topic]
    parts = re.split(r"(<table\b.*?</table>)", fragment, flags=re.S)
    if (len(parts) != 2 * len(widths) + 1 or fragment.count("<table") != len(widths)
            or fragment.count("</table>") != len(widths)):
        raise ValueError(f"Unexpected tables in {title}")
    blocks = []
    for i, part in enumerate(parts):
        if i % 2:
            blocks.append(dict(rows=table(part, widths[i // 2], topic)))
        elif clean(part):
            blocks.append(dict(note=clean(part)))
    result = dict(topic=topic, title=title, blocks=blocks)
    if "processing times are in business days" in clean(fragment).lower() and "weeks" in clean(fragment):
        result["warning"] = "Source uses weeks in the table and business days in a note. Keep both units."
    return result


def parse(page, today):
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete registry page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = date.fromisoformat(stamp)
    label, = re.findall(r"Fees listed on this page are current as of (\d+ \w+ \d{4})\.", page)
    effective = datetime.strptime(label, "%d %B %Y").date()
    if not effective <= modified <= today or effective < date(today.year - (today.month < 7), 7, 1):
        raise ValueError("Outdated or inconsistent fee dates")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    titles = [clean(part) for part in parts[1::2]]
    start = titles.index(TOPICS["newborn"][0])
    stop = titles.index("Contact us")
    if titles[start:stop] != [title for title, _ in TOPICS.values()]:
        raise ValueError("Changed registry sections")
    intro = clean(parts[2 * start])
    notes = []
    for prefix in ("Processing times are for", "Our processing times do not include",
                   "Priority services are only", "Some certificates will incur",
                   "If your application requires international postage"):
        note, = re.findall(re.escape(prefix) + r".*?\.(?= |$)", intro)
        notes.append(note)
    records = [section(topic, parts[2 * i + 2]) for i, topic in enumerate(TOPICS, start)]
    return records, dict(fees_as_of=effective.isoformat(), latest_data=stamp, conditions=notes)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=TOPICS, nargs="?", help="omit for the full schedule")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=15, max_bytes=700000)
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        records, dates = parse(page, now.date())
        found = [r for r in records if not args.topic or r["topic"] == args.topic]
        meta.update(**dates, retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    total=len(records), returned=len(found), paging_complete=True,
                    currency="AUD", timezone="Australia/Sydney")
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify registry schedule: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, CREDIT)
        print(f"AUD as of {m['fees_as_of']} | updated {m['latest_data']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']}/{m['total']} sections | NSW local time |", *m["conditions"])
        for record in data["results"]:
            print(record["title"], record.get("warning", ""))
            for block in record["blocks"]:
                if "note" in block:
                    print(block["note"])
                else:
                    print()
                    for row in block["rows"]:
                        print(" | ".join(c or "[blank]" for c in row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
