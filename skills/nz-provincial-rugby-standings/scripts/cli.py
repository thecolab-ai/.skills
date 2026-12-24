#!/usr/bin/env python3
"""Read the displayed NPC table independently of the fixture list."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.rugbyfixturestoday.com"
URL = "https://" + HOST + "/competitions/bunnings-npc"
OWNER = "Rugby Fixtures Today"
HEADERS = ["Pos", "Team", "P", "W", "D", "L", "PF", "PA", "+/−", "Pts"]
FIELDS = ("position", "team", "played", "wins", "draws", "losses",
          "points_for", "points_against", "difference", "table_points")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def normal(name):
    return "".join(c for c in unicodedata.normalize("NFD", name.casefold())
                   if not unicodedata.combining(c) and c not in "'’").strip()


def parse(page, url):
    sections = re.findall(r'<section class="competition-table\s*">(.*?)</section>', page, re.S)
    if len(sections) != 1 or "</html>" not in page:
        raise ValueError("NPC standings missing, repeated or truncated")
    section = sections[0]
    if section.count("<table") != 1 or re.search(r'rel="next"|pagination|load-more', section):
        raise ValueError("Expected one unpaged standings table")
    title = re.search(r"<h3>National Provincial Championship (\d{4})</h3>", section)
    stamp = re.search(r"Updated\s*(\d{1,2} [A-Za-z]+ \d{4})", clean(section))
    if not title or not stamp:
        raise ValueError("Missing NPC season or standings update date")
    season = title[1]
    updated = datetime.strptime(stamp[1], "%d %b %Y").date()
    if (str(updated.year) != season or updated > datetime.now(NZ).date()
            or url.rstrip("/") not in (URL, URL + "/" + season)):
        raise ValueError("Inconsistent NPC season, URL or update date")
    headers = re.findall(r"<th\b[^>]*>(.*?)</th>", section.partition("</thead>")[0], re.S)
    body = re.search(r"<tbody>(.*?)</tbody>\s*</table>", section, re.S)
    if list(map(clean, headers)) != HEADERS or not body:
        raise ValueError("NPC table columns changed or incomplete")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body[1], re.S)
    if len(rows) != body[1].count("<tr"):
        raise ValueError("Truncated standings row")
    teams, skipped, warnings = [], [], []
    seen = set()
    for i, row in enumerate(rows, 1):
        # Drop the mobile initials, keeping the visible full team name.
        row = re.sub(r'<span [^>]*aria-hidden="true"[^>]*>.*?</span>', "", row, flags=re.S)
        cells = [clean(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        name = cells[1] if len(cells) > 1 else ""
        try:
            if len(cells) != len(FIELDS) or not normal(name) or normal(name) in seen:
                raise ValueError
            pos, p, w, d, loss, pf, pa, diff, pts = [
                int(x.replace("−", "-")) for x in cells[:1] + cells[2:]]
            if min(p, w, d, loss, pf, pa) < 0 or pos < 1 or p != w+d+loss or pf-pa != diff:
                raise ValueError
        except ValueError:
            skipped.append(f"row {i} ({name or 'unknown team'})")
            continue
        seen.add(normal(name))
        teams.append(dict(zip(FIELDS, (pos, name, p, w, d, loss, pf, pa, diff, pts))))
    if not teams:
        raise ValueError("No readable NPC standings")
    if not skipped and ([t["position"] for t in teams] != list(range(1, len(rows)+1))
                        or sum(t["difference"] for t in teams)
                        or sum(t["wins"] - t["losses"] for t in teams)):
        warnings.append("Positions or competition totals do not reconcile")
    meta = provenance(url, OWNER, latest_data=updated.isoformat())
    meta.update(season=season, freshness="unknown since update", total_rows=len(rows),
                partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped),
                warnings=warnings, paging_complete=True)
    return result_envelope(teams, meta)


def run(argv):
    meta = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["standings"])
    parser.add_argument("--team", help="Full team name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.team is not None and not plain(args.team):
            raise InputError("Supply a team name")
        data, _, url = nzfetch.fetch_bytes(URL, timeout=10, allowed_hosts=[HOST],
                                           max_bytes=3000000, expect_json=False)
        answer = parse(data.decode("utf-8"), url)
        meta = answer["meta"]
        if args.team:
            matches = [t for t in answer["results"] if plain(t["team"]) == plain(args.team)]
            if not matches:
                if meta["partial"]:
                    raise ValueError("Team not found in partial standings")
                raise InputError("Unknown team. Omit --team to list teams.")
            answer["results"] = matches
        meta["returned"] = len(answer["results"])
        return answer
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main():
    answer = run(sys.argv[1:])
    meta = answer["meta"]
    if "--json" in sys.argv:
        print(json.dumps(answer, ensure_ascii=False))
    elif "error" in answer:
        print(answer["error"]["message"], file=sys.stderr)
    else:
        print(f"NPC {meta['season']} updated {meta['latest_data']} · freshness unknown since update")
        print(f"{meta['returned']} of {meta['total_rows']} rows · single table")
        if meta["partial"]:
            print("Partial:", *meta["warnings"], *meta["skipped"])
        print(*HEADERS, sep="\t")
        for team in answer["results"]:
            print(*team.values(), sep="\t")
        print(meta["publisher"], meta["source_url"], meta["retrieved_at"])
    return answer.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
