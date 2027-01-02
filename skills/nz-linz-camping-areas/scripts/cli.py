#!/usr/bin/env python3
"""Look up LINZ camping areas in Central Otago and South Canterbury."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.linz.govt.nz"
URL = "https://www.linz.govt.nz/products-services/camping-areas/camping-areas-central-otago-and-south-canterbury"
OWNER = "Toitū Te Whenua Land Information New Zealand"
LICENCE = "CC BY 4.0 unless otherwise specified"
CHANGED = "source schema changed: "
LABELS = ("location:", "coordinates:", "maximum stay:")
# Lines that the yes/no answers carry in full. Text output prints every other line, such as a closure.
STANDARD = re.compile(r"toilet facilities are provided|this camping area does not have toilet facilities"
                      r"|self-contained vehicles are permitted|tents are (?:not )?permitted", re.I)


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("site", nargs="?", help="words in a site's name, location or district (default: all)")
    parser.add_argument("--tents", action="store_true", help="only sites where tents are permitted")
    parser.add_argument("--toilets", action="store_true", help="only sites with toilet facilities")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def plain(value: str) -> str:
    """For matching names: case, macrons, apostrophes and punctuation do not matter."""
    value = unicodedata.normalize("NFKD", value.replace("’", "").replace("'", ""))
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in value if not unicodedata.combining(c)).casefold()))


def said(lines: list[str], topic: str, yes: str, no: str) -> bool | None:
    """What the page says about one topic. Silence, or both answers at once, is None."""
    about = [line for line in lines if re.search(topic, line, re.I)]
    if len(about) != 1:
        return None
    if re.search(no, about[0], re.I):
        return False
    return True if re.search(yes, about[0], re.I) else None


def fact(lines: list[str], label: str) -> str | None:
    found = [line.partition(":")[2].strip() for line in lines if line.casefold().startswith(label.casefold() + ":")]
    return found[0] or None if len(found) == 1 else None


def read_site(name: str, district: str, lines: list[str], notes: list[str], notice: str | None) -> dict:
    where = re.fullmatch(r"(-\d{2}\.\d+)[,\s]+(\d{3}\.\d+)", fact(lines, "Coordinates") or "")
    good = where and -48 < float(where[1]) < -34 and 166 < float(where[2]) < 179
    return {
        "name": name,
        "district": district,
        "location": fact(lines, "Location"),
        "latitude": float(where[1]) if good else None,
        "longitude": float(where[2]) if good else None,
        "maximum_stay": fact(lines, "Maximum stay"),
        "tents": said(lines, r"\btents?\b", r"\btents? (?:are|is) (?:permitted|allowed)", r"\bnot\b|\bno tents?\b"),
        "toilets": said(lines, r"\btoilets?\b", r"\bprovided\b|\bavailable\b", r"\bnot\b|\bno toilets?\b"),
        "self_contained_vehicles": said(lines, r"self-contained", r"\bpermitted\b|\ballowed\b", r"\bnot\b|\bno\b"),
        "published": lines + notes,
        "notice_url": notice,
        "source_url": URL,
    }


def parse(markup: str) -> tuple[list[dict], dict]:
    try:
        empty_page.whole_list(markup)
    except ValueError as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from None
    page = empty_page.read(markup)
    titles = [" ".join(page.lines(node)) for node in page.find("h1")]
    areas = page.find("main div.prose h2")
    if not areas or not any("camping areas" in title.casefold() for title in titles):
        raise SourceError(6, CHANGED + "this is not the LINZ camping areas page")
    body = areas[0].parent
    dates = page.find("main div.last-updated time[datetime]")
    try:
        updated = datetime.strptime(dates[0].get("datetime")[:10], "%Y-%m-%d").date()
        future = updated > nztime.now().date()
    except (IndexError, ValueError):
        raise SourceError(6, CHANGED + "the page has no valid update date") from None
    if future:
        raise SourceError(6, CHANGED + "the page's update date is in the future")

    sites, warnings, rules, repeated, unread, before = [], [], [], {}, [], []
    district = current = None
    in_rules = started = False

    def finish():
        if current and current["lines"]:
            sites.append(read_site(**current))
        elif current:
            unread.append(current["name"])
            warnings.append(f"{current['name']}: its details could not be read, so this site was left out")

    for node in body.children:
        if isinstance(node, str):
            continue
        words = " ".join(page.lines(node, certain=True))
        if node.tag == "h2":
            finish()
            current, started = None, True
            in_rules = "rules" in words.casefold()
            district = re.sub(r"\s+camping areas?$", "", words, flags=re.I) if "camping area" in words.casefold() and not in_rules else None
        elif node.tag == "h3":
            finish()
            in_rules = False
            current = {"name": words, "district": district, "lines": [], "notes": [], "notice": None} if district else None
        elif in_rules and node.tag == "ul":
            for item in (child for child in node.children if not isinstance(child, str) and child.tag == "li"):
                lines = page.lines(item, certain=True)
                rules.append(" ".join([lines[0], "; ".join(lines[1:])]).strip())
                for line in lines[1:]:
                    site, _, limit = line.partition(":")
                    repeated[plain(site)] = limit.strip()
        elif not started and words:
            before.append(words)
        elif current:
            links = [one.get("href") for one in node.walk() if one.tag == "a" and one.get("href").lower().endswith(".pdf")]
            current["notice"] = current["notice"] or (links[0] if links else None)
            lines = page.lines(node, certain=True) if node.tag in ("ul", "ol", "p") else []
            details = not current["lines"] and any(line.casefold().startswith(LABELS) for line in lines)
            current["lines" if details else "notes"] += lines
    finish()
    if not sites:
        raise SourceError(6, CHANGED + "no camping areas could be read")
    partial = bool(warnings)
    for site in sites:
        other = repeated.get(plain(site["name"]))
        if other and other != site["maximum_stay"]:
            warnings.append(f"{site['name']}: the page gives two limits, {site['maximum_stay']!r} and {other!r}")
        unknown = [key for key in ("location", "latitude", "maximum_stay", "tents", "toilets", "self_contained_vehicles") if site[key] is None]
        if unknown:
            partial = True
            warnings.append(f"{site['name']}: not stated or not understood: {', '.join(unknown)}")
    if not rules:
        partial = True
        warnings.append("The rules for all sites could not be read")
    intro = " ".join(" ".join(page.lines(node)) for node in page.find("main div.node__intro-text")) or None
    intro = " ".join(filter(None, (intro, *before))) or None
    stated = re.search(r"\bmanage (\d+) camping areas", intro or "")
    if stated and int(stated[1]) != len(sites) and not partial:
        partial = True
        warnings.append(f"The page says there are {stated[1]} camping areas but {len(sites)} could be read")
    return sites, {"latest_data": updated.isoformat(), "introduction": intro, "rules": rules, "warnings": warnings,
                   "partial": partial, "listed": len(sites), "unread": unread}


def fetch() -> str:
    try:
        return nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True)
    except nzfetch.Blocked as exc:
        raise SourceError(4, str(exc), exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        if "answered HTTP 202" in str(exc):
            raise SourceError(4, "network error: LINZ blocked this request with an empty reply (HTTP 202). Try again later.") from exc
        raise SourceError(6, f"{CHANGED}{exc}") from exc


def run(argv: list[str]) -> dict:
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = cli_args.parse(build_parser(), argv)
        wanted = plain(args.site) if args.site else ""
        if args.site and not wanted:
            raise InputError("Give part of a site's name")
        sites, facts = parse(fetch())
        meta = {**provenance(URL, OWNER, licence=LICENCE), **facts}
        chosen = [s for s in sites if wanted in plain(" ".join(filter(None, (s["name"], s["location"], s["district"]))))]
        missed = [name for name in facts["unread"] if wanted and wanted in plain(name)]
        if not chosen and missed:
            raise SourceError(6, f"{CHANGED}the page lists {', '.join(missed)} but its details could not be read")
        if not chosen:
            names = ", ".join(f"{s['name']} ({s['location']})" for s in sites)
            raise InputError(f"No LINZ camping area on this page matches {args.site!r}. It lists: {names}")
        for flag, key in ((args.tents, "tents"), (args.toilets, "toilets")):
            chosen = [s for s in chosen if s[key]] if flag else chosen
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except SourceError as exc:
        return error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after)
    meta["total"] = len(chosen)
    return result_envelope(chosen, meta)


def shown(value) -> str:
    return {True: "yes", False: "no", None: "not stated"}[value]


def print_text(data: dict) -> None:
    meta = data["meta"]
    if not data["results"]:
        print("No camping area on the page has everything you asked for.")
    for site in data["results"]:
        print(f"{site['name']} ({site['district']}): {site['location'] or 'location not stated'}")
        print(f"  Maximum stay: {site['maximum_stay'] or 'not stated'}")
        print(f"  Tents: {shown(site['tents'])}. Toilets: {shown(site['toilets'])}. "
              f"Self-contained vehicles: {shown(site['self_contained_vehicles'])}")
        for line in site["published"]:
            if not line.casefold().startswith(LABELS) and not STANDARD.fullmatch(line.strip(" .")):
                print(f"  Also on the page: {line}")
        print(f"  Coordinates: {site['latitude']}, {site['longitude']}")
        print(f"  Notice: {site['notice_url'] or 'none linked'}")
    if meta["introduction"]:
        print(meta["introduction"])
    for rule in meta["rules"]:
        print("Rule:", rule)
    for warning in meta["warnings"]:
        print("Warning:", warning)
    print(f"Source: {OWNER}, {LICENCE}. {URL}")
    print(f"Page updated {meta['latest_data']}. Retrieved {meta['retrieved_at']}. Not a check on space or closures today.")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print_text(data)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main())
