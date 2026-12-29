#!/usr/bin/env python3
"""Read the DPIRD NSW schedule of spearfishing closures."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.dpird.nsw.gov.au"
ROOT = "https://www.dpird.nsw.gov.au/fishing/"
URL = ROOT + "closures/spearfishing-closures"
OWNER = "NSW Department of Primary Industries and Regional Development"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0 unless excluded."
NOTE = ("Page metadata year only. Revision and legal effective dates unknown. Other closures may apply. "
        "No match does not establish permission. Linked documents have not been checked.")
RELATED = [ROOT + "closures/location-closures", ROOT + "closures/general-closures", ROOT + "marine-protected-areas"]
UNAVAILABLE = re.compile(
    r"""<(?:strike|s|del)\b|<[^>]*\s(?:hidden\b|aria-hidden\s*=\s*['"]?true\b)"""
    r"""|line-through|display\s*:\s*none|visibility\s*:\s*hidden|\ufffd""", re.I)
# The rel attribute can contain a space-separated list of link types.
NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next\b)""", re.I)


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def entry(position, heading, body):
    name = clean(heading)
    if not name or UNAVAILABLE.search(html.unescape(heading + body)):
        raise ValueError("Missing or withdrawn text")
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)
    if len(paragraphs) != body.count("<p") or len(paragraphs) != body.count("</p>"):
        raise ValueError("Incomplete paragraphs")
    text, documents = [], []
    map_after_text = False
    for para in paragraphs:
        if re.search(r"<a\b", para, re.I):
            link = re.fullmatch(r'(?:<u>)?<a\s+href="([^"]+)">([^<]+)</a>(?:</u>)?', para, re.S)
            if (not link or not clean(link[2]) or not re.fullmatch(
                    r"https://www\.dpird\.nsw\.gov\.au/__data/assets/pdf_file/\d+/\d+/[\w.-]+\.[Pp][Dd][Ff]", link[1])):
                raise ValueError("Unrecognised document")
            label = clean(link[2])
            if text and label.startswith("Map of "):
                map_after_text = True
            documents.append(dict(label=label, url=link[1]))
        elif clean(para):
            boundary = clean(para)
            # A second survey description can indicate a lost heading, even
            # without a map (as in the second Manning River section).
            if map_after_text or (text and boundary.startswith(("County of ", "Counties of "))):
                raise ValueError("Unexpected second boundary")
            text.append(boundary)
    if (not text or not text[0].endswith(".") or len(documents) != len(re.findall(r"<a\b", body, re.I))
            or clean(body) != " ".join(clean(p) for p in paragraphs if clean(p))):
        raise ValueError("Missing or malformed boundary")
    return dict(position=position, water=name, boundary="\n".join(text), documents=documents)


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or page.count("<h1>Spearfishing closures</h1>") != 1
            or NEXT_PAGE.search(page)):
        raise ValueError("Unexpected or incomplete schedule")
    year, = re.findall(r'<meta name="dcterms.date" content="(\d{4})"', page)
    if int(year) > today.year:
        raise ValueError("Future page year")
    section, = re.findall(r'(<div id="content_div_[^"]+">\s*<div><p><strong>Note:</strong>.*?</div>.*?</div>.*?)</div>', page, re.S)
    main = page.split("<h1>Spearfishing closures</h1>")[1].split("</main>")[0]
    if section.count("<h2") != len(re.findall(r"<h[1-6]\b", main, re.I)):
        raise ValueError("Unexpected content outside schedule")
    parts = re.split(r"(<h2\b[^>]*>.*?</h2>)", section, flags=re.S)
    intro = parts[0]
    if (not intro.rstrip().endswith("</div>") or not all(link in intro for link in RELATED) or "inland waters" not in intro
            or "Marine Protected Areas" not in intro or UNAVAILABLE.search(html.unescape(intro))
            or len(parts) // 2 != section.count("<h2") or section.count("<h2") != section.count("</h2>")):
        raise ValueError("Missing shared restrictions or incomplete headings")
    rows, skipped = [], []
    for pos, (heading, body) in enumerate(zip(parts[1::2], parts[2::2]), 1):
        try:
            rows.append(entry(pos, heading, body))
        except ValueError as exc:
            skipped.append(f"Section {pos} ({clean(heading) or 'unknown'}): {exc}")
    if not rows:
        raise ValueError("No verifiable closures")
    ocean = [r["boundary"] for r in rows if r["water"] == "Ocean Beaches"]
    if len(ocean) != 1:
        raise ValueError("Cannot verify statewide Ocean Beaches text")
    return rows, skipped, year, clean(intro), ocean[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of the heading, boundary or document label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain((args.search or ""))
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
            raise ValueError("Unexpected redirect away from the requested source")
        page = body.decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, skipped, year, intro, ocean = parse(page, today)
        selected = []
        for row in rows:
            if term in plain(row["water"]) or term in plain(row["boundary"]):
                selected.append(row)
            elif any(term in plain(doc["label"]) for doc in row["documents"]):
                selected.append(dict(row, matched_in="document label"))
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=year)
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), general=intro,
                    ocean_beaches=ocean, related=RELATED, note=NOTE)
        if today.year - int(year) > 1:
            meta["note"] += " Page predates last year. Closures may have changed."
        if not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial schedule" if skipped
                                  else "No matching text. Other closures may apply.", meta)
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(URL, OWNER),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(URL, OWNER))
    except ValueError as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, f"Cannot read schedule: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "year", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "sections.", m["note"])
        print(m["general"], *RELATED, sep="\n")
        if not any(r["water"] == "Ocean Beaches" for r in data["results"]):
            print("Ocean Beaches |", m["ocean_beaches"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            if "matched_in" in r:
                print("Search matched a document label only.")
            print(r["position"], r["water"], r["boundary"], sep=" | ")
            for doc in r["documents"]:
                print(doc["label"], doc["url"])
        print(CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
