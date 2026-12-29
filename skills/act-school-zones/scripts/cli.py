#!/usr/bin/env python3
"""Read one ACT public school Priority Enrolment Area suburb entry."""
import unicodedata
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


URL = "https://www.act.gov.au/education-and-training/find-a-school-and-enrol/find-a-school-in-your-priority-enrolment-area"
OWNER = "ACT Government"
LICENCE = ("© Australian Capital Territory. Reformatted extract under CC BY 4.0 "
           "https://creativecommons.org/licenses/by/4.0/ with exceptions.")
WARNING = ("Read the full entry and changes together. School year, year level and street can "
           "change the result. Shared zones do not guarantee a particular school. "
           "Change notices match the suburb name anywhere, including in school names.")


def key(text):
    return plain(text)


def lines(markup):
    markup = re.sub(r'<(?:br\b[^>]*|/?(?:p|li|h3|strong)\b[^>]*)>', "\n", markup)
    text = html.unescape(re.sub(r"<[^>]*>", "", markup))
    return [" ".join(s.split()) for s in text.splitlines() if s.strip()]


def changes(section, suburb):
    entries = re.findall(r'<span class="act-h5">([^<]+)</span>.*?'
                         r'<div class="act-accordion__section__content">(.*?)</div>', section, re.S)
    if not entries or len(entries) != section.count('class="act-h5"') or len(entries) != section.count('section__content'):
        raise ValueError("unrecognised change notices")
    matches = []
    for title, body in entries:
        words = lines(body)
        if not words or "<div" in body:
            raise ValueError("incomplete notice")
        title = html.unescape(title)
        if re.search(r"\b" + re.escape(key(suburb)) + r"\b", key(" ".join([title, *words]))):
            matches.append({"heading": title, "text": " ".join(words)})
    return matches


def school_details(schools):
    if "\ufffd" in html.unescape(schools) or re.search(r"<(?:del|s|strike)\b|line-through", schools, re.I):
        raise ValueError("unreadable school name")
    parts = lines(schools)
    if not ({"Primary school", "Preschool to Year 2", "Preschool to year 2"} & set(parts)
            and {"High school", "College"} <= set(parts) and parts[-1] != "College"):
        raise ValueError("incomplete school levels")
    levels = {"Primary school", "Preschool to Year 2", "Preschool to year 2", "High school", "College"}
    for index, part in enumerate(parts):
        if part in levels and (index + 1 == len(parts) or parts[index + 1] in levels or
                               parts[index + 1].startswith(("Preschool to year 2 applicants", "You live in a shared"))):
            raise ValueError("missing school after level heading")
    return parts


def parse(text, suburb, today):
    text = visible_html(text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    if ("<!--" in text or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", text, re.I)
            or re.search(r"""<a\b[^>]*\bhref\s*=\s*["']?\?page=\d+""", text, re.I)):
        raise ValueError("incomplete or paged school table")
    dates = re.findall(r"Last updated:\s*(\d{1,2} [A-Za-z]+ \d{4})", text)
    sections = re.findall(r'<h2>PEA changes</h2>(.*?)<h2>(20\d\d) and (20\d\d) Priority Enrolment Areas</h2>',
                          text, re.S)
    tables = re.findall(r'<table [^>]*id="PEATable">(.*?)</table>', text, re.S)
    if len(dates) != 1 or len(sections) != 1 or len(tables) != 1:
        raise ValueError("missing or repeated school table, year heading or date")
    modified = datetime.strptime(dates[0], "%d %B %Y").date()
    section, first, last = sections[0]
    if modified > today or int(last) != int(first) + 1:
        raise ValueError("inconsistent years or update date")
    table = tables[0]
    if re.findall(r'<th [^>]*>([^<]+)</th>', table) != ["Suburb", "Schools"] or "</tbody>" not in table:
        raise ValueError("changed table header or incomplete body")
    body, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if (not rows or len(rows) + 1 != table.count("<tr") or len(rows) != body.count("</tr>")
            or sum(row.count("<td") for row in rows) != table.count("<td")):
        raise ValueError("missing or changed suburb rows")
    results, skipped, seen = [], [], set()
    total = 0
    for index, raw in enumerate(rows, 1):
        match = re.fullmatch(r'<tr><td class="act-h4" headers="PEATabler1c1">(.*?)</td>'
                             r'<td headers="PEATabler1c2">(.*?)</td></tr>', raw, re.S)
        if not match or raw.count("<td") != 2 or raw.count("</td>") != 2:
            label = lines(raw.split("</td>", 1)[0])
            skipped.append(f"row {index}" + (f" ({label[0]})" if label else ""))
            if label and key(label[0]) == key(suburb):
                total += 1
            continue
        location, schools = match.groups()
        name = " ".join(html.unescape(location.split("<")[0]).split())
        if not key(name) or "\ufffd" in location:
            skipped.append(f"row {index}")
            continue
        if name in seen:
            raise ValueError("ambiguous suburb")
        seen.add(name)
        if key(name) != key(suburb):
            continue
        total += 1
        try:
            parts = school_details(schools)
        except ValueError:
            skipped.append(name)
            continue
        notes = [x for x in lines(location)[1:] if x != "See a map"]
        row = {"suburb": name, "area_notes": notes, "school_details": parts,
               "changes_mentioning_suburb": changes(section, name)}
        results.append(row)
    if not results:
        if skipped:
            raise ValueError("cannot verify suburb, skipped " + ", ".join(skipped))
        raise InvalidInput("unknown suburb, use the complete ACT suburb spelling from the table")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified.isoformat())
    warning = WARNING
    if today.year > int(last):
        warning = "Historical school years only. " + warning
    intro = text.split("<h2>PEA changes</h2>", 1)[0]
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S)
    scope = [" ".join(lines(p)) for p in paragraphs]
    scope = [p for p in scope if p.startswith("Specialist schools and early childhood schools ")]
    if len(scope) == 1:
        warning += " " + scope[0]
    meta.update(total=total, returned=len(results), complete=not skipped,
                skipped=skipped, skipped_count=len(skipped), suburbs_in_table=len(rows),
                school_years=[int(first), int(last)], warning=warning)
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("suburb")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        suburb = parser.parse_args(argv).suburb
        if not key(suburb):
            raise InvalidInput("supply a suburb")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.act.gov.au"}, timeout=14,
                                              max_bytes=1_000_000, expect_json=False)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != "www.act.gov.au" or target.query
                or unquote(target.path).rstrip("/") != urlsplit(URL).path):
            raise ValueError("redirect changed the school table")
        page = raw.decode("utf-8", "replace")
        return parse(page, suburb, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Canberra time zone unavailable", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"School zones unknown: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify school table: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        m = data["meta"]
        for row in data["results"]:
            print(row["suburb"], *m["school_years"], *row["area_notes"], sep=" · ")
            print(*row["school_details"], sep="\n")
            for change in row["changes_mentioning_suburb"]:
                print("PEA changes ·", change["heading"], "\n" + change["text"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        print(m["warning"])
        print(f"{OWNER} · updated {m['latest_data']} · retrieved {m['retrieved_at']}\n{URL}\n{LICENCE}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
