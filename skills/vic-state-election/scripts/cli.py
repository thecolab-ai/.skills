#!/usr/bin/env python3
"""Read one declared 2026 Victorian Legislative Assembly result."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "vec.vic.gov.au"
PATH = "/results/2026-results/district-election-page"
INDEX = "https://" + HOST + PATH
OWNER = "Victorian Electoral Commission"
LICENCE = "CC BY 4.0 with exceptions"
TIME_NOTE = "District index update, Australia/Melbourne assumed (no zone shown)"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def single(pattern, body):
    matches = re.findall(pattern, body, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated VEC result field")
    return matches[0]


def district(index, query):
    text = clean(index)
    if "Declared / Final 88 / 88 (100%)" not in text:
        raise ValueError("Incomplete district declarations")
    stamp = single(r"Last updated: (\w+, \d+ \w+ \d{4} \d\d:\d\d:\d\d)", text)
    zone = ZoneInfo("Australia/Melbourne")
    updated = datetime.strptime(stamp, "%A, %d %B %Y %H:%M:%S").replace(tzinfo=zone)
    if updated.date().isoformat() < "2026-11-28" or updated > datetime.now(zone):
        raise ValueError("Unexpected update for 2026 election")
    seats = {}
    for attrs, body in re.findall(r'<a ([^>]*class="results-area-link"[^>]*)>(.*?)</a>', index, re.S):
        name = single(r'data-area-name="([A-Za-z -]+) District"', attrs)
        path = PATH + "/results-by-district/" + name.replace(" ", "-") + "-District-results"
        if single(r'href="([^"]+)"', attrs) != path:
            raise ValueError("Unexpected district link")
        elected = clean(single(r'<span class="results-area__elected-name">(.*?)</span>', body))
        if not elected or name.casefold() in seats:
            raise ValueError("Incomplete or duplicate district")
        seats[name.casefold()] = (name, "https://" + HOST + path, elected, updated.isoformat())
    if len(seats) != 88:
        raise ValueError("Expected 88 declared districts")
    key = query.casefold().removesuffix(" district")
    if key not in seats:
        raise InputError("Unknown 2026 Victorian district. Supply the exact name")
    return seats[key]


def count(s):
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})*", s):
        raise ValueError("Invalid ballot count")
    return int(s.replace(",", ""))


def votes(tables, label, formal):
    matches = []
    for table in tables:
        headings = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        if headings == ["Candidate", "Party", label, "% votes"]:
            matches.append(table)
    if len(matches) != 1:
        raise ValueError(f"Expected one {label} table")
    rows = {}
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", matches[0], re.S):
        if "<th" in tr:
            continue
        name, party, value, pct = [clean(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if not name or name in rows or not re.fullmatch(r"\d+\.\d+%", pct):
            raise ValueError("Missing or duplicate candidate or invalid vote share")
        amount = count(value)
        if abs(amount * 100 / formal - float(pct[:-1])) > 0.006:
            raise ValueError("Vote share does not match formal count")
        rows[name] = dict(candidate=name, party=party or None, votes=amount, share=pct)
    if sum(r["votes"] for r in rows.values()) != formal:
        raise ValueError(f"{label} do not sum to formal votes")
    return rows


def parse(page, name, declared):
    if "\ufffd" in page or clean(single(r"<h1>(.*?)</h1>", page)) != name + " District results":
        raise ValueError("Unexpected district result page")
    winner = clean(single(r"<h2>Elected member</h2>\s*<p>\s*<b>(.*?)</b>", page))
    summary = clean(single(r'Votes counted</h2>\s*<ul>(.*?)</ul>', page))
    enrolled, formal, informal, total = [
        count(single(label + r": ([\d,]+)(?= |$)", summary))
        for label in ("Total enrolled voters", "Formal votes", "Informal votes", "Total votes")
    ]
    if not formal or formal + informal != total or total > enrolled:
        raise ValueError("Inconsistent ballot totals")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    first = votes(tables, "1st pref. votes", formal)
    final = votes(tables, "Votes after distribution", formal)
    if len(final) != 2 or any(c not in first or first[c]["party"] != r["party"] or
                              first[c]["votes"] > r["votes"] for c, r in final.items()):
        raise ValueError("Inconsistent distribution table")
    if winner not in final or final[winner]["votes"] * 2 < formal or declared.rstrip(", ") != (
            winner + (", " + final[winner]["party"] if final[winner]["party"] else "")):
        raise ValueError("Elected member and count disagree")
    return dict(district=name, elected=winner, enrolled=enrolled, formal=formal, informal=informal,
                total_votes=total, first_preferences=list(first.values()), after_distribution=list(final.values()))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("district")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if not args.district.strip():
            raise InputError("Supply the district name")
        opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=900_000)
        name, url, declared, stamp = district(nzfetch.fetch_text(INDEX, **opts), args.district.strip())
        result = parse(nzfetch.fetch_text(url, **opts), name, declared)
    except (ValueError, LookupError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(latest_data_meaning=TIME_NOTE, index=INDEX, election="2026 Victoria Legislative Assembly",
                declared_districts=88, returned=1, paging_complete=True, candidates=len(result["first_preferences"]))
    return result_envelope([result], meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(f"© {OWNER} | {LICENCE} | {meta['source_url']}")
        print(f"{TIME_NOTE} {meta['latest_data']}, retrieved {meta['retrieved_at']}")
        print(f"{meta['election']} | {row['district']} (1 of 88 declared) | Elected: {row['elected']}")
        print(f"Enrolled {row['enrolled']} | Total votes {row['total_votes']} | "
              f"Formal {row['formal']} | Informal {row['informal']}")
        for key in ("first_preferences", "after_distribution"):
            print(key.replace("_", " ").capitalize(), f"({len(row[key])})")
            for r in row[key]:
                print(f"{r['candidate']} | {r['party'] or 'party not stated'} | {r['votes']} | {r['share']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
