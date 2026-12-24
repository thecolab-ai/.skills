#!/usr/bin/env python3
"""Read one NSW Legislative Assembly district's 2023 final check count."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "pastvtr.elections.nsw.gov.au"
ROOT = f"https://{HOST}"
INDEX = ROOT + "/SG2301/LA/results"
MAINTENANCE = "https://elections.nsw.gov.au/service-maintenance-schedule"
OWNER = "NSW Electoral Commission"
CREDIT = "© State of New South Wales through the NSW Electoral Commission"
LICENCE = "Main site CC BY 4.0. Archive coverage unconfirmed. See licence link and exclusions in SKILL.md."
NOTE = ("Selected and reformatted 25 March 2023 check count. Final percentages exclude exhausted votes. "
        "Current representation unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def table(text, opening):
    if "</html>" not in text or "\ufffd" in text or "Saturday 25 March 2023" not in text:
        raise ValueError("Incomplete or unexpected election page")
    found = re.findall(opening + r"(.*?)</table>", text, re.S)
    if len(found) != 1:
        raise ValueError("Missing or repeated election table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", found[0], re.S)
    if len(rows) != found[0].count("<tr"):
        raise ValueError("Unreadable election table row")
    empty_page.no_next_page(text)
    return rows


def directory(text):
    rows = table(text, r'<table class="contest-areas">')
    if not rows or "LA DoP" not in clean(rows[0]):
        raise ValueError("Unexpected district headers")
    districts = {}
    for row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 5:
            raise ValueError("Incomplete district entry")
        label = clean(cells[0])
        name = label.removesuffix("*").strip()
        links = re.findall(r'href="(/SG2301/LA/[a-z-]+/dop/dop)"', cells[2])
        if not name or plain(name) in districts or len(links) != 1 or clean(cells[2]) != "LA DoP":
            raise ValueError("Unexpected district or distribution link")
        districts[plain(name)] = (name, ROOT + links[0], label.endswith("*"))
    if not districts:
        raise ValueError("Empty district directory")
    return districts


def count(value):
    if not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})*", value):
        raise ValueError("Invalid vote count")
    return int(value.replace(",", ""))


def parse(text, district):
    rows = table(text, r"<table\b[^>]*>")
    heading = "LA Check Count Final Results - Distribution of Preferences - " + district
    if [clean(h) for h in re.findall("<report>(.*?)</report>", text, re.S)] != [heading]:
        raise ValueError("Wrong district or count stage")
    stamps = re.findall(r'<span class="district-timestamp">(.*?)</span>', text, re.S)
    if len(stamps) != 1:
        raise ValueError("Missing page modification time")
    stamp = datetime.strptime(clean(stamps[0]), "Page content last changed: %d/%m/%Y %H:%M:%S")
    if stamp.date().isoformat() < "2023-03-25":
        raise ValueError("Unexpected report date")
    data = [re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S) for row in rows[2:]]
    if len(data) < 8:
        raise ValueError("Incomplete distribution of preferences")
    size = len(data) - 6
    header = ["Candidates", "First Preference Votes"] + ["Votes Distributed", "Progressive Totals"] * (size - 2) + [""]
    if [clean(c) for c in data[0]] != header or any(len(row) != len(header) for row in data):
        raise ValueError("Unexpected candidate or count columns")
    totals = [[clean(c) for c in row] for row in data[-5:]]
    if [r[0] for r in totals] != ["Total Votes in Count", "Exhausted Votes", "Informal",
                                  "Total Votes / Ballot Papers", "Absolute Majority"]:
        raise ValueError("Unexpected summary rows")
    formal = count(totals[0][1])
    continuing, exhausted, informal, ballots, majority = [count(row[-2]) for row in totals]
    if (continuing + exhausted != formal or formal + informal != ballots or
            count(totals[3][1]) != ballots or count(totals[2][1]) != informal):
        raise ValueError("Ballot totals do not reconcile")

    candidates = []
    for row in data[1:-5]:
        parts = re.split(r"<br\s*/?>", row[0], flags=re.I)
        if len(parts) != 2 or not clean(parts[0]):
            raise ValueError("Invalid candidate details")
        first = clean(row[1]).removeprefix("ELECTED ")
        final, percent = clean(row[-2]), clean(row[-1])
        elected = final.startswith("ELECTED ")
        votes = count(final.removeprefix("ELECTED ")) if final else None
        if votes is None:
            if percent or sum(clean(c) == "EXCLUDED" for c in row) != 1:
                raise ValueError("Missing exclusion or final votes")
        elif (not re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}%", percent) or continuing <= 0 or
              abs(float(percent[:-1]) - 100 * votes / continuing) > 0.00501):
            raise ValueError("Inconsistent final percentage")
        candidates.append(dict(name=clean(parts[0]), party=clean(parts[1]) or None,
                               first_preferences=count(first), final_votes=votes,
                               final_percent=percent or None, elected=elected))
    finalists = [c for c in candidates if c["final_votes"] is not None]
    winners = [c for c in finalists if c["elected"]]
    if (len(finalists) != 2 or len(winners) != 1 or winners[0]["final_votes"] < majority
            or sum(c["first_preferences"] for c in candidates) != formal
            or sum(c["final_votes"] for c in finalists) != continuing
            or len({c["name"] for c in candidates}) != size):
        raise ValueError("Candidate totals or elected flags inconsistent")
    return dict(district=district, election_date="2023-03-25", page_changed=stamp.isoformat(),
                formal=formal, informal=informal, ballots=ballots, exhausted=exhausted,
                final_continuing=continuing, final_absolute_majority=majority, candidates=candidates)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST, "elections.nsw.gov.au"}, timeout=18, max_bytes=600_000)
    if final == MAINTENANCE:
        raise nzfetch.FetchError(f"NSW Electoral Commission archive unavailable. Redirected to {MAINTENANCE}")
    if final != url:
        raise ValueError(f"Unexpected NSW election archive redirect to {final}")
    return body.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("district")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        key = plain(args.district)
        if not key:
            raise InputError("Supply the district name")
        areas = directory(fetch(INDEX))
        if key not in areas:
            raise InputError(f"Unknown 2023 district. Check {INDEX}")
        district, url, recount = areas[key]
        row = parse(fetch(url), district)
        row["recount_marked"] = recount
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    meta = provenance(url, OWNER, licence=LICENCE)
    meta.update(index_url=INDEX, credit=CREDIT, note=NOTE, candidate_count=len(row["candidates"]), total=1,
                returned=1, paging_complete=True)
    return result_envelope([row], meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m, r = data["meta"], data["results"][0]
        print(f"{CREDIT}\n{LICENCE}\n{NOTE}\n{m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{r['district']} | recount marked {r['recount_marked']} | changed {r['page_changed']} (zone unspecified)")
        print(f"{r['ballots']} ballots, {r['formal']} formal, {r['informal']} informal, "
              f"{r['exhausted']} exhausted, {r['final_continuing']} continuing")
        print(f"All {m['candidate_count']} candidates | final absolute majority {r['final_absolute_majority']}")
        for c in r["candidates"]:
            result = "excluded" if c["final_votes"] is None else f"{c['final_votes']} ({c['final_percent']})"
            print(f"{c['name']} ({c['party'] or 'unknown'}) | first {c['first_preferences']} | "
                  f"final {result}", "ELECTED" if c["elected"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
