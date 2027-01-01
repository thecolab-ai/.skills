#!/usr/bin/env python3
"""Canonical Python CLI for nz-licensed-insurers."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/register-of-licensed-insurers"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AGENT = "RBNZ-Automated-Agent/TheColab/nz-licensed-insurers"
NOTE = ("Legal names only. RBNZ reports disclosed ratings and cannot guarantee they are current. "
        "Rating dates unknown. Blanks are unreported. Exemption markers are reproduced without interpretation.")
AGENCIES = ["A.M. Best", "Standard & Poor's", "Fitch"]
EXEMPTIONS = ["S38", "S59", "S60(2A)", "S119", "S204(4)"]
PROVISIONAL = "Provisionally licensed under s246(1A)"
MIN_ROWS = 79  # Observed 15 December 2026 register. Review shrinkage before accepting.


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_key(term):
    """Compare common spellings of legal names, retaining the registered text for display."""
    term = re.sub(r"[(),]", " ", term.replace(".", ""))
    term = re.sub(r"\s*&\s*", " & ", term)
    term = re.sub(r"\bnz\b", "new zealand", term)
    return " ".join(re.sub(r"\bltd\b", "limited", term).split())


def text(element):
    return " ".join(" ".join(element.itertext()).split())


def insurer(row, today):
    if (row.tag != "tr" or len(row) != 10 or
            any(c.tag != "td" or len(c) or "colspan" in c.attrib or "rowspan" in c.attrib for c in row)):
        raise ValueError("Incomplete insurer row or changed cell layout")
    name, date, *values = [text(c) for c in row]
    note = None
    if name.endswith("***"):
        name = name[:-3].strip()
        note = PROVISIONAL
    if not name or "*" in name:
        raise ValueError("Missing legal name or unknown footnote")
    effective = datetime.strptime(date, "%d/%m/%Y").date()
    if effective > today:
        raise ValueError("Future licence date")
    ratings, flags = values[:3], values[3:]
    if (not any(ratings) or ratings.count("Not required") not in (0, 3)
            or any(v and v != "Not required" and not re.fullmatch(r"([A-D])\1{0,2}(?: ?(?:\+\+?|-))?", v)
                   for v in ratings)
            or any(v not in ("", "Y") for v in flags)):
        raise ValueError("Unrecognised rating or exemption marker")
    return dict(name=name, licence_effective=effective.isoformat(), licence_note=note,
                ratings={k: v or None for k, v in zip(AGENCIES, ratings)},
                exemptions={k: v or None for k, v in zip(EXEMPTIONS, flags)})


def paged(query):
    return any(key.casefold() == "page" for key, _ in parse_qsl(query))


class PageLinks(HTMLParser):
    """Both the rel token list and numbered links can indicate a split table."""

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "link", "area"):
            return
        link = dict(attrs)
        rel = (link.get("rel") or "").casefold().split()
        if {"next", "prev"}.intersection(rel):
            raise ValueError("Unexpected pagination on a single-page RBNZ source")
        href = link.get("href") or ""
        if "?" not in href:
            return
        target = urlsplit(urljoin(SOURCE_URL, href))
        path = urlsplit(SOURCE_URL).path
        if paged(target.query) and unquote(target.path).lower().rstrip("/") in ("", path, "/en" + path):
            raise ValueError("Unexpected pagination on a single-page RBNZ source")


def parse(page, today):
    links = PageLinks()
    links.feed(page)
    links.close()
    if ("</html>" not in page or "Disclaimer on currency of ratings" not in page
            or len(re.findall(r"<table\b", page, re.I)) != 1 or "\ufffd" in page):
        raise ValueError("Incomplete, changed or paginated insurer register")
    stamps = re.findall(r'Last updated:</div>\s*<div class="hero__metadata-detail">\s*'
                        r'<time datetime="([^"]+)">\s*([^<]+)</time>', page)
    if len(stamps) != 1:
        raise ValueError("Missing or ambiguous last update")
    iso, visible = stamps[0]
    updated = datetime.strptime(visible.strip(), "%d %B %Y").date()
    if updated.isoformat() != iso or updated > today:
        raise ValueError(f"Inconsistent or future register update {iso}")
    blocks = re.findall(r'<table class="table table--text">.*?</table>', page, re.S)
    if len(blocks) != 1:
        raise ValueError("Missing or incomplete table")
    # Decode HTML entities once, leaving literal ampersands safe for XML.
    markup = re.sub(r"&(?:#[xX][0-9a-fA-F]+;|#\d+;|[a-zA-Z][a-zA-Z0-9]+;)?",
                    lambda m: html.escape(html.unescape(m[0]), quote=True), blocks[0])
    table = ET.fromstring(markup)
    headings = [[text(c) for c in tr] for tr in table.findall("./thead/tr")]
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 2
            or headings != [["Insurer", "Licence effective date", "Rating agency and rating", "Exemptions"],
                            ["", *AGENCIES, *EXEMPTIONS]]
            or any(c.tag != "th" for tr in table[0] for c in tr)
            or [c.get("colspan") for tr in table[0] for c in tr if c.get("colspan")] != ["3", "5", "2"]):
        raise ValueError("Changed insurer, agency or exemption headings")
    rows, skipped, names = [], [], set()
    provisional = False
    for number, row in enumerate(table[1], 1):
        if row.tag != "tr":
            raise ValueError("Changed insurer table body")
        name = text(row[0]) if len(row) else ""
        provisional |= name.endswith("***")
        name = name.removesuffix("***").strip()
        if len(row) < 10 and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", name):
            name = ""  # A missing first cell shifted the licence date into its place.
        if name:
            if name.casefold() in names:
                raise ValueError("Duplicate insurer name")
            names.add(name.casefold())
        try:
            rows.append(insurer(row, today))
        except ValueError:
            skipped.append(name or f"row {number}")
    if provisional != ("*** " + PROVISIONAL in page):
        raise ValueError("Missing provisional licence footnote")
    if len(table[1]) < MIN_ROWS:
        raise ValueError("Unexpectedly short insurer list")
    return iso, rows, skipped


def lookup(argv):
    parser = ArgumentParser(description="RBNZ register of licensed insurers", allow_abbrev=False)
    parser.add_argument("--name", help="substring of the legal name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.name) if args.name is not None else ""
        if args.name is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a legal name or omit --name for the register")
        body, _, final_url = nzfetch.fetch_bytes(
            SOURCE_URL, timeout=15, max_bytes=1_000_000, headers={"User-Agent": AGENT},
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(SOURCE_URL).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz" or final.query
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ page")
        page = body.decode("utf-8", "replace")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        updated, rows, skipped = parse(page, today)
        meta.update(latest_data=updated, timezone="Pacific/Auckland", total=len(rows) + len(skipped),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped),
                    skipped_names=skipped, note=NOTE)
        if skipped:
            meta["note"] += f" Partial register. Unreadable rows skipped ({len(skipped)}): {', '.join(skipped)}."
        if term:
            key = name_key(term)
            rows = [r for r in rows if term in plain(r["name"]) or key in name_key(plain(r["name"]))]
        meta["returned"] = len(rows)
        if not rows:
            if skipped:
                raise ValueError("Cannot verify a match. " + meta["note"])
            meta["note"] += " No matching legal name. Licensing unknown. Omit --name to list all."
        if (today - datetime.fromisoformat(updated).date()).days > 180:
            meta["note"] += " Possibly stale. This register is over 180 days old."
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
        print(f"{LICENCE} | Insurer register updated {meta['latest_data']} NZ | {meta['returned']} of {meta['total']}")
        print(meta["note"])
        for row in data["results"]:
            print(row["name"], " | licence effective", row["licence_effective"], row["licence_note"] or "")
            for field in ("ratings", "exemptions"):
                print("  " + field, " | ".join(f"{k} {v or '–'}" for k, v in row[field].items()))
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
