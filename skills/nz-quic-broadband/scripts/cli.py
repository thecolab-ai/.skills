#!/usr/bin/env python3
"""Canonical Python CLI for nz-quic-broadband."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from html import unescape
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.quic.nz/"
PUBLISHER = "Quic Broadband"
LICENCE = "Copyright Quic Broadband"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


PRICE = r"([1-9][0-9]{0,3}(?:\.[0-9]{2})?)"
SPEED = r"([1-9][0-9]*(?:\.[0-9]+)?[MG]bps)"
DETAILS = re.compile(r"\+ \$" + PRICE + r" setup fee (?:" + SPEED + " download " + SPEED +
                     " upload|" + SPEED + " down/up) Uncapped data")
NOTE = ("Price effective date unknown. Advertised speeds only. Address availability, actual speeds, "
        "equipment, add-ons and other charges unverified.")


def plans(tab, service):
    # Reject unexpected text such as promotional conditions outside a price heading.
    headings = re.findall(r"<(h[14])\b[^>]*>(.*?)</\1>", tab, re.S)
    values = [text(s) for _, s in headings]
    prefix = "Standard " if service == "standard" else ""
    if ([tag for tag, _ in headings] != ["h4", "h1", "h4"] * 3 or text(tab) != prefix + " ".join(values)):
        raise ValueError(f"Changed {service} card count, order or conditions")
    for pos in range(0, len(values), 3):
        name, monthly, details = values[pos:pos + 3]
        price = re.fullmatch(r"\$" + PRICE + "/m", monthly)
        fees = DETAILS.fullmatch(details)
        if not price or not fees or not re.fullmatch(r"[A-Z][A-Z0-9 ]{1,40}", name):
            raise ValueError(f"Invalid {service} plan, price, setup fee or speed")
        setup, down, up, symmetric = fees.groups()
        yield dict(plan=name, service=service, monthly_nzd=price[1], setup_nzd=setup,
                   download=down or symmetric, upload=up or symmetric, data="Uncapped")


def parse(page, today):
    if "</html>" not in page or "All prices listed include GST" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paginated page or missing GST statement")
    stamps = re.findall(r"<!-- Page cached by LiteSpeed Cache [\d.]+ on (.*?) -->", page)
    cached = None
    if stamps:
        cached, = stamps
        age = (today - datetime.strptime(cached, "%Y-%m-%d %H:%M:%S").date()).days
        if not -1 <= age <= 14:
            raise ValueError(f"Stale or future page cache {cached}")
    sections = re.findall(r">Our simple plans</h2>(.*?)<h2\b[^>]*>Is Quic right for you\?", page, re.S)
    if len(sections) != 1:
        raise ValueError("Missing or repeated plan section")
    tabs = re.split(r'<div data-title="([^"]*)" class="wp-block-themeisle-blocks-tabs-item">', sections[0])
    if len(tabs) != 5 or text(tabs[0]) or tabs[1] != "Standard" or 'alt="Hyperfibre"' not in unescape(tabs[3]):
        raise ValueError("Changed fibre tabs")
    rows = [*plans(tabs[2], "standard"), *plans(tabs[4], "hyperfibre")]
    if len({r["plan"] for r in rows}) != len(rows):
        raise ValueError("Duplicate plan")
    return cached, rows


def lookup(argv):
    parser = ArgumentParser(description="Quic NZ fibre plan prices and advertised speeds", allow_abbrev=False)
    parser.add_argument("--service", choices=("standard", "hyperfibre"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.quic.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        cached, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=None, page_cached_at=cached, cache_timezone=None, currency="NZD",
                    gst_included=True, total=len(rows), paging_complete=True, note=NOTE)
        if args.service:
            rows = [r for r in rows if r["service"] == args.service]
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['returned']} of {meta['total']} plans | NZD including GST")
        print(NOTE)
        print("Plan | Service | Monthly | Setup | Download | Upload | Data")
        for r in data["results"]:
            print(" | ".join(r.values()))
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
