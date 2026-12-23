#!/usr/bin/env python3
"""Search NZQA's register of qualifications and assessment standards."""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys
import urllib.parse
from datetime import datetime
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SITE = "https://www.nzqa.govt.nz"
HOSTS = ("www.nzqa.govt.nz",)
SEARCH = SITE + "/nzqf/search/results.do"
DETAIL = SITE + "/nzqf/search/viewQualification.do"
PROVIDERS = SITE + "/nzqf/search/viewQualificationOrganisationList.do"
STANDARDS = SITE + "/framework/search/results.do"
PUBLISHER = "New Zealand Qualifications Authority (NZQA)"
LICENCE = "CC BY 4.0 (https://www2.nzqa.govt.nz/about-this-site/copyright/); attribute NZQA"
MAX_STANDARDS = 1000
TYPES = {"certificate": "Certificate", "diploma": "Diploma", "degree": "Degree", "postgraduate": "PostGrad"}
STATUSES = {"current": "Current", "expiring": "Expiring", "discontinued": "Discontinued", "all": "All"}
DETAIL_FIELDS = {
    "title": "Qualification Title", "type": "Qualification Type", "level": "Level", "credits": "Credits",
    "subject_area": "Subject Area", "purpose": "Strategic Purpose Statement", "graduate_profile": "Graduate profile",
    "education_pathways": "Education pathways", "employment_pathways": "Employment pathways",
    "entry_requirements": "Entry Requirements", "providers": "Education Organisation", "developed_by": "Developed By",
    "quality_assured_by": "Quality Assured By", "number": "Number", "status": "Status", "created": "Created", "next_review": "Next Review",
}


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def fetch(url: str, query: list[tuple[str, Any]]) -> tuple[str, str]:
    full = f"{url}?{urllib.parse.urlencode(query)}"
    try:
        body = nzfetch.fetch_bytes(full, accept="text/html", timeout=40, expect_json=False, allowed_hosts=HOSTS)[0]
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: blocked: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"NZQA unavailable: {exc}") from exc
    try:
        page = body.decode("utf-8")
    except UnicodeDecodeError:
        page = body.decode("cp1252", "replace")
    return re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I), full


def cells(row: str) -> list[str]:
    return re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)


# --- qualifications ---------------------------------------------------------

def parse_results(page: str) -> tuple[list[dict[str, Any]], int]:
    count = re.search(r'<div class="net">\s*([\d,]+) qualifications? found', page)
    if not count:
        if re.search(r"No [a-z ]*qualifications match the criteria", page):
            return [], 0
        raise SkillError(6, "NZQA's search page changed: no result count found")
    table = page[page.find('id="searchResults"'):] if 'id="searchResults"' in page else ""
    headings = [text(h) for h in re.findall(r'<div id="heading\d">(.*?)</div>', table)]
    if headings != ["Title", "Number", "Status", "Qualification Type", "Level", "Credits", "Organisation"]:
        raise SkillError(6, f"NZQA's results columns changed: {headings}")
    results = []
    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        parts = [text(cell) for cell in cells(row)]
        if not parts:
            continue
        if len(parts) != 8 or not parts[2]:
            raise SkillError(6, "NZQA's results rows changed")
        _tick, title, number, status, kind, level, credits, offered = parts
        many = re.match(r"(\d+) Organisations?\b", offered)
        results.append({
            "number": number, "title": title, "status": status, "type": kind, "level": level, "credits": credits or None,
            # A blank cell can be nobody, or a provider that only the qualification's own page names.
            "provider_count": int(many.group(1)) if many else 1 if offered else None,
            "provider": None if many else (offered or None),
            "url": f"{DETAIL}?selectedItemKey={urllib.parse.quote(number)}",
        })
    return results, int(count.group(1).replace(",", ""))


def cmd_search(args: argparse.Namespace) -> dict[str, Any]:
    if not args.text.strip():
        raise SkillError(2, "the search text is empty")
    query = [("q", args.text), ("type", TYPES.get(args.type or "", "")), ("lvl", args.level or ""), ("credit", ""), ("status", STATUSES[args.status])]
    page, url = fetch(SEARCH, query)
    found, total = parse_results(page)
    if bool(found) != bool(total):
        raise SkillError(6, f"NZQA counted {total} qualifications but listed {len(found)}")
    if args.status != "all" and any(r["status"].lower() != args.status for r in found):
        raise SkillError(6, "NZQA ignored the status filter")
    warnings = []
    if len(found) < total:
        warnings.append(f"NZQA lists only the first {len(found)} of {total}. Add a word, --level or --type to see the rest")
    if not total:
        warnings.append(f"No {args.status if args.status != 'all' else ''} qualification matches. Try other words, or --status all".replace("  ", " "))
    shown = found[: args.limit]
    if len(shown) < len(found):
        warnings.append(f"Showing {len(shown)} of {len(found)} read; raise --limit")
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta |= {"total_matches": total, "returned": len(shown), "truncated": len(shown) < total, "warnings": warnings}
    return result_envelope(shown, meta)


def parse_detail(page: str) -> dict[str, str]:
    start = page.find('summary="Qualification Overview"')
    if start < 0:
        raise SkillError(6, "NZQA's qualification page changed: no overview table")
    fields = {}
    pieces = re.split(r'<td class="title">\s*(.*?)\s*</td>', page[start:], flags=re.S)
    for label, body in zip(pieces[1::2], pieces[2::2]):
        fields.setdefault(text(label), text(body.split('<td><img class="help"')[0]))
    for label in ("Qualification Title", "Level", "Credits", "Status"):
        if label not in fields:
            raise SkillError(6, f"NZQA's qualification page changed: no {label}")
    return fields


def number_of(value: str) -> str:
    if not re.fullmatch(r"(?=.*\d)[A-Za-z0-9]{1,10}", value):
        raise SkillError(2, "give the qualification's number, for example 2660 or CN0617; find it with `search`")
    return value.zfill(4) if value.isdigit() else value.upper()  # older numbers such as 0077 need their leading zeros


def cmd_get(args: argparse.Namespace) -> dict[str, Any]:
    number = number_of(args.number)
    page, url = fetch(DETAIL, [("selectedItemKey", number)])
    fields = parse_detail(page)
    if not fields["Qualification Title"]:
        raise SkillError(2, f"NZQA has no qualification numbered {number}")
    record: dict[str, Any] = {key: fields.get(label) or None for key, label in DETAIL_FIELDS.items()}
    if record["number"] != number:
        raise SkillError(6, f"NZQA returned qualification {record['number']} instead of {number}")
    if record["employment_pathways"]:
        record["employment_pathways"] = re.sub(r"\s*To find out more about employment opportunities click on.*$", "", record["employment_pathways"]) or None
    count = re.match(r"(\d+) Organisations?\b", record["providers"] or "")
    record["provider_count"] = int(count.group(1)) if count else 0 if (record["providers"] or "").startswith("No organisations") else 1 if record["providers"] else None
    record["url"] = url
    warnings = ["This is the summary. Entry requirements, fees and start dates are set by each provider"]
    if record["status"] != "Current":
        warnings.append(f"This qualification's status is {record['status']}. Check for a replacement with `search`")
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta |= {"total_matches": 1, "returned": 1, "truncated": False, "warnings": warnings}
    return result_envelope([record], meta)


def provider(number: str, name: str, trading_as: str | None, distance: bool) -> dict[str, Any]:
    return {"qualification": number, "organisation": name, "trading_as": trading_as, "distance_learning_listed": distance}


def cmd_providers(args: argparse.Namespace) -> dict[str, Any]:
    number = number_of(args.number)
    page, url = fetch(PROVIDERS, [("qual", number)])
    empty_note = "NZQA lists no organisation offering this now"
    start = page.find('summary="Qualification organisation list"')
    title = re.search(r'<th class="cmptp">(.*?)</th>', page[start:], re.S) if start >= 0 else None
    if not title or not text(title.group(1)) or not cells(page[start:]):
        # A wrong number and a qualification with one or no provider can both give an empty list, so ask the qualification's own page.
        page, url = fetch(DETAIL, [("selectedItemKey", number)])  # the answer comes from this page, so cite it
        fields = parse_detail(page)
        if not fields["Qualification Title"]:
            raise SkillError(2, f"NZQA has no qualification numbered {number}")
        offered = fields.get("Education Organisation", "")
        if re.match(r"\d+ Organisations?\b", offered):
            raise SkillError(6, f"NZQA says {offered} but its provider list is empty")
        if not offered:
            empty_note = "NZQA's page does not say whether any organisation offers this. Check the status with `get`"
        names, name = ([] if not offered or offered.startswith("No organisations") else [offered]), fields["Qualification Title"]
        results = [provider(number, n, None, False) for n in names]
    else:
        name = text(title.group(1))
        results = []
        for cell in cells(page[start:]):
            whole = text(cell)
            distance = "(Distance learning available)" in whole
            whole = whole.replace("(Distance learning available)", "").strip()
            trading = re.search(r"\(Trading as: (.*)\)$", whole)
            results.append(provider(number, whole[: trading.start()].strip() if trading else whole, trading.group(1) if trading else None, distance))
        if any(not r["organisation"] for r in results):
            raise SkillError(6, "NZQA's provider list changed")
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta |= {
        "qualification_title": name, "total_matches": len(results), "returned": len(results), "truncated": False,
        "warnings": ["Listed organisations are approved to offer this. That does not mean a course is running now, and lists stay up for discontinued qualifications: check the status with `get`, then ask the provider" if results else empty_note],
    }
    return result_envelope(results, meta)


# --- standards --------------------------------------------------------------

def parse_standards(page: str) -> tuple[list[dict[str, Any]], str | None]:
    start = page.find('name="standards"')
    if start < 0:
        raise SkillError(6, "NZQA's standards page changed: no standards section")
    section = page[start:]
    stamp = re.search(r"Data as at (\d{1,2} \w+ \d{4})", section)
    as_at = datetime.strptime(stamp.group(1), "%d %B %Y").date().isoformat() if stamp else None
    results: list[dict[str, Any]] = []
    domain = level = None
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", section, re.S):
        heading = re.search(r'domain\.do[^>]*>(.*?)</a>', row, re.S)
        band = re.search(r"<strong>\s*Level (\d+)\s*</strong>", row)
        number = re.search(r'<span class="itemId">\s*(\d+)\s*</span>', row)
        if heading:
            domain, level = text(heading.group(1)), None
        elif band:
            level = int(band.group(1))
        elif number:
            parts = cells(row)
            credits = re.match(r"(\d+)\s", text(parts[5]) + " ") if len(parts) == 8 else None
            if len(parts) != 8 or not credits:
                raise SkillError(6, "NZQA's standards table changed")
            notes = [text(n) for n in re.findall(r"<i>(.*?)</i>", parts[4], re.S)]
            joined = " ".join(notes).lower()
            links = {kind: SITE + link for link, kind in re.findall(r'href="(/nqfdocs/[^"]+\.(pdf|doc))"', parts[7])}
            results.append({
                "number": int(number.group(1)), "kind": text(parts[3]), "title": text(re.sub(r"<i>.*?</i>", "", parts[4], flags=re.S)),
                "domain": domain, "level": level, "credits": int(credits.group(1)), "assessment": text(parts[6]) or None,
                "status": "expired" if "has expired" in joined else "expiring" if "expiring" in joined else "see notes" if notes else "current",
                "notes": notes, "replaced_by": [], "replacement_note": None, "document": links.get("pdf") or links.get("doc"),
            })
        elif re.search(r"replaced", row) and results:
            note = text(row)
            results[-1]["replacement_note"] = " ".join(filter(None, [results[-1]["replacement_note"], note]))
            # 'replaced by unit standards 1 and 2' names successors; 'replaced unit standard 1' names predecessors.
            for listed in re.findall(r"replaced by (?:(?:\w+ )?standards? )?((?:(?:AS|US)?\d+(?:, | and |, and )?)+)", note):
                results[-1]["replaced_by"] += [int(n) for n in re.findall(r"\d+", listed)]
    if not results and "No standards found" not in section:
        raise SkillError(6, "NZQA's standards page changed: no standards could be read")
    declared = re.search(r"([\d,]+) Assessment Standards?\b", page[:start])
    if declared and int(declared.group(1).replace(",", "")) != len(results) and len(results) < MAX_STANDARDS:
        raise SkillError(6, f"NZQA counted {declared.group(1)} standards but {len(results)} could be read")
    return results, as_at


def cmd_standards(args: argparse.Namespace) -> dict[str, Any]:
    wanted = args.text.strip()
    if len(wanted) < 3 and not wanted.isdigit():
        raise SkillError(2, "give a standard's number or at least 3 letters of its title or subject")
    page, url = fetch(STANDARDS, [("query", wanted), ("view", "all"), ("type", "UNIT"), ("maxItems", MAX_STANDARDS)])
    found, as_at = parse_standards(page)
    warnings = []
    if wanted.isdigit():
        found = [r for r in found if r["number"] == int(wanted)]
        if not found:
            raise SkillError(2, f"NZQA lists no standard numbered {wanted}")
    capped = len(found) >= MAX_STANDARDS
    if args.current:
        found = [r for r in found if r["status"] == "current"]
    if args.level:
        found = [r for r in found if r["level"] == args.level]
    if capped:
        warnings.append(f"PARTIAL: only the first {MAX_STANDARDS} standards were read. Use narrower words")
    if not found:
        warnings.append("No standard matches")
    if any(r["status"] == "expired" for r in found[: args.limit]):
        warnings.append("Expired standards can no longer be assessed; `replaced_by` lists what took over, when NZQA says")
    shown = found[: args.limit]
    if len(shown) < len(found):
        warnings.append(f"Showing {len(shown)} of {len(found)}; raise --limit")
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=as_at)
    meta |= {"total_matches": len(found), "returned": len(shown), "truncated": capped or len(shown) < len(found), "warnings": warnings}
    return result_envelope(shown, meta)


# --- output -----------------------------------------------------------------

def show(command: str, data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"{meta['returned']} of {meta['total_matches']} matches" + (f": {meta['qualification_title']}" if meta.get("qualification_title") else ""))
    for r in data["results"]:
        if command == "search":
            print(f"{r['number']}  {r['title']} | {r['status']}, {r['type']}, Level {r['level']}, {r['credits']} credits | {r['provider'] or ('providers not shown' if r['provider_count'] is None else str(r['provider_count']) + ' providers')}")
        elif command == "providers":
            print(f"- {r['organisation']}" + (f" (trading as {r['trading_as']})" if r["trading_as"] else "") + (" [distance learning listed]" if r["distance_learning_listed"] else ""))
        elif command == "standards":
            print(f"{r['number']}  {r['title']} | {r['kind']}, Level {r['level']}, {r['credits']} credits, {r['domain']} | {r['status'].upper()}")
            for note in [*r["notes"], *([r["replacement_note"]] if r["replacement_note"] else [])]:
                print(f"       {note}")
        else:
            for key, value in r.items():
                if value is not None:
                    print(f"{key.replace('_', ' ')}: {value}")
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    print(f"Source: {meta['source_url']} | {PUBLISHER}" + (f" | data as at {meta['latest_data']}" if meta.get("latest_data") else "") + f" | retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="NZQA qualifications and standards")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("search", help="find qualifications by words in the title or by number")
    p.add_argument("text")
    p.add_argument("--level", type=int, choices=range(1, 11), metavar="1-10")
    p.add_argument("--type", choices=sorted(TYPES))
    p.add_argument("--status", choices=sorted(STATUSES), default="current")
    p.add_argument("--limit", type=int, default=200)
    p.set_defaults(func=cmd_search)
    for name, func, about in (("get", cmd_get, "one qualification's summary"), ("providers", cmd_providers, "organisations approved to offer a qualification")):
        p = sub.add_parser(name, help=about)
        p.add_argument("number", help="qualification number, for example 2660")
        p.set_defaults(func=func)
    p = sub.add_parser("standards", help="unit, achievement and skill standards, by number or words")
    p.add_argument("text")
    p.add_argument("--level", type=int, choices=range(1, 11), metavar="1-10")
    p.add_argument("--current", action="store_true", help="leave out expiring and expired standards")
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=cmd_standards)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        if getattr(args, "limit", 1) < 1:
            raise SkillError(2, "--limit must be at least 1")
        data = args.func(args)
    except SkillError as exc:
        if "--json" in argv:
            print(json.dumps(error_envelope(exc.code, str(exc), provenance(SITE + "/", PUBLISHER), retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nzqa-qualifications: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(args.command, data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
