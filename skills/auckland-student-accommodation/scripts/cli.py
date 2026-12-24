#!/usr/bin/env python3
"""Read one University of Auckland residence's weekly rates and library walk."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "University of Auckland"
HOST = "www.auckland.ac.nz"
ROOT = "/en/on-campus/accommodation/accommodation-options/"
BASE = f"https://{HOST}{ROOT}accommodation-options-comparison.html"
LICENCE = "© University of Auckland. Private study and research only."
NOTE = ("2027 NZD per week. Profile periods are separate from room rates. Vacancies, extra costs and any "
        "unlisted contract periods unknown. Walk to City Campus library from comparison page.")
# Number of rooms listed, periods and prices per row, required note fragment.
HALLS = {
    "grafton-hall": (1, 0, 1, ""),
    "ororke-hall": (2, 0, 1, ""),
    "university-hall-towers": (1, 0, 1, ""),
    "waiparuru-hall": (2, 0, 1, "priority"),
    "university-hall-apartments": (1, 2, 1, ""),
    "55-symonds": (2, 2, 2, "couples only"),
    "carlaw-park-student-village": (1, 3, 3, "no longer offering"),
    "stuart-mccutcheon-house": (2, 3, 3, "medical needs"),
    "te-tirohanga-o-te-toangaroa": (1, 3, 3, ""),
    "waikohanga-house": (3, 0, 1, ""),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete, expired or changed 2027 accommodation tables.")


def plain(source):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", source)).split())


def title(page):
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page
            and not re.search(r'rel=["\x27]next|[?&]page=', page, re.I))
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    return plain(heading)


def table_rows(source, header, size):
    rows = re.findall(r"<tr>(.*?)</tr>", source, re.S)
    require(len(rows) == source.count("<tr") == size + 1)
    require([plain(v).lower() for v in re.findall(r"<th>(.*?)</th>", rows[0], re.S)] == header)
    for row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        require(len(cells) == row.count("<td") == row.count("</td>") == len(header) and all(map(plain, cells)))
        yield cells


def directory(page):
    require(title(page) == "Accommodation options comparison" and page.count("<table") == 2)
    require("18 years old as of the residential agreement start date" in page)
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    result = {}
    for first, table in zip(["", "property"], tables, strict=True):
        header = [first, "room type", "weekly rate (2027)", "walking distance to city campus library"]
        for cell, _, _, walk in table_rows(table, header, 5):
            path, = re.findall(r'href="([^"]+)"', cell)
            match = re.fullmatch(ROOT + r"(?:self-)?catered-accommodation/([a-z0-9-]+)\.html", path)
            require(match and match[1] not in result and re.fullmatch(r"\d+(?:-\d+)? minutes", plain(walk)))
            result[match[1]] = (plain(cell), f"https://{HOST}{path}", plain(walk))
    require(result.keys() == HALLS.keys())
    return result


def profile(page, slug):
    section, = re.findall(r'<h2 id="(?:Residence|Hall)-profile">[^<]+</h2>(.*?)(?=<h2)', page, re.S)
    table, tail = section.split("</table>")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    distance, agreement = ([plain(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
                           for row in rows[-2:])
    require(len(distance) == len(agreement) == 2 and "walk" in distance[1])
    require(distance[0] == "Distance to University General Library (Bldg 109)"
            and agreement[0].lower() == "residential agreement period")
    terms = [plain(li) for li in re.findall(r"<li\b[^>]*>(.*?)</li>", rows[-1], re.S)] or [agreement[1]]
    notes = [plain(p) for p in re.findall(r"<p>(.*?)</p>", tail, re.S) if plain(p)]
    expected = 3 if slug == "55-symonds" else max(1, HALLS[slug][1])
    expected_notes = 2 if slug == "55-symonds" else int(expected == 3 or slug == "waikohanga-house")
    require(" ".join(terms) == agreement[1] and len(set(terms)) == len(terms) == expected
            and all(re.search(r"\d+ weeks", t, re.I) for t in terms))
    require(len(set(re.findall(r"(\d+) weeks", agreement[1], re.I))) == expected)
    require(" ".join(notes) == plain(tail) and len(notes) == expected_notes)
    return dict(agreement_periods=terms, agreement_notes=notes, profile_library_distance=distance[1])


def detail(page, slug, name):
    require(title(page) == name and nztime.now().year <= 2027)
    size, periods, prices, marker = HALLS[slug]
    part, = re.findall(r'<h2 id="Room-types?">Room types?</h2>(.*?)(?=<h2|<div class="imagegallery section">)', page, re.S)
    require(part.count("<table") == part.count("</table>") == 1)
    intro, table, tail = re.split(r"<table\b[^>]*>|</table>", part)
    notes = [plain(p) for p in re.findall(r"<p>(.*?)</p>", tail, re.S) if plain(p)]
    require(plain(tail) == " ".join(notes))
    notes.extend(plain(v) for v in re.findall(r"<p>(.*?)</p>", intro, re.S) if plain(v).startswith("*"))
    require(marker in " ".join(notes))
    header = ["room type", *(["residential period"] if periods else []), "2027 weekly rate", "features"]
    rooms = []
    for cells in table_rows(table, header, size):
        room = plain(cells[0])
        amounts = plain(cells[-2])
        require(re.fullmatch(r"\$[1-9]\d*\.00(?: \$[1-9]\d*\.00)*", amounts))
        rates = [int(x[1:-3]) for x in amounts.split()]
        terms = []
        if periods:
            terms = [plain(v) for v in re.findall(r"<p\b[^>]*>(.*?)</p>", cells[1], re.S)]
            require(" ".join(terms) == plain(cells[1]) and all("weeks" in v.lower() for v in terms))
        require(len(set(terms)) == len(terms) == periods and len(rates) == prices)
        rooms.append(dict(room=room, residential_periods=terms, weekly_rates_nzd=rates))
    require(len({r["room"] for r in rooms}) == size)
    return rooms, notes


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("residence", choices=HALLS)
        parser.add_argument("--json", action="store_true")
        slug = parser.parse_args(argv).residence
        name, url, walk = directory(fetch(BASE))[slug]
        meta = provenance(url, OWNER, licence=LICENCE)
        page = fetch(url)
        rooms, notes = detail(page, slug, name)
        agreement = profile(page, slug)
        note = NOTE
        if slug == "55-symonds":
            note += " The comparison ranges have conflicted with this room breakdown. Verify directly."
        if slug == "university-hall-apartments":
            note += " School leavers must be 18 at agreement start. One rate shown for two periods, allocation unknown."
        meta = provenance(url, OWNER, licence=LICENCE, latest_data="2027")
        meta.update(residence=name, comparison_url=BASE, library_walk=walk, note=note, room_notes=notes,
                    total=len(rooms), returned=len(rooms), paging_complete=True, **agreement)
        return result_envelope(rooms, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify accommodation: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(LICENCE, m["source_url"], m["comparison_url"], m["retrieved_at"], sep="\n")
        print(m["residence"], m["note"])
        print("Comparison walk", m["library_walk"], "| Profile", m["profile_library_distance"])
        print("Agreement periods for residence", *m["agreement_periods"], *m["agreement_notes"], sep="\n")
        print(*m["room_notes"], sep="\n")
        print(m["total"], "room types, complete table")
        for r in out["results"]:
            print(r["room"], r["residential_periods"] or "no room-specific period", r["weekly_rates_nzd"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
