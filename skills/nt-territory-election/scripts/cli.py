#!/usr/bin/env python3
"""Read the 2024 NT Territory election distribution of preferences for a division."""
import argparse
import unicodedata
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://ntec.nt.gov.au/elections/past-elections/legislative-assembly/2024-territory-election/results"
OWNER = "Northern Territory Electoral Commission"
TERMS = "© NT Electoral Commission. https://nt.gov.au/page/copyright-disclaimer-and-privacy"
DIVISIONS = ("Arafura|Araluen|Arnhem|Barkly|Blain|Braitling|Brennan|Casuarina|Daly|Drysdale|"
             "Fannie Bay|Fong Lim|Goyder|Gwoja|Johnston|Karama|Katherine|Mulka|Namatjira|"
             "Nelson|Nightcliff|Port Darwin|Sanderson|Spillett|Wanguri").split("|")
SCOPE = ("2024 election only. Counts show progressive votes in the distribution of preferences. "
         "Separate two candidate preferred (TCP) tallies can differ and are excluded.")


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def number(value):
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)", value):
        raise ValueError("Missing or invalid vote count")
    return int(value.replace(",", ""))


def table(page, name):
    block, = re.findall(r"""<table id=['"]table__""" + name + r"""['"][^>]*>(.*?)</table>""", page, re.S)
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", block, re.S)]
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", block, re.S)[1:]:
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(headers) or len(cells) != row.count("<td"):
            raise ValueError("Missing vote cells")
        rows.append(cells)
    if (not rows or len(rows) + 1 != block.count("<tr") or "rowspan" in block or "colspan" in block
            or block.count("<td") != len(rows) * len(headers)):
        raise ValueError("Incomplete results table")
    return headers, rows


def parse(page, division):
    identifier = ROOT + "/" + division.lower().replace(" ", "-")
    if (f'<meta name="dcterms.identifier" content="{identifier}"' not in page
            or not page.rstrip().endswith("</html>") or "\ufffd" in page or 'rel="next"' in page
            or f"<h1>{division}</h1>" not in page or f"<title>{division} | NTEC</title>" not in page):
        raise ValueError("Wrong or incomplete division page")
    lead = clean(page.split("</h1>", 1)[1].split("<table", 1)[0])
    elected = re.fullmatch(r"(.+?) elected(?: at count (\d+))?\.? Distribution of preferences", lead, re.I)
    if not elected:
        raise ValueError("Missing NTEC election result")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)".*?>', page)
    modified = datetime.fromisoformat(stamp)
    if not stamp.endswith("+09:30") or modified.date().isoformat() < "2024-08-24":
        raise ValueError("Unexpected NTEC modification date")
    enrolled, = re.findall(r"Enrolment:\s*([\d,]+) Primary count updated:", clean(page))
    headers, totals = table(page, "vote-type-total")
    if headers != ["Vote Type", "Primary", "Percentage"] or [r[0] for r in totals] != [
            "Formal", "Informal", "Total counted"]:
        raise ValueError("Unrecognised primary totals")
    formal, informal, counted = (number(r[1]) for r in totals)
    if not formal or formal + informal != counted or counted > number(enrolled):
        raise ValueError("Primary totals disagree")
    labels, candidates = table(page, "electorate-summary")
    if labels != ["Candidate", "Party", "Primary", "TCP", "%TCP"] or len(candidates) < 2:
        raise ValueError("Missing or changed electorate summary")
    names = [f"{name} ({party})" for name, party, *_ in candidates]
    if len(set(names)) != len(names) or any(not r[0] or not r[1] for r in candidates):
        raise ValueError("Missing or repeated candidate")
    winners = [name for name in names if name.casefold() == elected[1].casefold()]
    if len(winners) != 1:
        raise ValueError("Elected candidate not confirmed in table")
    columns, rows = table(page, "distribution-of-preferences")
    if (columns != ["Count", "Comments", *names, "Total", "Quota"]
            or len(rows) != 2 * (len(names) - 1)):
        raise ValueError("Incomplete preference rounds or candidate mismatch")
    if elected[2] and int(elected[2]) != len(rows) // 2:
        raise ValueError("Unexpected election count")
    primary = [number(r[2]) for r in candidates]
    counts = []
    previous = [0] * len(names)
    excluded = set()
    for i, (movement, progressive) in enumerate(zip(rows[::2], rows[1::2]), 1):
        if (movement[0] != str(i) or movement[-2:] != ["", ""] or progressive[:2] != ["", "Progressive"]
                or number(progressive[-2]) != formal or number(progressive[-1]) != formal // 2 + 1):
            raise ValueError("Unverified count sequence, total or quota")
        votes = [number(v) for v in progressive[2:-2]]
        if sum(votes) != formal:
            raise ValueError("Progressive votes do not match formal count")
        if i == 1:
            if movement[1].rstrip(".") != "First preferences" or votes != primary:
                raise ValueError("First preferences disagree with electorate summary")
            removed = None
        else:
            removed = movement[1].removesuffix(" excluded")
            if removed not in names or removed in excluded or removed == winners[0]:
                raise ValueError("Unexpected exclusion")
            excluded.add(removed)
        for name, old, value, change in zip(names, previous, votes, movement[2:-2], strict=True):
            expected = value - old
            if (change.startswith("-") != (expected < 0) or number(change.removeprefix("-")) != abs(expected)
                    or (expected < 0 and name != removed) or (name in excluded and value)):
                raise ValueError("Preference transfer mismatch")
        counts.append(dict(count=i, excluded=removed, votes=dict(zip(names, votes))))
        previous = votes
    quota = number(rows[-1][-1])
    if counts[-1]["votes"][winners[0]] < quota:
        raise ValueError("Elected candidate below quota")
    return dict(division=division, elected=winners[0], formal=formal, informal=informal,
                total_counted=counted, enrolled=number(enrolled), quota=quota, counts=counts), stamp


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("division", help=", ".join(DIVISIONS))
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        division = next((name for name in DIVISIONS if plain(name) == plain(args.division)), None)
        if division not in DIVISIONS:
            raise Invalid("Choose a 2024 division: " + ", ".join(DIVISIONS))
        # Two archive aliases returned 403. Use the results index links for these seats.
        if division in ("Daly", "Katherine"):
            url = ROOT.replace("past-elections/legislative-assembly", "current-elections")
        url += "/" + division.lower().replace(" ", "-")
        page = nzfetch.fetch_text(url, allowed_hosts={"ntec.nt.gov.au"}, timeout=22, max_bytes=500_000)
        result, stamp = parse(page, division)
        meta = provenance(url, OWNER, licence=TERMS, latest_data=stamp)
        meta.update(election_date="2024-08-24", total=1, paging_complete=True,
                    counts_read=len(result["counts"]), scope=SCOPE)
        return result_envelope([result], meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        row, = data["results"]
        meta = data["meta"]
        print(OWNER, meta["election_date"], row["division"], "elected", row["elected"])
        print(SCOPE)
        for key in ("enrolled", "total_counted", "formal", "informal", "quota"):
            print(key.replace("_", " "), row[key])
        for item in row["counts"]:
            print("Count", item["count"], "excluded " + item["excluded"] if item["excluded"] else "first preferences")
            print(" | ".join(f"{name} {votes}" for name, votes in item["votes"].items()))
        print(TERMS, meta["source_url"], "updated", meta["latest_data"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
