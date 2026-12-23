#!/usr/bin/env python3
"""Canonical Python CLI for waikato-water-restrictions."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from datetime import date, datetime
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://www.waikatowaters.co.nz/en/our-water/find-my-alert-level"
PUBLISHER = "Waikato Waters"
LICENCE = "Personal, informational or non-commercial use unless otherwise stated"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def folded(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def blocks(section: str) -> list[tuple[str, str]]:
    """Read the visible headings, place list and guidance in document order."""
    pattern = r"<(h[1-6]|li|p|button)\b[^>]*>(.*?)</\1>"
    items = re.findall(pattern, section, re.S)
    if len(items) != len(re.findall(r"<(?:h[1-6]|li|p|button)\b", section)):
        raise ValueError("incomplete alert markup")
    result = []
    for tag, content in items:
        text = " ".join(unescape(re.sub(r"<[^>]*>", " ", content)).split())
        if text or tag != "p":
            result.append((tag, text))
    return result


def map_listing(items):
    if not items or items[-1][0] != "p" or not items[-1][1].startswith("Last updated "):
        raise ValueError("missing map update date")
    updated = datetime.strptime(items[-1][1][13:], "%d %B %Y").date()
    groups = {}
    seen = set()
    level = None
    for tag, text in items[1:-1]:
        if tag == "p" and level is None:
            continue
        heading = re.fullmatch(r"Alert Level ([123]) [-–] (.+)", text)
        if tag == "h4" and heading:
            level = int(heading[1])
            if level in groups:
                raise ValueError("duplicate map heading")
            groups[level] = {"level": level, "label": heading[2], "places": []}
        elif tag == "li" and level and text and folded(text) not in seen:
            seen.add(folded(text))
            groups[level]["places"].append(text)
        else:
            raise ValueError("unrecognised or duplicate map entry")
    if not groups or any(not row["places"] for row in groups.values()):
        raise ValueError("no named places for a listed alert level")
    return updated, groups


def level_rules(items):
    guidance = {}
    level = None
    field = None
    for tag, text in items[1:]:
        title = re.fullmatch(r"Alert Level ([123]): (.+)", text)
        if tag == "button" and title:
            level = int(title[1])
            if level in guidance:
                raise ValueError("duplicate alert guidance")
            guidance[level] = {"title": title[2]}
            field = None
        elif level and tag == "h4" and text in ("Restrictions", "Permitted activities"):
            field = text.lower().replace(" ", "_")
            if field in guidance[level]:
                raise ValueError("duplicate guidance heading")
            guidance[level][field] = []
        elif tag == "p" and field and text.startswith("✗" if field == "restrictions" else "✓") and text[1:].strip():
            guidance[level][field].append(text)
        else:
            raise ValueError("unrecognised alert guidance")
    if set(guidance) != {1, 2, 3} or any(not r.get("restrictions") or not r.get("permitted_activities")
                                          for r in guidance.values()):
        raise ValueError("incomplete alert guidance")
    return guidance


def parse(page: str, today: date, place: str | None = None) -> dict:
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    sections = re.findall(r"<section\b[^>]*>(.*?)</section>", page, re.S)
    maps = [blocks(s) for s in sections if "District Alert Level Map" in s]
    rules = [blocks(s) for s in sections if "Alert level guidance" in s]
    if (len(maps) != 1 or len(rules) != 1 or maps[0][:1] != [("h2", "District Alert Level Map")]
            or rules[0][:1] != [("h3", "Alert level guidance")] or "</html>" not in page):
        raise ValueError("missing, incomplete or ambiguous alert page")
    updated, groups = map_listing(maps[0])
    if updated > today:
        raise ValueError("map update is in the future")
    guidance = level_rules(rules[0])
    total = sum(len(row["places"]) for row in groups.values())
    rows = []
    for level, row in groups.items():
        advice = guidance[level]
        if folded(advice["title"]) != folded(row["label"]):
            raise ValueError("map and guidance labels disagree")
        if place is not None:
            row["places"] = [p for p in row["places"] if folded(p) == folded(place.strip())]
        if row["places"]:
            rows.append({**row, "restrictions": advice["restrictions"],
                         "permitted_activities": advice["permitted_activities"]})
    if not rows:
        raise InputError("place not listed in the Waikato Waters map text, restrictions unknown")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
    warning = "Map text only. Restrictions outside the named places are unknown."
    if (today - updated).days > 7:
        warning = "Map over seven days old. Current restrictions unknown. " + warning
    meta.update(total_places=total, returned_places=sum(len(r["places"]) for r in rows),
                paging_complete=True, time_zone="Pacific/Auckland", warning=warning)
    return result_envelope(rows, meta)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Waikato Waters published water restrictions")
    alerts = parser.add_subparsers(dest="command", required=True).add_parser("alerts")
    alerts.add_argument("--place", help="exact listed place, macrons optional")
    alerts.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.place is not None and not args.place.strip():
            raise InputError("give a place name")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.waikatowaters.co.nz"}, timeout=12)
        payload = parse(page, datetime.now(NZ).date(), args.place)
    except (nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        meta = payload["meta"]
        print(f"Waikato Waters map updated {meta['latest_data']} (Pacific/Auckland)")
        print(f"{meta['returned_places']} of {meta['total_places']} listed places. {meta['warning']}")
        for row in payload["results"]:
            print(f"Level {row['level']} — {row['label']} — {', '.join(row['places'])}")
            for key in ("restrictions", "permitted_activities"):
                print(key.replace("_", " ").capitalize())
                print(*row[key], sep="\n")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
