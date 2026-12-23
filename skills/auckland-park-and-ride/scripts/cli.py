#!/usr/bin/env python3
"""Read Auckland Park and Ride and Park and Sail conditions by site."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://at.govt.nz/driving-and-parking/park-ride"
LICENCE = "© Auckland Transport. Personal, non-commercial use only."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def folded(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def statements(body):
    parts = [text(x) for x in re.split(r"<(?:p|li|h4)\b[^>]*>", body)]
    facts = list(filter(None, parts))
    if (not facts or " ".join(facts) != text(body)
            or not any(re.search(r"\b(parks|parking spaces)\b", s, re.I) for s in facts)):
        raise ValueError("Incomplete listing")
    return facts


def land_sites(mode, body):
    # Train sections contain lists and a separate construction paragraph whose scope is unclear.
    level = "h4" if mode == "train" else "h3"
    chunks = re.split(fr"<{level}>(.*?)</{level}>", body, flags=re.S)
    if (text(chunks[0]) or len(chunks) < 3 or body.count("<h") != len(chunks) // 2):
        raise ValueError("Unexpected heading")
    sites, notes = [], []
    for heading, content in zip(chunks[1::2], chunks[2::2]):
        title = text(heading)
        if " - " not in title or "<ul>" not in content:
            raise ValueError("Missing site details")
        if mode == "train":
            for note in re.findall(r"<p>(.*?)</p>", content, re.S):
                if text(note):
                    notes.append(text(note))
            content = re.sub(r"<p>.*?</p>", "", content, flags=re.S)
            if ("<p" in content or not content.strip().startswith("<ul>")
                    or re.search(r"</ul>\s*<ul>", content)):
                raise ValueError("Unexpected train notes")
        if "bookable" in title.lower() and not all(s in text(content) for s in ("$", "public holidays")):
            raise ValueError("Missing booking terms")
        sites.append(dict(mode=mode, site=title, details=statements(content)))
    return sites, notes


def ferry_sites(body):
    chunks = re.split(r'<h3><a id="([\w-]+)"></a>(.*?)</h3>', body, flags=re.S)
    index = re.findall(r'<a href="#([\w-]+)"[^>]*>(.*?)</a>', chunks[0], re.S)
    if (not index or len(index) != body.count("<h3") or [k for k, _ in index] != chunks[1::3]
            or len(set(chunks[1::3])) != len(index) or chunks[0].count("<li>") != len(index)):
        raise ValueError("Ferry links and headings disagree")
    sites = []
    for (_, label), heading, content in zip(index, chunks[2::3], chunks[3::3]):
        title, summary = text(heading), text(label)
        if not title or not summary or ("at times" in summary and "$" not in content):
            raise ValueError("Missing ferry details")
        sites.append(dict(mode="ferry", site=title, index_label=summary, details=statements(content)))
    return sites


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next""", page)):
        raise ValueError("Incomplete page")
    (bus, train, ferry), = re.findall(r'<h2><a id="bus"></a>Bus park and ride</h2>(.*?)'
                                      r'<h2><a id="train"></a>Train park and ride</h2>(.*?)'
                                      r'<h2><a id="ferry"></a>Ferry park and sail</h2>(.*?)'
                                      r'<h2>Other parking options</h2>', page, re.S)
    for section in (bus, train, ferry):
        if (re.search(r"<h[1256]|\b(load more|next page)\b", section, re.I)
                or any(section.count("<" + tag + ">") != section.count("</" + tag + ">")
                       for tag in ("p", "li", "ul", "h3", "h4"))):
            raise ValueError("Changed structure")
    buses, _ = land_sites("bus", bus)
    trains, notes = land_sites("train", train)
    rows = buses + trains + ferry_sites(ferry)
    if len({folded(r["site"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate site")
    return rows, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("site", nargs="?", help="part of a site heading or ferry index label")
    parser.add_argument("--mode", choices=["bus", "train", "ferry"])
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(ROOT, "Auckland Transport", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        query = folded((args.site or "").strip())
        if args.site is not None and not query:
            raise InputError("Provide a site name")
        page = nzfetch.fetch_text(ROOT, allowed_hosts={"at.govt.nz"}, timeout=16, max_bytes=3_000_000)
        rows, notes = parse(page)
        selected = [r for r in rows if args.mode in (None, r["mode"])
                    and (query in folded(r["site"]) or query in folded(r.get("index_label", "")))]
        if not selected:
            raise InputError("No matching site listed. Parking unknown.")
        warning = ("Undated page may be stale. Site opening, current availability and unlisted details are unknown. "
                   "Figures can include subsets or planned spaces. Preserve all exceptions and conflicting notes.")
        if not any(r["mode"] == "train" for r in selected):
            notes = []
        if notes:
            warning += " Separate train notices have uncertain location and applicability."
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows), latest_data=None,
                                              currency="NZD", timezone="Pacific/Auckland", paging_complete=True,
                                              unassigned_train_notices=notes, warning=warning))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify AT Park and Ride listings. Check the source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{source_url} | retrieved {retrieved_at} | {licence}".format(**info))
        print("{total} of {listed} sites | {currency} | {timezone}".format(**info))
        print(info["warning"])
        for note in info["unassigned_train_notices"]:
            print("Unassigned train notice |", note)
        for row in result["results"]:
            print(row["mode"], row["site"], sep=" | ")
            if "index_label" in row:
                print("Index |", row["index_label"])
            for part in row["details"]:
                print(" -", part)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
