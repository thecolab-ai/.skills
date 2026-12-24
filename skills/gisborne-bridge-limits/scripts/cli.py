#!/usr/bin/env python3
"""Canonical Python CLI for gisborne-bridge-limits."""
from __future__ import annotations

import argparse
import html
import unicodedata
import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.gdc.govt.nz/services/roads/bridge-weights-and-speeds"
PUBLISHER = "Gisborne District Council"
LICENCE = "© Gisborne District Council. Attribute source and copyright. No sale or commercial exploitation."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


COLUMNS = ["Road", "Bridge name", "Route position (m) start - end", "Axle Limit (kgs)",
           "Gross Limit (kgs)", "Gross Limit %", "Speed (Km/Hour)"]
TEMPORARY = "https://www.gdc.govt.nz/services/roads/road-information"
NOTE = ("Published table only. Modification time dates the page. Current validity and temporary restrictions "
        "unknown. Missing or dashed cells give no limit information. No permission or safety determination.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete bridge {tag}")
    return parts


def weight(value, label, notes):
    if not value:
        return None
    if not re.fullmatch(r"[1-9]\d*(?:,\d{3})?", value):
        notes.append(f"{label}: {value}")
        return None
    return int(value.replace(",", ""))


def record(row, ids):
    if re.findall(r'<td headers="([^"]+)">', row) != ids:
        raise ValueError("incomplete or reordered bridge cells")
    fields = [text(c) for c in elements("td", row)]
    road, name, metres, axle, gross, percent, speed = [
        None if v.casefold() in ("", "-", "–", "—", "n/a") else v for v in fields]
    if not road or not name:
        raise ValueError("missing bridge or road")
    notes = []
    if not any((axle, gross, percent, speed)):
        notes.append("no restrictions supplied")
    if metres and not re.fullmatch(r"\d+\s*[-–]\s*\d+", metres):
        notes.append(f"position: {metres}")
        metres = None
    if percent and not re.fullmatch(r"\d{1,3}\s*(?:%|%?\s*C[lI]1)", percent, re.I):
        notes.append(f"gross percentage: {percent}")
        percent = None
    limit = re.fullmatch(r"(\d{1,3})(?:\s*km/h)?", speed or "", re.I)
    return dict(road=road, bridge=name, route_position_m=metres, axle_limit_kg=weight(axle, "axle", notes),
                gross_limit_kg=weight(gross, "gross", notes), gross_limit_percent_as_printed=percent,
                speed_kmh=int(limit[1]) if limit else None, spacing_note=None if limit else speed,
                warning="Unknown limits or position. " + " | ".join(notes) if notes else None)



def parse(page):
    dates = re.findall(r'<meta name="dcterms.modified"\s+content="([^"]+)"', page)
    if (len(dates) != 1 or "</html>" not in page or TEMPORARY not in page
            or "pagination" in page or "Class 1 (44 Tonnes)" not in text(page)):
        raise ValueError("incomplete, changed or paginated bridge page")
    empty_page.no_next_page(page)
    stamp = datetime.fromisoformat(dates[0])
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("invalid or future page timestamp")
    table, = elements("table", page)
    head, = elements("thead", table)
    body, = elements("tbody", table)
    ids = re.findall(r'<th id="([^"]+)">', head)
    if len(set(ids)) != 7 or [text(c) for c in elements("th", head)] != COLUMNS:
        raise ValueError("changed bridge limit headings or units")
    rows = [record(r, ids) for r in elements("tr", body)]
    if (len(rows) + 1 != len(elements("tr", table)) or len(rows) * 7 != len(elements("td", table))
            or len({(r["road"], r["bridge"], r["route_position_m"]) for r in rows}) != len(rows)):
        raise ValueError("incomplete or duplicated bridge records")
    return dates[0], rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gisborne posted bridge limits", allow_abbrev=False)
    parser.add_argument("--road", help="exact council road label")
    parser.add_argument("--bridge", help="exact bridge name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {"road": args.road, "bridge": args.bridge}
        if any(v is not None and not plain(v) for v in filters.values()):
            raise InputError("empty road or bridge label")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.gdc.govt.nz"}, timeout=12, same_page=True)
        stamp, rows = parse(page)
        matches = [r for r in rows if all(v is None or plain(v) == plain(r[k])
                                         for k, v in filters.items())]
        if not matches:
            raise InputError(f"No matching label in {len(rows)} council rows. Restrictions unknown.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, note=NOTE,
                    temporary_restrictions_url=TEMPORARY, percentage_basis="Class 1 (44 tonnes)",
                    time_zone="Pacific/Auckland")
        data = result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(LICENCE)
        print(f"{len(matches)} of {len(rows)} rows | page modified {stamp} | {NOTE}")
        print("Road | Bridge | Position m | Axle kg | Gross kg | Class 1 (44 tonnes) % | km/h | Speed note | Warning")
        for r in matches:
            print(" | ".join(str(v) if v is not None else ("" if k == "warning" else "unknown")
                             for k, v in r.items()))
        print("Temporary restrictions:", TEMPORARY)
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
