#!/usr/bin/env python3
"""Read the current Queensland Long Paddock shire listing."""
import argparse
import json
import re
import sys
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://www.longpaddock.qld.gov.au"
INDEX = SITE + "/data/drought-latest.json"
DATA = "https://data.longpaddock.qld.gov.au"
HOSTS = {"www.longpaddock.qld.gov.au", "data.longpaddock.qld.gov.au"}
OWNER = "State of Queensland"
LICENCE = "© State of Queensland. CC BY 4.0 unless otherwise noted."
AEST = timezone(timedelta(hours=10))


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def today():
    return datetime.now(AEST).date()


def release(index):
    if not isinstance(index, dict) or not isinstance(index.get("pdf"), dict):
        raise ValueError("Missing latest shire listing")
    size = index["pdf"].get("size")
    if type(size) is not int or not 0 < size <= 3_000_000:
        raise ValueError("Unexpected report size")
    stamp = "".join(str(index.get(k, "")) for k in ("year", "month", "day"))
    if not re.fullmatch("[0-9]{8}", stamp):
        raise ValueError("Invalid map date")
    day = datetime.strptime(stamp, "%Y%m%d").date()
    if not timedelta() <= today() - day <= timedelta(days=35):
        raise ValueError(f"Stale or future drought listing ({day})")
    return day, size


def counts(document, day):
    text = document.get("html") if isinstance(document, dict) else None
    if not isinstance(text, str):
        raise ValueError("Missing monthly declaration text")
    summary = re.search(
        r"<p>As reviewed (\d{1,2} [A-Za-z]+ \d{4}), there (?:are|is) (\d+) full declared "
        r"Local Government Areas? \(LGAs?\) and (\d+) part declared LGAs?\.", text)
    if not summary or datetime.strptime(summary[1], "%d %B %Y").date() != day:
        raise ValueError("Monthly summary format or review date disagrees with map")
    return {"Full": int(summary[2]), "Part": int(summary[3])}


def listing_stream(pdf):
    """Only accept the two-page report with one Flate stream for page two."""
    pages = re.search(rb"/Type/Pages/Count 2/Kids\[ \d+ 0 R (\d+) 0 R\]", pdf)
    if not pages or not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError("Incomplete or unexpected drought PDF")
    page = re.search(rb"\n" + pages[1] + rb" 0 obj\s*<</Type/Page/[^\r\n]*?/Contents (\d+) 0 R", pdf)
    if not page:
        raise ValueError("Shire listing page missing")
    stream = re.search(rb"\n" + page[1] + rb" 0 obj\s*<</Filter/FlateDecode/Length (\d+)>>\s*stream\r?\n", pdf)
    if not stream:
        raise ValueError("Shire listing encoding changed")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(pdf[stream.end():stream.end() + int(stream[1])], 1_000_000)
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Truncated or oversized shire listing")
    return raw.decode("cp1252")


def lines(stream):
    """Group positioned WinAnsi text runs by column and baseline."""
    groups = {}
    blocks = re.findall(r"\bBT\s+(.*?)\s+ET\b", stream, re.S)
    if not blocks or len(blocks) != stream.count(" TJ") or " Tj" in stream:
        raise ValueError("Unexpected listing text format")
    for block in blocks:
        pos = re.search(r"1 0 0 1 ([\d.]+) ([\d.]+) Tm", block)
        array = re.search(r"\[(.*?)\] TJ", block, re.S)
        if not pos or not array or not re.fullmatch(r"(?:\([^()\\]*\)|[-.0-9 ])+", array[1]):
            raise ValueError("Unexpected listing text run")
        value = "".join(re.findall(r"\(([^()]*)\)", array[1]))
        x, y = float(pos[1]), float(pos[2])
        if y < 50 or not value.strip():  # page footer and blank cells
            continue
        column = int(420 < y < 740 and x >= 300)
        if 420 < y < 730 and x - column * 279 >= 210:
            raise ValueError("Revocation or changed date column in current listing")
        groups.setdefault((column, y), []).append((x, value.strip()))
    return {key: [v for _, v in sorted(parts)] for key, parts in groups.items()}


def parse(pdf, day, expected):
    rows, notes, headings = [], [], set()
    for (column, y), parts in lines(listing_stream(pdf)).items():
        text = "".join(parts)
        if y >= 740:
            headings.add(text)
        elif y <= 420:
            if text == "Key to partially declared areas:":
                continue
            if len(parts) < 2 or not parts[0].isdigit() or not text.endswith("."):
                raise ValueError("Unexpected partial-area key")
            notes.append("".join(parts[1:]))
        elif parts == ["Council", "Declared", "Revoked"]:
            headings.add(column)
        else:
            if len(parts) < 4 or not parts[0].isdigit() or parts[2] not in ("Full", "Part"):
                raise ValueError("Unexpected shire listing columns")
            declared = datetime.strptime("".join(parts[3:]), "%d-%m-%Y").date()
            if declared > day:
                raise ValueError("Declaration starts after report date")
            rows.append({"council": parts[1], "extent": parts[2], "declared": declared.isoformat()})
    required = {0, 1, "QUEENSLAND DROUGHT SITUATION", day.strftime("%d%B%Y")}
    if not required <= headings:
        raise ValueError("Report date or column headings changed")
    if not rows or len({r["council"] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate shire list")
    if any(sum(r["extent"] == k for r in rows) != n for k, n in expected.items()):
        raise ValueError("Shire totals disagree with the monthly summary")
    for row in rows:
        if row["extent"] == "Part":
            matches = [note for note in notes if row["council"] in note]
            if len(matches) != 1:
                raise ValueError("Cannot identify partially declared area")
            row["area_description"] = matches[0]
    if len(notes) != expected["Part"]:
        raise ValueError("Partial declaration key changed")
    return rows


def lookup(council):
    if council is not None and not council.strip():
        raise InvalidInput("Enter a council name")
    options = dict(allowed_hosts=HOSTS, timeout=10)
    day, size = release(nzfetch.fetch_json(INDEX, max_bytes=10000, **options))
    summary_url = SITE + day.strftime("/drought/declaration/%Y/%m/01.json")
    expected = counts(nzfetch.fetch_json(summary_url, max_bytes=100000, **options), day)
    url = DATA + day.strftime("/Drought/%Y/%Y%m%d.pdf")
    pdf, _, _ = nzfetch.fetch_bytes(url, max_bytes=3_000_000, **options)
    if len(pdf) != size:
        raise ValueError("Report size disagrees with index")
    rows = parse(pdf, day, expected)
    selected = [r for r in rows if council is None or r["council"].casefold() == council.strip().casefold()]
    if not selected:
        raise InvalidInput("No matching council in the declaration list. Property status is unknown.")
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
    meta.update(summary_url=summary_url, full=expected["Full"], part=expected["Part"],
                total=len(rows), returned=len(selected), paging_complete=True,
                note="Council declarations only. Individually droughted properties are not listed.")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    parser.add_argument("--council", help="exact council name as listed")
    parser.add_argument("--json", action="store_true")
    try:
        result = lookup(parser.parse_args(argv).council)
    except (ValueError, zlib.error, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 2 if isinstance(exc, InvalidInput) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(INDEX, OWNER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        m = result["meta"]
        print(f"Queensland drought declarations at {m['latest_data']} | {m['returned']}/{m['total']} councils")
        print(f"Complete list totals: {m['full']} full, {m['part']} partial. {m['note']}")
        for row in result["results"]:
            print(f"{row['council']} | {row['extent']} | declared {row['declared']}")
            if "area_description" in row:
                print(row["area_description"])
        print(f"{m['source_url']} | retrieved {m['retrieved_at']} | {LICENCE}")
        print(m["summary_url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
