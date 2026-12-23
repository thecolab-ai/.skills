#!/usr/bin/env python3
"""Search the historical Queensland Heritage Register XML export."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

CATALOGUE = "https://www.data.qld.gov.au/dataset/the-queensland-heritage-register"
OWNER = "Queensland Government, Environment, Tourism, Science and Innovation"
NS = "{" + CATALOGUE.replace("www.", "") + "}"
CAUTION = ("Historical State Heritage export only. Later additions and changes may be missing. "
           "Current listing status is unknown. A missing match does not establish absence.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def release(page, today):
    block, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    graph = json.loads(block)["@graph"]
    dataset, = [e for e in graph if e["@type"] == "schema:Dataset"]
    download, = [e for e in graph if e["@type"] == "schema:DataDownload"]
    url = download["schema:url"]
    if ("</html>" not in page or dataset["schema:url"] != CATALOGUE
            or not dataset["schema:license"].endswith("creativecommons.org/licenses/by/4.0/")
            or download["schema:encodingFormat"] != "XML"
            or download["schema:name"] != "The Queensland Heritage Register"
            or not re.fullmatch(r"https://data\.des\.qld\.gov\.au/__data/assets/xml_file/\d+/\d+/heritage-register-[\w-]+\.xml", url)):
        raise ValueError("unexpected register catalogue")
    month, = re.findall(r"Data last updated: ([A-Za-z]+ \d{4})\s*$", download["schema:description"])
    updated = datetime.strptime(month, "%B %Y").date()
    if updated > today:
        raise ValueError("future export")
    return url, updated.strftime("%Y-%m")


def fields(place, period):
    def values(name):
        items = [e.text.strip() for e in place.findall(NS + name)]
        if not all(items):
            raise ValueError(f"blank {name}")
        return items

    def single(name, optional=False):
        items = values(name)
        if optional and not items:
            return None
        value, = items
        return value

    ref = single("place_ref")
    entered = datetime.strptime(single("register_entry_date"), "%Y-%m-%d 00:00:00").date()
    if not re.fullmatch("[0-9]{6}", ref) or entered.strftime("%Y-%m") > period:
        raise ValueError("unexpected reference or entry date")
    return dict(reference=ref, name=single("name"), alternate_names=values("alternate_name"),
                suburb=single("suburb", True), street_address=single("street_address", True),
                council=single("lga"), entry_date=entered.isoformat())


def parse(body, period, args):
    if b"<!DOCTYPE" in body:
        raise ValueError("unexpected XML declaration")
    seen, results = set(), []
    tree = ET.iterparse(io.BytesIO(body), events=("start", "end"))
    depth = 0
    newest = ""
    for event, elem in tree:
        if event == "start":
            depth += 1
            if depth == 1 and elem.tag != NS + "heritage_places":
                raise ValueError("unexpected register root")
            continue
        if depth == 2:
            if elem.tag != NS + "place" or elem.get("type") != "State Heritage":
                raise ValueError("unexpected register record")
            row = fields(elem, period)
            elem.clear()
            if row["reference"] in seen:
                raise ValueError("duplicate reference")
            seen.add(row["reference"])
            newest = max(newest, row["entry_date"])
            if ((not args.number or row["reference"] == args.number)
                    and (not args.suburb or args.suburb.casefold() == (row["suburb"] or "").casefold())
                    and (not args.name or any(args.name.casefold() in n.casefold()
                                              for n in [row["name"], *row["alternate_names"]]))):
                results.append(row)
        depth -= 1
    if not seen:
        raise ValueError("empty export")
    return results, len(seen), newest


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--number", type=str.strip, help="six-digit QHR number")
    parser.add_argument("--suburb", type=str.strip, help="exact suburb")
    parser.add_argument("--name", type=str.strip, help="part of name or alternate name")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    meta = provenance(CATALOGUE, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        filters = [args.number, args.suburb, args.name]
        if "" in filters or not any(filters) or (args.number and not re.fullmatch("[0-9]{6}", args.number)):
            raise InvalidInput("supply a six-digit --number, --name or --suburb, with no blank filters")
        page = nzfetch.fetch_text(CATALOGUE, allowed_hosts={"www.data.qld.gov.au"}, timeout=12, max_bytes=500_000)
        today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
        url, period = release(page, today)
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=period)
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"data.des.qld.gov.au"},
                                             timeout=25, max_bytes=36_000_000)
        if final != url:
            raise ValueError("unexpected XML redirect")
        results, total, newest = parse(body, period, args)
        meta.update(catalogue_url=CATALOGUE, newest_entry_date=newest, source_count=total,
                    total_matches=len(results), paging_complete=True, coverage="historical", warning=CAUTION)
        if not results:
            raise InvalidInput("No matching place in this export. " + CAUTION)
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Australia/Brisbane time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify heritage export: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
