#!/usr/bin/env python3
"""Read APRA's Australian Financial Claims Scheme list by institution or other name."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.apra.gov.au/financial-claims-scheme/banks-building-societies-and-credit-unions/"
       "list-authorised-deposit-taking")
OWNER = "Australian Prudential Regulation Authority"
TERMS = "© Australian Prudential Regulation Authority 2024. CC BY 4.0 with exceptions https://www.apra.gov.au/copyright"
SCOPE = ("APRA may omit trading names and excludes subsidiary and third-party names. "
         "Labels may include previous names. * marks a restricted ADI. This list cannot establish account coverage.")
MARKER = "This list below contains ADIs and their trading names and was last updated on"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normalise(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def label(item):
    name = " ".join((item.text or "").split())
    if item.tag != "li" or not normalise(name) or (item.tail or "").strip():
        raise ValueError("Unexpected or empty list item")
    return name


def items(group):
    if (group.tag != "ul" or not len(group) or (group.tail or "").strip()
            or (group.text or "").strip()):
        raise ValueError("Expected a complete APRA list")
    return list(group)


def parse_page(page, today):
    if re.search(r"""rel=["']next["']|pager__item--next""", page, re.I):
        raise ValueError("Unexpected pagination")
    if page.count(MARKER) != 1:
        raise ValueError("Missing or repeated APRA list introduction")
    section, end, _ = page.split(MARKER)[1].partition("</div>")
    header = re.match(r"\s*<strong>(\d{1,2} [A-Za-z]+ \d{4})\.? *</strong>\.?\s*</p>", section)
    if not end or not header:
        raise ValueError("Missing list date or incomplete page")
    updated = datetime.strptime(header[1], "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future APRA list date")
    # Parse only the closed list fragment. Never flatten nested names onto a neighbouring ADI.
    fragment = section[header.end():].strip().replace("&nbsp;", " ")
    if not fragment.startswith("<ul>") or "<!" in fragment:
        raise ValueError("Unexpected list markup")
    rows = []
    for institution in items(ET.fromstring(fragment)):
        name = label(institution)
        if len(institution) > 1:
            raise ValueError("Unexpected multiple sublists")
        aliases = items(institution[0]) if len(institution) else []
        if any(len(child) for child in aliases):
            raise ValueError("Unexpected nested name markup")
        rows.append({"adi_entry": name, "listed_under_entry": [label(child) for child in aliases]})
    if len(set(row["adi_entry"] for row in rows)) != len(rows) or not any(r["listed_under_entry"] for r in rows):
        raise ValueError("Duplicate institutions or missing nested names")
    return rows, updated


def lookup(argv):
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("list", help="read APRA's list")
    cmd.add_argument("--name", help="substring of the entry or a name listed under it")
    cmd.add_argument("--json", action="store_true", help="machine-readable output")
    meta = provenance(URL, OWNER, licence=TERMS)
    try:
        args = parser.parse_args(argv)
        query = normalise(args.name) if args.name is not None else ""
        if args.name is not None and not query:
            raise InputError("Supply at least one letter or digit")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_000_000, allowed_hosts={"www.apra.gov.au"})
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, updated = parse_page(page, today)
        selected = [r for r in rows if any(query in normalise(s) for s in [r["adi_entry"], *r["listed_under_entry"]])]
        meta = provenance(URL, OWNER, licence=TERMS)
        meta.update(latest_data=updated.isoformat(), listed=len(rows), returned=len(selected),
                    complete_page=True, scope=SCOPE, older_than_90_days=(today - updated).days > 90)
        if not selected:
            raise InputError("No matching text on APRA's list. Other names and account coverage are unknown.")
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify APRA list: {exc}"
    return error_envelope(code, message, meta)


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("APRA FCS list | {returned} of {listed} entries on page | updated {latest_data}".format(**info))
        if info["older_than_90_days"]:
            print("List more than 90 days old. Current names unknown.")
        print(info["scope"])
        for row in result["results"]:
            print(row["adi_entry"])
            for name in row["listed_under_entry"]:
                print("  -", name)
        print("{source_url} | retrieved {retrieved_at}".format(**info))
        print(TERMS)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
