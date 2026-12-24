#!/usr/bin/env python3
"""Read the Northern Territory traffic fine tables."""
import argparse
from collections import Counter
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
URL = f"https://{HOST}/driving/driving-offences-and-penalties/traffic-offences-and-penalties"
OWNER = "Northern Territory Government"
LICENCE = "Copyright Northern Territory Government. Reuse restricted."
NT = timezone(timedelta(hours=9, minutes=30))
GROUPS = {
    "registration": "Driving an unregistered vehicle",
    "plates": "Driving without L or P plates",
    "licence": "Driving without your licence",
    "mobile": "Mobile phones and visual display units",
    "rail": "Railway crossing",
    "belt": "Seat belt",
    "speeding": "Speeding",
    "lights": "Traffic light",
}
WARNING = ("NT Government summary tables only. The page modification date may be old. "
           "Effective dates and current penalties unverified. Court outcomes and licence suspension "
           "are outside these tables. Missing points and N/A must not be interpreted as zero.")
WITHDRAWN = re.compile(r"<(?:s|strike|del|template)\b|\bhidden\b|display\s*:\s*none|line-through|\ufffd", re.I)


def normalise(value):
    return " ".join(value.casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed penalty tables")


def read_table(section, group):
    table, = re.findall(r"<table\b.*?</table>", section, re.S | re.I)
    body, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S | re.I)
    require(not WITHDRAWN.search(section.replace(body, "")))
    require(not clean(section.split("</table>")[-1]))
    columns = ["Offence", "Fine"] if group == "registration" else ["Offence", "Fine", "Demerit points"]
    header = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', table, re.I | re.S)
    keys = [key for key, _ in header]
    require([clean(title) for _, title in header] == columns and len(set(keys)) == len(columns))
    chunks = re.split(r"(<tr\b.*?</tr\s*>)", body, flags=re.I | re.S)
    records = chunks[1::2]
    require(len(records) == len(re.findall(r"<tr\b", body, re.I)) == len(re.findall(r"</tr\s*>", body, re.I)))
    require(records or clean(body))
    rows, skipped = [], []
    for pos, gap in enumerate(chunks[::2]):
        if clean(gap) or re.search(r"<t[dh]\b", gap, re.I):
            skipped.append(f"{group} outside row {pos}: {clean(gap)}")
    for pos, row in enumerate(records, 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', row, re.S | re.I)
        values = [clean(raw) for _, raw in cells]
        offence = values[0] if values else ""
        if (not offence or [key for key, _ in cells] != keys or row.lower().count("<td") != len(keys)
                or WITHDRAWN.search(row) or clean(row) != " ".join(values)
                or not re.fullmatch(r"\$(?:[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)", values[1])
                or len(values) == 3 and not re.fullmatch(r"N/A|[0-9]+", values[2])):
            skipped.append(f"{group} row {pos} {offence}")
            continue
        rows.append(dict(group=group, section=GROUPS[group], offence=offence, fine_aud=values[1],
                         demerit_points_text=values[2] if len(values) == 3 else None))
    counts = Counter(normalise(r["offence"]) for r in rows)
    for r in rows:
        if counts[normalise(r["offence"])] > 1:
            skipped.append(f"{group} duplicate {r['offence']}")
    return [r for r in rows if counts[normalise(r["offence"])] == 1], skipped


def parse(page, now):
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page and "</html>" in page and not re.search(r"""rel=['"]next""", page, re.I))
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S").replace(tzinfo=NT)
    modified, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S")
    require(edited <= generated.replace(tzinfo=None) and -timedelta(minutes=5) <= now - generated <= timedelta(days=1))
    main, = re.findall(r"<h1>Traffic offence fines and demerit points</h1>(.*?)<h2>Penalty units</h2>", page, re.S)
    require(page.lower().count("<table") == page.lower().count("</table>") == len(GROUPS))
    parts = re.split(r"<h2>(.*?)</h2>", main, flags=re.S)
    titles = parts[1::2]
    require(len(titles) == len(set(titles)) and set(titles) == {*GROUPS.values(), "Serious driving offences"})
    sections = dict(zip(titles, parts[2::2]))
    rows, skipped = [], []
    for group, title in GROUPS.items():
        valid, errors = read_table(sections[title], group)
        rows.extend(valid)
        skipped.extend(errors)
    require(rows)
    return edited.date().isoformat(), generated.isoformat(), rows, skipped


def lookup(args):
    search = normalise(args.search or "")
    if args.search is not None and not any(c.isalnum() for c in search):
        raise Invalid("enter an offence or section name")
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    modified, generated, rows, skipped = parse(page, datetime.now(timezone.utc))
    group = [r for r in rows if args.group in ("all", r["group"])]
    require(group)
    selected = [r for r in group if search in normalise(r["offence"]) or search in normalise(r["section"])]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
    meta.update(page_generated=generated, total_parsed=len(rows), returned=len(selected), warning=WARNING,
                currency="AUD", paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                match="matched" if selected else ("unknown" if skipped else "no match"))
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| page modified", m["latest_data"], "| generated", m["page_generated"],
          "| retrieved", m["retrieved_at"])
    print(WARNING)
    print(m["returned"], "of", m["total_parsed"], "offences", m["match"])
    if m["partial"]:
        print("Partial list. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        print(r["section"], r["offence"], "AUD " + r["fine_aud"],
              "demerit points " + (r["demerit_points_text"] or "not tabulated"), sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=["all", *GROUPS])
    parser.add_argument("--search")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify traffic fine tables or dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
