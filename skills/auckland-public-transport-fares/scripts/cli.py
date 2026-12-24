#!/usr/bin/env python3
"""Read Auckland Transport's published bus, train and ferry fare tables."""
import argparse
from datetime import date, datetime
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

ROOT = "https://at.govt.nz/bus-train-ferry/fares-and-discounts"
URLS = {"bus-train": ROOT + "/bus-and-train-fares", "ferry": ROOT + "/ferry-fares"}
LICENCE = "© Auckland Transport. Personal, non-commercial use. See AT copyright statement."
DISTANCES = ["CityLink bus", "1 zone", "2 zones", "3 zones", "4 or more zones"]
PASSENGERS = ["Adult", "Child (5 to 15)", "Secondary student", "Tertiary student",
              "Community Connect", "Accessible"]
BUS_GROUPS = {p + " bus and train fares" for p in PASSENGERS}
BUS_RULES = {"Child (0 to 4) fares", "Senior and SuperGold fares"}
PAYMENT = {"Paying with paper tickets or cash", "Automatic fare caps"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold().strip())
                   if not unicodedata.combining(c))


def parse_tables(panel, ferry, name):
    cards = re.findall(r'<at-data-card card-title="([^"]*)"[^>]*>(.*?)</at-data-card>', panel)
    if len(cards) != panel.count("<at-mini-table") or len(cards) != panel.count("<at-data-card"):
        raise ValueError("Unrecognised table layout")
    result = []
    for card_title, card in cards:
        (table_title, headings, data), = re.findall(
            r"<at-mini-table table-title='([^']*)' [^>]*table-headers='([^']*)' table-data='([^']*)'>", card)
        if bool(table_title) != ferry or bool(card_title) == ferry:
            raise ValueError("Missing or ambiguous fare type")
        axis = "distance"
        labels = DISTANCES
        if ferry and name == "Rakino Island":
            axis = "trip"
            labels = ["One way", "Return", "10 trips", "Stanley Bay surcharge"]
        elif ferry:
            axis = "payment_type"
            labels = ["Cash", "AT HOP"]
            if table_title == "Adult fares" and name not in (
                "Waiheke Island (Island Direct)", "Waiheke Island (Fullers360)"
            ) and "Contactless payments are not accepted" not in text(panel):
                labels = labels + ["Contactless"]
        header = [{"label": axis.replace("_", " ").capitalize(), "alias": axis},
                  {"label": "Fare", "alias": "fare"}]
        rows = json.loads(html.unescape(data))
        if json.loads(html.unescape(headings)) != header or not isinstance(rows, list):
            raise ValueError("Changed fare columns")
        if any(not isinstance(r, dict) or set(r) != {axis, "fare"} or
               not isinstance(r["fare"], str) or not re.fullmatch(r"\$\d+(?:\.\d\d)?", r["fare"])
               for r in rows) or [r[axis] for r in rows] != labels:
            raise ValueError("Unknown or incomplete fares")
        result.append(dict(label=html.unescape(table_title or card_title),
                           rows=[{axis: r[axis], "fare": r["fare"]} for r in rows]))
    return result


def verify_tables(name, tables, ferry):
    labels = [table["label"] for table in tables]
    if ferry:
        expected = [p + " fares" for p in PASSENGERS]
        if name == "Rakino Island":
            expected = expected[:3]
        elif name == "Rangitoto Island":
            expected = []
    elif name in BUS_RULES:
        expected = []
    else:
        hop = "AT HOP fares"
        if name.startswith("Adult "):
            hop = "AT HOP and contactless fares"
        elif name.startswith("Secondary "):
            hop = "AT HOP concession"
        expected = [hop, "Cash fares"]
    if labels != expected:
        raise ValueError("Missing or changed price tables")


def parse(page, ferry):
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    page = " ".join(page.split())
    (iso, shown), = re.findall(r'Last updated <time datetime="([^"]+)">([^<]+)</time>', page)
    updated = date.fromisoformat(iso)
    if updated.strftime("%d/%m/%Y") != shown or updated > datetime.now(NZ).date():
        raise ValueError("Unexpected update date")
    if re.search(r"""rel=['"]next|\bload more\b|\bnext page\b""", page, re.I):
        raise ValueError("Unexpected pagination")
    sections = re.findall("<at-accordion-section>(.*?)</at-accordion-section>", page)
    if len(sections) != page.count("<at-accordion-section"):
        raise ValueError("Incomplete sections")
    results = []
    shared = {}
    for section in sections:
        if not ferry and "<at-mini-table" not in section and not any(
            key in section for key in BUS_GROUPS | BUS_RULES | PAYMENT
        ):
            continue
        (subtitle, title), = re.findall(
            r'<at-accordion-toggle subtitle="([^"]*)"[^>]*>(.*?)</at-accordion-toggle>', section)
        name = text(title)
        panel, = re.findall(r"<at-accordion-panel [^>]*>(.*?)</at-accordion-panel>", section)
        notes = text(panel)
        if not notes and name != "Adult bus and train fares":
            raise ValueError("Missing conditions")
        if not ferry and name in PAYMENT:
            shared[name] = notes
            continue
        if ferry and name not in ("Rakino Island", "Rangitoto Island"):
            if subtitle.casefold() not in notes.casefold() or "fare cap" not in notes.casefold():
                raise ValueError("Inconsistent route or missing cap notes")
        if not name or (ferry and not subtitle.startswith("To or from ")):
            raise ValueError("Missing route")
        tables = parse_tables(panel, ferry, name)
        verify_tables(name, tables, ferry)
        item = dict(name=name, notes=notes, tables=tables)
        if ferry:
            item["connection"] = text(subtitle)
        if name == "Rangitoto Island":
            item["warning"] = "Price unknown. AT refers passengers to the operator."
        if ferry and "contactless payments are accepted" in notes.lower() and not any(
                r.get("payment_type") == "Contactless" for table in tables for r in table["rows"]):
            item["warning"] = "AT mentions contactless acceptance but the contactless price is unknown."
        results.append(item)

    if sum(len(r["tables"]) for r in results) != page.count("<at-mini-table"):
        raise ValueError("Unaccounted fare tables")
    if len(results) != len({(r["name"], r.get("connection")) for r in results}):
        raise ValueError("Repeated fare sections")
    if ferry:
        if len(results) < 19:
            raise ValueError("Missing ferry sections")
        paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", page)]
        conditions = [p for p in paragraphs if p.startswith(("Children under", "Children aged", "Seniors with",
                                                             "The SuperGold", "Passengers who are travelling"))]
        if len(conditions) != 6:
            raise ValueError("Check concession conditions")
    else:
        if {r["name"] for r in results} != BUS_GROUPS | BUS_RULES or shared.keys() != PAYMENT:
            raise ValueError("Missing bus or train sections")
        conditions = list(shared.values())
    return updated, results, conditions


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=URLS)
    parser.add_argument("query", nargs="?", help="passenger group for bus-train or route fragment for ferry")
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, "Auckland Transport", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = URLS[args.mode]
        query = normalise(args.query or "")
        if args.query is not None and not query:
            raise InputError("Supply a non-empty passenger group or ferry route")
        page = nzfetch.fetch_text(url, allowed_hosts={"at.govt.nz"}, timeout=15, max_bytes=2_000_000)
        updated, rows, conditions = parse(page, args.mode == "ferry")
        selected = [r for r in rows if query in normalise(r["name"]) or
                    query in normalise(r.get("connection", ""))]
        if not selected:
            raise InputError("No matching fare section. Omit the query to list all sections.")
        warnings = ["Unlisted prices are unknown. Check the conditions and page update date before use."]
        if (datetime.now(NZ).date() - updated).days > 365:
            warnings.append("AT page is over a year old. Current prices are unknown.")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows), currency="NZD",
                                              latest_data=updated.isoformat(), timezone="Pacific/Auckland",
                                              paging_complete=True, conditions=conditions, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify AT fare tables, conditions or update date.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} sections | NZD | updated {latest_data} Pacific/Auckland | {licence}".format(**info))
        for line in info["warnings"] + info["conditions"]:
            print(line)
        for group in result["results"]:
            print(group["name"], group.get("connection", ""))
            if group["notes"]:
                print(group["notes"])
            if "warning" in group:
                print(group["warning"])
            for table in group["tables"]:
                print(table["label"], " | ".join(" ".join(row.values()) for row in table["rows"]))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
