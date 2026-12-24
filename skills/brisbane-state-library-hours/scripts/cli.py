#!/usr/bin/env python3
"""Read the State Library of Queensland opening hours tables in Brisbane."""
import html
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.slq.qld.gov.au"
URL = "https://" + HOST + "/visit/opening-hours"
OWNER = "State Library of Queensland"
LICENCE = "© State of Queensland (State Library of Queensland). Website text CC BY 4.0."
SEASON = "Holiday opening hours"
PUBLIC = "Public holiday opening hours"
EXCEPTIONS = "Exceptional dates"
NOTE = ("Published table labels only. No update date or verified schedule year. Freshness unknown. "
        "Check holiday tables and exceptions separately. No live opening status or inferred dates.")
HIDDEN = re.compile(r"<(?:del|strike|s|template)\b|line-through|display\s*:\s*none|"
                    r"visibility\s*:\s*(?:collapse|hidden)|\s(?:hidden|colspan|rowspan)(?=[\s=/>])", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(value):
    return " ".join(plain(value).replace("&", " ").split())


def cells(row):
    return re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)


def validate(raw, values):
    if re.search(r"</?th\b", raw, re.I):
        raise ValueError("Unexpected header cell")
    if (not all(clean(v) for v in values) or HIDDEN.search(raw) or "\ufffd" in unescape(raw)
            or raw.count("<td") != len(values) or raw.count("</td>") != len(values)):
        raise ValueError("Blank, damaged, hidden or merged cells")


def holiday_columns(raw):
    values = cells(raw)
    validate(raw, values)
    labels = [clean(v) for v in values]
    if len(labels) < 2 or labels[0] != "Space" or len(set(labels)) != len(labels):
        raise ValueError("Unverified holiday headings")
    covered = set()
    for label in labels[1:]:
        span, month = label.split()
        ends = re.split("[–-]", span)
        if len(ends) > 2:
            raise ValueError("Invalid holiday span")
        days = [datetime.strptime(f"2000 {d} {month}", "%Y %d %b") for d in ends]
        if days[0] > days[-1]:
            raise ValueError("Reversed holiday span")
        for day in range(days[0].day, days[-1].day + 1):
            key = (days[0].month, day)
            if key in covered:
                raise ValueError("Overlapping holiday periods")
            covered.add(key)
    return labels[1:]


CLOCK = r"\b(?:(?:0?[1-9]|1[0-2])(?:[.:][0-5]\d)?\s*(?:am|pm)|12\s+noon)\b"
TIME_RANGE = re.compile(rf"{CLOCK}\s*(?:[–—-]|to)\s*{CLOCK}", re.I)


def hours(value):
    lines = [clean(s) for s in re.split(r"<br\s*/?>|</p>", value, flags=re.I) if clean(s)]
    for line in lines:
        remainder = TIME_RANGE.sub(" ", line)
        if re.search(r"\d\s*(?:am|pm)\b|\bnoon\b|[–—]", remainder, re.I):
            raise ValueError("Invalid or incomplete time range")
    return lines


def check_exception(label):
    match = re.fullmatch(r".+ \((\d{1,2} [A-Za-z]{3})\)", label)
    if not match:
        raise ValueError("Unrecognised exception date")
    # Allow leap day without assigning any schedule year.
    try:
        datetime.strptime("2000 " + match[1], "%Y %d %b")
    except ValueError as exc:
        raise ValueError("Invalid exception date") from exc


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (f'href="{URL}" rel="canonical"' not in page or "</html>" not in page or "<!--" in page
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|>\s*Load more\b""", page, re.I)):
        raise ValueError("Unexpected, incomplete or paged hours report")
    empty_page.no_next_page(page)
    (prefix, body), = re.findall(r"(<main\b.*?>)Regular opening hours</h2>(.*?)</main>", page, re.S)
    groups = re.findall(r"<h([24])>(.*?)</h\1>\s*<table class=\"table\"><tbody>(.*?)</tbody></table>", body, re.S)
    if not groups or len(groups) != page.count("<table") or len(groups) != page.count("</table>"):
        raise ValueError("Unverified table headings or count")
    outside = re.sub(r"<h[24]>.*?</table>", " ", body, flags=re.S)
    if HIDDEN.search(prefix) or HIDDEN.search(outside):
        raise ValueError("Hidden or altered schedule section")
    extra = clean(outside)
    results, notices, skipped, sections = [], [], [], set()
    for tag, header, table in groups:
        section = clean(header)
        if (not section or HIDDEN.search(header) or section in sections
                or (tag == "2") != (section in (PUBLIC, EXCEPTIONS, SEASON))):
            raise ValueError("Unexpected or repeated section heading")
        sections.add(section)
        items = re.findall(r"<tr\b.*?</tr>", table, re.S)
        if (not items or len(items) != table.count("<tr") or len(items) != table.count("</tr>")
                or re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S).strip()):
            raise ValueError("Incomplete table")
        periods = None
        if section == SEASON:
            periods = holiday_columns(items.pop(0))
            if not items:
                raise ValueError("No holiday rows")
        counts = Counter(clean(v[0]).casefold() for v in map(cells, items) if v)
        for pos, raw in enumerate(items, 1):
            values = cells(raw)
            label = clean(values[0]) if values else None
            try:
                if len(values) != (len(periods) + 1 if periods else 2):
                    raise ValueError("Changed row width")
                validate(raw, values)
                if counts[label.casefold()] > 1:
                    raise ValueError("Repeated label in section")
                if section == EXCEPTIONS:
                    check_exception(label)
                if section in (PUBLIC, EXCEPTIONS):
                    notices.append(dict(section=section, label=label, hours=hours(values[1])))
                elif periods:
                    results.append(dict(section=section, space=label,
                                        periods=[dict(label=k, hours=hours(v)) for k, v in zip(periods, values[1:])]))
                else:
                    results.append(dict(section=section, space=label, hours=hours(values[1])))
            except ValueError as exc:
                skipped.append(dict(section=section, position=pos, label=label, reason=str(exc)))
    if not results or not {PUBLIC, EXCEPTIONS} <= sections:
        raise ValueError("Missing space or exception tables")
    warnings = []
    if not {"Level 1", "Levels 2 & 3", "Level 4", "Anzac Square & Memorial Galleries"} <= sections:
        warnings.append("One or more regular sections are unverified.")
    if SEASON not in sections:
        warnings.append("Seasonal table absent. Seasonal hours unknown.")
    if extra:
        warnings.append("Additional page text: " + extra)
    return results, dict(holiday_notes=notices, total=len(results) + len(notices) + len(skipped),
                         skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or warnings),
                         warnings=warnings, paging_complete=True, freshness="unknown", note=NOTE,
                         timezone="AEST (UTC+10)")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--space", help="part of a space name, ignoring accents and case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.space or "")
        if args.space is not None and not term:
            raise Invalid("Supply nonblank space text")
        source = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1500000, same_page=True)
        rows, info = parse(source)
        selected = [r for r in rows if term in fold(r["space"])]
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(**info, returned=len(selected), notes_count=len(info["holiday_notes"]))
        if not selected:
            return error_envelope(6 if info["partial"] else 2, "No match in readable space rows.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Hours unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify hours. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], m.get("skipped") or "", file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", m["retrieved_at"])
        print(m["timezone"], NOTE)
        print(m["returned"], "space rows plus", m["notes_count"], "holiday notes of", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], *m["warnings"])
        for row in data["results"]:
            print(row["section"], row["space"], *row.get("hours", []), sep=" | ")
            for item in row.get("periods", []):
                print(" ", item["label"], *item["hours"], sep=" | ")
        for row in m["holiday_notes"]:
            print(row["section"], row["label"], *row["hours"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
