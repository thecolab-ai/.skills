#!/usr/bin/env python3
"""Find rows in the LINZ survey and title fees schedule."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Toitū Te Whenua Land Information New Zealand"
URL = "https://www.linz.govt.nz/products-services/landonline/landonline-fees-and-charges/survey-and-title-fees"
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise specified"
NOTE = ("NZD including GST. Page updated date only. Blank means unknown. Keep n/a distinct "
        "from No fee. These are individual fee lines, not a transaction total.")
MANUAL = "Manual fees (GST incl)"
ONLINE = "Landonline fees (GST incl)"
AUTO = "Auto-registration / Landonline fees (GST incl)"
ELECTRONIC = "Electronic fees (GST incl)"
SCHEMA = {
    "search": ("Landonline search products fees", 7, [MANUAL, ONLINE]),
    "titles": ("Land titles lodgement fees", 2, [MANUAL, AUTO]),
    "new": ("New title fees", 1, [MANUAL, AUTO]),
    "other-title": ("Other title fees", 7, [MANUAL, ELECTRONIC]),
    "survey": ("Cadastral Survey Dataset (CSD) lodgement fees", 14, [ELECTRONIC]),
    "other-survey": ("Other cadastral survey fees", 5, [MANUAL, ONLINE]),
}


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


def clean(cell):
    return " ".join(html.unescape(re.sub(r"</?span>", "", cell)).split())


def decode_table(key, title, table):
    name, count, channels = SCHEMA[key]
    labels = ["Product", "Description"] if key == "search" else ["Fee for..."]
    if title != name or re.findall("<th>(.*?)</th>", table) != labels + channels:
        raise ValueError(f"{key} heading or fee columns changed.")
    lines = re.findall("<tr>(.*?)</tr>", table, re.S)
    if len(lines) != count + 1 or table.count("<tr") != len(lines) or table.count("</tr>") != len(lines):
        raise ValueError(f"{key} row count changed.")
    seen = set()
    for line in lines[1:]:
        cells = [clean(cell) for cell in re.findall("<td>(.*?)</td>", line, re.S)]
        if (len(cells) != len(labels + channels) or re.sub("<td>.*?</td>", "", line, flags=re.S).strip()
                or not all(cells[:len(labels)]) or any("<" in cell or ">" in cell for cell in cells)
                or cells[0] in seen):
            raise ValueError("Missing or repeated product, or unexpected cells.")
        seen.add(cells[0])
        fees = {}
        for label, amount in zip(channels, cells[len(labels):]):
            if not amount and key == "titles" and label == AUTO and cells[0].startswith("Titles resubmission fee"):
                fees[label] = None
            elif re.fullmatch(r"n/a|No fee|\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?(?: per hour \+ expenses)?", amount):
                fees[label] = amount
            else:
                raise ValueError("Missing fee or unfamiliar units.")
        yield dict(section=title, product=cells[0], description=cells[1] if key == "search" else None,
                   fees=fees, url=URL + "#" + key)


def parse(page):
    if ("</html>" not in page or "\ufffd" in page or ">Survey and title fees</h1>" not in page
            or "<p>All fees are GST inclusive.</p>" not in page or page.count("<table") != len(SCHEMA)
            or re.search(r'[?&]page=', page, re.I)):
        raise ValueError("Incomplete, paged or changed fee schedule.")
    empty_page.no_next_page(page)
    (iso, date), = re.findall(r'<time datetime="([^"]+)">([^<]+)</time>', page)
    stamp = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").date()
    if (datetime.strptime(date, "%a %d %b %Y").date() != stamp or date[:3] != stamp.strftime("%a")
            or not "2026-07-02" <= stamp.isoformat() <= nztime.now().date().isoformat()):
        raise ValueError("Inconsistent, stale or future update.")
    rows = []
    for key in SCHEMA:
        (title, block), = re.findall(r'<a id="' + key + r'"></a>([^<]+)</h2>(.*?)(?:<h2|<h3)', page, re.S)
        table, = re.findall(r"<table [^>]+>(.*?)</table>", block, re.S)
        rows.extend(decode_table(key, title, table))
    footnote, = re.findall(r"<p>(\* 'survey information' means [^<]+)</p>", page)
    other, = re.findall(r"<h3>Base fee</h3>(.*?)<h3>Waiving and refunding</h3>", page, re.S)
    parts = re.findall(r"<(p|h3)>([^<]+)</\1>", other)
    if [tag for tag, _ in parts] != ["p", "h3", "p", "p", "h3", "p"]:
        raise ValueError("Survey notes changed.")
    return stamp.isoformat(), rows, [clean(footnote), "Base fee", *[clean(v) for _, v in parts]]


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("query", nargs="?", help="phrase in a product or description")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = plain((args.query or ""))
        if args.query is not None and not term:
            raise Invalid("Enter a non-empty phrase.")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.linz.govt.nz"}, timeout=15, max_bytes=500_000, same_page=True)
        if not page:
            raise nzfetch.FetchError("LINZ survey and title fees are unavailable. The server returned no response body.")
        date, rows, notes = parse(page)
        selected = [r for r in rows if term in plain(r["product"]) or term in plain((r["description"] or ""))]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
        meta.update(currency="NZD", gst_inclusive=True, note=NOTE, survey_notes=notes,
                    listed=len(rows), total=len(selected), paging_complete=True)
        if not selected:
            raise Invalid("No matching fee line. Fee unknown.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify LINZ fee tables: {exc}", meta)


def main(argv):
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE)
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**meta))
        print("{total} matches of {listed} lines".format(**meta), NOTE)
        for row in data["results"]:
            print(row["section"], row["product"], row["description"] or "", sep=" | ")
            for label, amount in row["fees"].items():
                print(" ", label, amount or "blank (unknown)")
        print("Survey notes", *meta["survey_notes"], sep="\n")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
