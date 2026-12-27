#!/usr/bin/env python3
"""Read one University of Auckland residence's weekly rates and library walk."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

PAGING = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))|[?&]page=""", re.I)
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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    body, media, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, expect_json=False)
    if final != url or media.partition(";")[0].strip().lower() != "text/html":
        raise ValueError("Unexpected redirect or content type")
    return body.decode("utf-8")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete, expired or changed 2027 accommodation tables.")


def clean(source):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", source)).split())


def title(page):
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page
            and not PAGING.search(page))
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    return clean(heading)


def table_rows(source, header, size):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", source, re.S)
    require(len(rows) == source.count("<tr") == size + 1)
    require([clean(v).lower() for v in re.findall(r"<th>(.*?)</th>", rows[0], re.S)] == header)
    for row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        valid = (len(cells) == row.count("<td") == row.count("</td>") == len(header)
                 and all(map(clean, cells)))
        yield cells, valid


def directory(page, skipped):
    require(title(page) == "Accommodation options comparison" and page.count("<table") == 2)
    require("18 years old as of the residential agreement start date" in page)
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    result = {}
    for number, (first, table) in enumerate(zip(["", "property"], tables, strict=True), 1):
        header = [first, "room type", "weekly rate (2027)", "walking distance to city campus library"]
        for index, (cells, valid) in enumerate(table_rows(table, header, 5), 1):
            name = clean(cells[0]) if cells else ""
            links = re.findall(r'href="([^"]+)"', cells[0]) if cells else []
            path = links[0] if len(links) == 1 else ""
            match = re.fullmatch(ROOT + r"(?:self-)?catered-accommodation/([a-z0-9-]+)\.html", path)
            if (not valid or not match or match[1] not in HALLS or plain(name) != plain(match[1])
                    or not re.fullmatch(r"\d+(?:[-–]\d+)? minutes", clean(cells[-1]))):
                skipped.append(f"Comparison table {number} row {index} ({name or 'unnamed'})")
                continue
            require(match[1] not in result)
            result[match[1]] = (name, f"https://{HOST}{path}", clean(cells[-1]))
    return result


def check_periods(terms, expected):
    require(len(terms) == expected)
    weeks = set()
    for term in terms:
        duration, = re.findall(r"(?<![\w.\-−])[1-9]\d* weeks\b", term, re.I)
        weeks.add(duration.lower())
    require(len(weeks) == expected)


def profile(page, slug):
    section, = re.findall(r'<h2 id="(?:Residence|Hall)-profile">[^<]+</h2>(.*?)(?=<h2)', page, re.S)
    table, tail = section.split("</table>")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    distance, agreement = ([clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
                           for row in rows[-2:])
    require(len(distance) == len(agreement) == 2 and "walk" in distance[1])
    require(distance[0] == "Distance to University General Library (Bldg 109)"
            and agreement[0].lower() == "residential agreement period")
    terms = [clean(li) for li in re.findall(r"<li\b[^>]*>(.*?)</li>", rows[-1], re.S)] or [agreement[1]]
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", tail, re.S) if clean(p)]
    expected = 3 if slug == "55-symonds" else max(1, HALLS[slug][1])
    expected_notes = 2 if slug == "55-symonds" else int(expected == 3 or slug == "waikohanga-house")
    require(" ".join(terms) == agreement[1])
    check_periods(terms, expected)
    require(" ".join(notes) == clean(tail) and len(notes) == expected_notes)
    fields = {}
    for row in rows[:-2]:
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) == 2 and cells[0] in ("Location", "Catering", "Student type") and cells[1]:
            key = cells[0].lower().replace(" ", "_")
            require(key not in fields)
            fields[key] = cells[1]
    return dict(agreement_periods=terms, agreement_notes=notes, profile_library_distance=distance[1], **fields)


def detail(page, slug, name, skipped):
    require(plain(title(page)) == plain(name) and nztime.now().year <= 2027)
    size, periods, prices, marker = HALLS[slug]
    part, = re.findall(r'<h2 id="Room-types?">Room types?</h2>(.*?)(?=<h2|<div class="imagegallery section">)', page, re.S)
    require(part.count("<table") == part.count("</table>") == 1)
    intro, table, tail = re.split(r"<table\b[^>]*>|</table>", part)
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", tail, re.S) if clean(p)]
    require(clean(tail) == " ".join(notes))
    notes.extend(clean(v) for v in re.findall(r"<p>(.*?)</p>", intro, re.S) if clean(v).startswith("*"))
    require(marker in " ".join(notes))
    header = ["room type", *(["residential period"] if periods else []), "2027 weekly rate", "features"]
    rooms = []
    for index, (cells, valid) in enumerate(table_rows(table, header, size), 1):
        room = clean(cells[0]) if cells else ""
        try:
            require(valid)
            amounts = clean(cells[-2]).split()
            require(len(amounts) == prices and all(re.fullmatch(r"\$[1-9]\d{0,4}\.\d{2}", v) for v in amounts))
            rates = [int(x[1:-3]) if x.endswith(".00") else float(x[1:]) for x in amounts]
            terms = []
            if periods:
                terms = [clean(v) for v in re.findall(r"<p\b[^>]*>(.*?)</p>", cells[1], re.S)]
                require(" ".join(terms) == clean(cells[1]))
            check_periods(terms, periods)
        except ValueError:
            skipped.append(f"Room row {index} ({room or 'unnamed'})")
            continue
        rooms.append(dict(room=room, residential_periods=terms, weekly_rates_nzd=rates, features=clean(cells[-1])))
    if not rooms:
        raise ValueError("No verifiable room rates. Skipped " + ", ".join(skipped))
    require(len({plain(r["room"]) for r in rooms}) == len(rooms))
    return rooms, notes


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("residence", nargs="+", help="Residence name or slug: " + ", ".join(HALLS))
        parser.add_argument("--json", action="store_true")
        slug = plain(" ".join(parser.parse_args(argv).residence)).replace(" ", "-")
        if slug not in HALLS:
            raise Invalid("Use the full residence name or one of: " + ", ".join(HALLS))
        skipped = []
        halls = directory(fetch(BASE), skipped)
        if slug not in halls:
            raise ValueError(f"Cannot verify {slug} in comparison. Skipped " + ", ".join(skipped))
        name, url, walk = halls[slug]
        meta = provenance(url, OWNER, licence=LICENCE)
        page = fetch(url)
        rooms, notes = detail(page, slug, name, skipped)
        agreement = profile(page, slug)
        note = NOTE
        if slug == "55-symonds":
            note += " The comparison ranges have conflicted with this room breakdown. Verify directly."
        if slug == "university-hall-apartments":
            note += " School leavers must be 18 at agreement start. One rate shown for two periods, allocation unknown."
        meta = provenance(url, OWNER, licence=LICENCE, latest_data="2027")
        meta.update(residence=name, comparison_url=BASE, library_walk=walk, note=note, room_notes=notes,
                    total=HALLS[slug][0], returned=len(rooms), paging_complete=True, complete=not skipped,
                    skipped_count=len(skipped), skipped=skipped, **agreement)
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
        for key in ("location", "student_type", "catering"):
            if key in m:
                print(key.replace("_", " ").capitalize(), m[key])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        print(m["returned"], "of", m["total"], "room types")
        for r in out["results"]:
            print(r["room"], r["residential_periods"] or "no room-specific period", r["weekly_rates_nzd"], r["features"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
