#!/usr/bin/env python3
"""Transport Accident Investigation Commission: the public register, read as JSON."""
from __future__ import annotations

import argparse
import html
import re
from datetime import date
from typing import Any, Iterator
from urllib.parse import urlencode

from runner import Source

ROOT = "https://taic.org.nz"
REGISTER = ROOT + "/inquiries-recommendations"  # the page people see
FEED = ROOT + "/inquiries-recommendations-map"  # the same search as JSON, 12 records a page
LICENCE = "CC BY 4.0 unless TAIC says otherwise; not for use in legal proceedings (https://taic.org.nz/copyright)"
MODES = {"aviation": 9, "rail": 262, "maritime": 261}
MAX_PAGES = 120
WHOLE_WORDS = "TAIC matches whole words only: \"switch\" does not find \"switches\". Search again with other forms of the words."


def source(url: str) -> Source:
    return Source(url, "Transport Accident Investigation Commission", LICENCE, {"taic.org.nz"})


def plain(markup: str) -> str:
    markup = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", markup, flags=re.S | re.I)
    markup = re.sub(r"</t[dh]>\s*(?=<t[dh])", " | ", markup, flags=re.I)
    markup = re.sub(r"</(?:p|li|h\d|div|tr|figcaption|figure)>|<br\s*/?>", "\n", markup, flags=re.I)
    lines = (" ".join(line.split()) for line in html.unescape(re.sub(r"<[^>]*>", "", markup)).split("\n"))
    return "\n".join(line for line in lines if line)


def value(record: dict, field: str, part: str = "value") -> Any:
    """First entry of a register field. Every field is a list, and an unset one is empty."""
    return record[field][0][part] if record.get(field) else None


def register(src: Source, kind: str, modes: list[str], extra: dict[str, Any]) -> Iterator[dict]:
    """Every matching record once, in the register's order. Only an empty page ends the list."""
    query: dict[str, Any] = {f"field_mode[{MODES[m]}]": MODES[m] for m in modes}
    query.update({"type": kind, **extra})
    seen = set()
    for page in range(MAX_PAGES):
        data = src.json(f"{FEED}?{urlencode({**query, 'page': page} if page else query)}")
        if not isinstance(data, list):
            raise ValueError("the register did not return a list of records")
        if not data:
            return
        fresh = False
        for record in data:
            try:
                alias = value(record, "path", "alias")
            except (KeyError, IndexError, TypeError, AttributeError):
                alias = None
            if isinstance(alias, str) and alias:
                if alias in seen:
                    continue
                seen.add(alias)
            fresh = True
            yield record if isinstance(record, dict) else {}
        if not fresh:
            raise ValueError(f"register page {page + 1} only repeats earlier records")
    raise ValueError(f"the register did not end after {MAX_PAGES} pages")


def day(text: str | None) -> str | None:
    return date.fromisoformat(text).isoformat() if text else None


def label(record: Any) -> str:
    try:
        return value(record, "field_incident_id").strip() or "a record with no number"
    except (KeyError, IndexError, TypeError, AttributeError):
        return "a record with no number"


def limit(text: str) -> int:
    if not text.isdecimal() or not 1 <= int(text) <= 1000:
        raise argparse.ArgumentTypeError("--limit must be a whole number from 1 to 1000")
    return int(text)
