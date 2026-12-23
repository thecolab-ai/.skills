#!/usr/bin/env python3
"""Canonical Python CLI for nz-dcs-deposit-takers."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import urlsplit
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/deposit-takers-that-offer-dcs-protected-deposits"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AGENT = "RBNZ-Automated-Agent/TheColab/nz-dcs-deposit-takers"
NOTE = ("These providers offer some DCS-protected deposits. Specific products and personal coverage "
        "are unknown. Links are reproduced as published and have not been checked.")


def text(element):
    return " ".join(" ".join(element.itertext()).split())


def provider(row):
    if row.tag != "tr" or [c.tag for c in row] != ["td", "td"] or len(row[1]) != 1 or row[1][0].tag != "a":
        raise ValueError("Unexpected provider row structure")
    name = text(row[0])
    anchor = row[1][0]
    label = text(anchor)
    link = anchor.get("href", "")
    url = urlsplit(link)
    if (not name or not label.endswith(" website") or text(row[1]) != label or len(row.findall(".//a")) != 1
            or url.scheme not in ("https", "http") or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", url.netloc)
            or not link.isprintable() or " " in link):
        raise ValueError("Missing or invalid provider details")
    return dict(name=name, link_label=label, provider_url=link, https=url.scheme == "https")


def parse(page, today):
    if ("</html>" not in page or "Not all deposits offered by these deposit takers" not in page
            or 'rel="next"' in page or page.count("<table") != 1 or "\ufffd" in page):
        raise ValueError("Incomplete, changed or paginated DCS register")
    stamps = re.findall(r'Last updated:</div>\s*<div class="hero__metadata-detail">\s*'
                        r'<time datetime="([^"]+)">\s*([^<]+)</time>', page)
    if len(stamps) != 1:
        raise ValueError("Missing or ambiguous last update")
    iso, visible = stamps[0]
    updated = datetime.strptime(visible.strip(), "%d %B %Y").date()
    if updated.isoformat() != iso or not 0 <= (today - updated).days <= 365:
        raise ValueError(f"Inconsistent, future or stale register update {iso}")
    blocks = re.findall(r'<table class="table table--text">.*?</table>', page, re.S)
    if len(blocks) != 1:
        raise ValueError("Missing or incomplete table")
    table = ET.fromstring(blocks[0].replace("&nbsp;", " "))
    headings = [text(c) for c in table.findall("./thead/tr/th")]
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1
            or headings != ["Deposit takers", "DCS covered products"]):
        raise ValueError("Unexpected DCS columns")
    rows = [provider(row) for row in table[1]]
    if not rows or len({r["name"].casefold() for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate provider list")
    return iso, rows


def lookup(argv):
    parser = ArgumentParser(description="NZ deposit takers offering DCS-protected deposits", allow_abbrev=False)
    parser.add_argument("--name", help="substring of the provider name or published link label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = args.name.strip().casefold() if args.name is not None else ""
        if args.name is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a provider name or omit --name for the register")
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=1_000_000, browser_headers=False,
                                  headers={"User-Agent": AGENT}, allowed_hosts={"www.rbnz.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=updated, timezone="Pacific/Auckland", total=len(rows), paging_complete=True, note=NOTE)
        if term:
            rows = [r for r in rows if term in r["name"].casefold() or
                    term in r["link_label"].removesuffix(" website").casefold()]
            if not rows:
                raise InputError("No matching provider name. DCS coverage unknown. Omit --name to list all.")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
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
        print(f"{LICENCE} | DCS register updated {meta['latest_data']} NZ | {meta['returned']} of {meta['total']}")
        print(NOTE)
        for row in data["results"]:
            warning = "" if row["https"] else " [HTTP only]"
            print(f"{row['name']} | {row['link_label']} | {row['provider_url']}{warning}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
