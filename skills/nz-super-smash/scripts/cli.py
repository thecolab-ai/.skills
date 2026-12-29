#!/usr/bin/env python3
"""Look up New Zealand Cricket’s 2026–27 Super Smash schedule."""
import argparse
import html
import json
import re
import sys
import unicodedata
import zlib
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Cricket"
ARTICLE = "https://www.nzc.nz/super-smash-back-to-where-it-began/"
HOST = "www.nzc.nz"
HEADERS = ["ROUND", "TEAM 1", "TEAM 2", "VENUE", "NZT + VIEW"]
DAY = re.compile(r"[A-Z][a-z]{2} \d{1,2} (?:Dec|Jan)")
NOTE = ("NZC announcement schedule only. Times may have changed. No live confirmation. "
        "Finals teams are placeholders. The announcement describes ten match days, "
        "but the schedule splits round 10. The article names 21 January for the "
        "Kings–Brave rematch, the PDF lists 24 January. Use the PDF as printed and flag the conflict.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source(page):
    # The news release includes an empty anchor immediately before the visible one.
    links = re.findall(r'<a href="(/media/[a-z0-9-]+/[a-z0-9-]+\.pdf)"[^>]*>Full Super Smash Schedule(?:&nbsp;|\s)*</a>', page)
    require("</html>" in page and len(links) == 1 and "2026-27" in page and "64-match competition" in page
            and "Canterbury Kings meeting the Northern Brave on January 21" in page
            and "10 match days" in page, "NZC schedule announcement changed")
    return "https://www.nzc.nz" + links[0]


def cells(block):
    """Read the schedule's simple ASCII text operators, one cell per positioning command."""
    values = []
    moved = False
    for line in block.decode("ascii").strip().splitlines():
        if line.endswith((" Tm", " Td")):
            require(not moved, "Missing PDF cell")
            moved = True
        elif line.endswith(("Tj", "TJ")):
            require(moved, "Unexpected PDF cell")
            raw = line[:-2]
            token = r"\(((?:[^()\\]|\\[()])*)\)"
            require(re.fullmatch(r"[\d.\[\] -]*", re.sub(token, "", raw)), "Unsupported text operator")
            value = "".join(re.findall(token, raw)).replace(r"\(", "(").replace(r"\)", ")").strip()
            require(value and value.isprintable(), "Invalid PDF text")
            values.append(value)
            moved = False
        else:
            require(line.endswith((" scn", " Tf")), "Changed PDF operator")
    require(not moved and values[:5] == HEADERS, "Changed schedule columns")
    return values[5:]


def pdf_tables(pdf):
    require(pdf.startswith(b"%PDF-1.5") and pdf.rstrip().endswith(b"%%EOF")
            and len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1, "Expected one complete schedule page")
    stamp, = re.findall(rb"/ModDate\(D:(\d{14})([+-]\d\d)'(\d\d)'\)", pdf)
    modified = datetime.strptime(b"".join(stamp).decode(), "%Y%m%d%H%M%S%z")
    blocks = []
    maps = 0
    for match in re.finditer(rb"(?<!end)stream\r?\n", pdf):
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(pdf[match.end():], 200000)
        except zlib.error:
            continue
        require(decoder.eof, "Incomplete or oversized PDF stream")
        if b"begincmap" in raw:
            codes = re.findall(rb"<([A-F0-9]{2})> <([A-F0-9]{4})>", raw)
            require(codes and all(int(a, 16) == int(b, 16) or (a, b) == (b"1F", b"2013")
                                  for a, b in codes), "Changed PDF font encoding")
            maps += 1
        if b" Tm" in raw:
            blocks.extend(re.findall(rb"BT\n(.*?)\nET\n", raw, re.S))
    require(maps == 2 and len(blocks) == 5 and b"(SCHEDULE)Tj" in blocks[-1]
            and b"(26\\037)" in blocks[-1], "Unrecognised season or PDF structure")
    return [cells(blocks[2]), cells(blocks[3])], modified


def match_day(label):
    require(DAY.fullmatch(label), "Missing round date")
    day = datetime.strptime(label + (" 2026" if label.endswith("Dec") else " 2027"), "%a %d %b %Y").date()
    require(day.strftime("%a") == label[:3], "Weekday disagrees with NZ date")
    return day


def group(values, name, size):
    """The first match carries the round, the second the shared date. Later dates override it."""
    require(values.pop(0) == name, f"Missing {name}")
    if name == "GRAND":
        require(values.pop(0) == "FINALS", "Missing grand finals")
        name += " FINALS"
    day = match_day(values[6])
    rows = []
    for i in range(size):
        if i == 1 or (i > 1 and DAY.fullmatch(values[0])):
            day = match_day(values.pop(0))
        left, versus, right, venue, clock, symbol = values[:6]
        del values[:6]
        require(versus == "v" and left != right and ", " in venue and symbol in ("*", "TV"),
                "Changed fixture row")
        start = datetime.strptime(clock, "%I.%M%p").time()
        rows.append(dict(round=name, team_1=left, team_2=right, venue=venue,
                         start_nz=datetime.combine(day, start, tzinfo=NZ).isoformat()))
    for first, second in zip(rows[::2], rows[1::2]):
        require(first["venue"] == second["venue"] and first["start_nz"][:10] == second["start_nz"][:10]
                and first["start_nz"] < second["start_nz"], "Inconsistent doubleheader")
    return rows


def schedule(tables):
    rows = []
    previous = ""
    teams = None
    for n in range(1, 11):
        matches = group(tables[0 if n <= 6 else 1], f"ROUND {n}", 6)
        names = {r[k] for r in matches for k in ("team_1", "team_2")}
        require(len(names) == 12 and (not teams or names == teams), "Incomplete or inconsistent round")
        teams = names
        require(min(r["start_nz"] for r in matches) > previous, "Rounds out of order")
        previous = max(r["start_nz"] for r in matches)
        rows.extend(matches)
    for name in ("ELIM FINALS", "GRAND"):
        matches = group(tables[1], name, 2)
        require(matches[0]["start_nz"] > previous, "Finals out of order")
        previous = matches[1]["start_nz"]
        rows.extend(matches)
    require(not any(tables) and len(rows) == 64, "Schedule differs from announced format")
    require({r["start_nz"][:10] for r in rows if r["round"] == "ROUND 10"} == {"2027-01-24", "2027-01-25"}
            and any(r["start_nz"].startswith("2027-01-24") and {r["team_1"], r["team_2"]} ==
                    {"Canterbury Kings", "Northern Brave (M)"} for r in rows), "Recheck NZC date discrepancy")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", help="NZ date YYYY-MM-DD")
    parser.add_argument("--round", choices=[str(i) for i in range(1, 11)] + ["elim", "grand"])
    parser.add_argument("--team", help="Part of either printed team name")
    parser.add_argument("--venue", help="Part of a ground or city name")
    parser.add_argument("--json", action="store_true")
    url = ARTICLE
    try:
        args = parser.parse_args(argv)
        if args.on is not None:
            try:
                if datetime.strptime(args.on, "%Y-%m-%d").date().isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD for the listed NZ date")
        if any(s is not None and not plain(s) for s in (args.team, args.venue)):
            raise Invalid("Supply nonblank filters")
        label = {"elim": "ELIM FINALS", "grand": "GRAND FINALS"}.get(args.round, f"ROUND {args.round}")
        url = source(nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=18, max_bytes=450000, same_page=True))
        pdf, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=18, max_bytes=1800000, same_page=True)
        require(final == url, "Schedule redirected")
        tables, modified = pdf_tables(pdf)
        listed = schedule(tables)
        now = datetime.now(NZ)
        require(modified <= now, "Future PDF timestamp")
        rows = [r for r in listed if (not args.on or r["start_nz"][:10] == args.on)
                and (not args.round or r["round"] == label)
                and plain(args.venue or "") in plain(r["venue"])
                and any(plain(args.team or "") in plain(r[k]) for k in ("team_1", "team_2"))]
        if not rows:
            raise Invalid("No matching printed fixture. Check NZ date, team label, venue and round.")
        warning = NOTE
        if now.date().isoformat() > listed[-1]["start_nz"][:10]:
            warning = "Historical season. " + warning
        meta = provenance(url, OWNER, latest_data=modified.isoformat())
        meta.update(announcement=ARTICLE, listed=len(listed), returned=len(rows), paging_complete=True,
                    latest_data_basis="PDF modification time", partial=True, warning=warning, time_zone="Pacific/Auckland")
        result = result_envelope(rows, meta)
    except (ValueError, IndexError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify NZC schedule: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | Pacific/Auckland")
        print("PDF modified", meta["latest_data"], "|", ARTICLE)
        print(warning)
        for r in rows:
            print(r["round"], r["start_nz"], r["team_1"] + " v " + r["team_2"], r["venue"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
