#!/usr/bin/env python3
"""Canonical Python CLI for nz-regional-banking-hubs."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import sys
import re
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.asb.co.nz/banking-with-asb/regional-banking-hubs.html"
PUBLISHER = "ASB Bank Limited"
LICENCE = "ASB Bank Limited, no open licence identified"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("Undated ASB listing. Current hours and holiday changes unverified. Missing schedules "
          "are unknown. Book a Banker is an ASB video consultation by advance appointment. "
          "Services may vary by bank.")
TIME = r"(?:[1-9]|1[0-2])(?::[0-5]\d)?(?:am|pm)"
RANGE = rf"from {TIME} to {TIME}"
DAYS = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"


def folded(value):
    return plain(value)


def site(panel, warnings):
    title, _, contents = panel.partition("</span>")
    match = re.fullmatch(r"([\w -]+) Banking Hub( ATM)?", title.strip())
    if not match:
        raise ValueError("Unexpected banking hub title")
    town, atm = match.groups()
    body, = re.findall(r"<p>(<b>Location:.*?</b>.*?)</p>", contents, re.S)
    lines = [" ".join(unescape(re.sub(r"<[^>]*>", " ", s)).split()) for s in body.split("<br>")]
    fields = {}
    for line in lines:
        if not line or line.startswith(("Phone:", "Email:")):
            continue
        if line.lower().startswith("smart atm lobby"):
            key, value = "Lobby", line
        else:
            key, _, value = line.partition(": ")
        if not value or key in fields:
            raise ValueError("Duplicate or incomplete location field")
        fields[key] = value
    address = fields.pop("Location")
    services = fields.pop("Services available")
    if town not in address or not services.startswith("Smart ATM"):
        raise ValueError("Missing address or ATM")
    hours = banker = None
    if atm:
        if not re.fullmatch(r"Smart ATM accessible 24/7\.", services):
            raise ValueError("Unexpected ATM access statement")
        access = services
    else:
        hours = fields.pop("Opening hours", "")
        if not re.fullmatch(r"Smart ATM, iPads, Phone(?:, Change Machine, Book a [Bb]anker)?\.", services):
            raise ValueError("Changed hub service list")
        access = fields.pop("Lobby", None)
        if not re.fullmatch(rf"{DAYS} to {DAYS} {RANGE}(?:, and Saturday, Sunday and public holidays {RANGE})?\.", hours):
            hours = None
            warnings.append(f"{town}: hub hours unknown")
        if access and not re.fullmatch(rf"Smart ATM [Ll]obby is open (?:24/7|7 days {RANGE})\.", access):
            access = None
            warnings.append(f"{town}: lobby hours unknown")
        if "book a banker" in services.lower():
            banker = fields.pop("ASB Banker Day", "")
            if not re.fullmatch(DAYS + r"\.", banker):
                banker = None
                warnings.append(f"{town}: ASB banker day unknown")
    if fields:
        warnings.append(f"{town}: unknown schedule labels, check ASB")
        if not all(key.startswith("ASB Banker") for key in fields):
            hours = banker = access = None
        else:
            banker = None
    return dict(town=town, kind="ATM" if atm else "hub", address=address, services=services,
                hub_hours=hours, atm_access=access, asb_banker_day=banker)


def parse(page, warnings=None):
    panels = page.split("<span class='heading-title'>")[1:]
    if ("</html>" not in page or empty_page.next_page(page) or "\ufffd" in page or not panels
            or page.count("<b>Location:") != len(panels) or "via video conferencing" not in page
            or "This service requires an appointment in advance." not in page):
        raise ValueError("Incomplete or changed ASB regional hub directory")
    if warnings is None:
        warnings = []
    rows = []
    for panel in panels:
        try:
            rows.append(site(panel, warnings))
        except (ValueError, KeyError) as exc:
            warnings.append(f"Skipped {panel.partition('</span>')[0].strip()}: {exc}")
    if not rows or len({folded(r["town"]) for r in rows}) != len(rows):
        raise ValueError("No readable locations or duplicate town")
    return rows


def lookup(argv):
    parser = ArgumentParser(description="Regional banking hubs and ATMs listed by ASB", allow_abbrev=False)
    parser.add_argument("--town", help="exact town ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=500_000, allowed_hosts={"www.asb.co.nz"}, same_page=True)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        warnings = []
        rows = parse(page, warnings)
        skipped = page.count("<span class='heading-title'>") - len(rows)
        selected = rows if args.town is None else [r for r in rows if folded(r["town"]) == folded(args.town.strip())]
        if not selected and skipped:
            raise ValueError("Town unverified. " + " ".join(warnings))
        if not selected:
            raise InputError("Unknown hub town. Omit --town to see all ASB listings.")
        meta.update(latest_data=None, total=len(rows) + skipped, returned=len(selected), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        result = result_envelope(selected, meta)
        if warnings:
            result["warnings"] = warnings
            meta.update(partial=True, skipped=skipped)
        return result
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify ASB directory: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['returned']} of {meta['total']} | {meta['timezone']}")
        print(NOTICE)
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["town"], row["kind"], row["address"], sep=" | ")
            if row["kind"] == "hub":
                print("  Hub hours", row["hub_hours"] or "unknown", row["services"])
                print("  ASB banker day", row["asb_banker_day"] or "not listed")
            print("  ATM access", row["atm_access"] or "not separately listed")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
