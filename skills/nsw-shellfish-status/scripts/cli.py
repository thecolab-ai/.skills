#!/usr/bin/env python3
"""Read NSW Food Authority commercial shellfish harvest area listings."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.foodauthority.nsw.gov.au"
URL = f"https://{HOST}/industry/shellfish/status"
OWNER = "NSW Food Authority"
CREDIT = ("Includes material © State of New South Wales through the NSW Food Authority, "
          "sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.")
NOTICE = ("Published labels only. The Authority warns that updates may lag closures or restrictions, "
          "the list is not legally binding and farmers should confirm status before harvesting. "
          "Keep classification and reasons with each label. No safety or permission determination. "
          "Visible time labels only. Australia/Sydney assumed for age checks. Hidden timestamps can disagree.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def nodes(root, cls):
    return [e for e in root.iter() if cls in e.get("class", "").split()]


def label(root, cls):
    cell, = nodes(root, cls)
    value = " ".join(html.unescape("".join(cell.itertext())).split())
    if not value or "\ufffd" in value:
        raise ValueError("Unreadable " + cls)
    return value


def instant(text, fmt, zone):
    # The hidden datetime attributes disagree with the human-facing dates.
    local = datetime.strptime(text, fmt).replace(tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent local time")
    return local.astimezone(timezone.utc)


def card(root, published, zone):
    if any(e.tag in ("s", "del", "strike") or "line-through" in e.get("style", "").lower() for e in root.iter()):
        raise ValueError("Withdrawn text")

    def field(name):
        return label(root, "field--name-field-sqap-" + name)

    area = label(root, "sqap-card__title")
    ref = field("reference-number")
    status = field("status")
    if (not re.fullmatch("[0-9]+", ref) or status not in ("Open", "Closed")
            or nodes(root, "status-" + status.lower()) != nodes(root, "sqap-card") or not nodes(root, "sqap-card")):
        raise ValueError("Unverified reference or status")
    stamp = field("datetime")
    when = instant(stamp, "%d/%m/%Y - %I:%M%p", zone)
    if when > published:
        raise ValueError("Area date after page update")
    groups = {}
    for part in nodes(root, "sqap-card__condition"):
        heading = label(part, "sqap-card__label")
        if heading not in ("Reasons/Conditions", "Previous reasons/Conditions") or heading in groups:
            raise ValueError("Changed reason headings")
        items = [label(e, "sqap-card__item") for e in nodes(part, "sqap-card__item")]
        if not items or len(items) != len(part.findall(".//li")):
            raise ValueError("Unreadable reasons")
        groups[heading] = items
    if ("Reasons/Conditions" not in groups
            or sum(map(len, groups.values())) != len(root.findall(".//li"))):
        raise ValueError("Incomplete conditions")
    return dict(zone=area, estuary=field("harvest-area"), program=field("program"), reference=ref,
                classification=field("classification"), listed_status=status, displayed_date=stamp,
                date_over_24h_before_update=published - when > timedelta(hours=24),
                reasons=groups["Reasons/Conditions"], previous_reasons=groups.get("Previous reasons/Conditions", []))


def parse(page, now, zone):
    if "</html>" not in page or re.search(r"\bpager__item\b", page, re.I):
        raise ValueError("Incomplete or paginated list")
    empty_page.no_next_page(page)
    updated, = re.findall(r"<p>The information below was last updated on ([^<]+)</p>", page)
    published = instant(updated, "%d %B %Y - %I:%M%p", zone)
    if published > now:
        raise ValueError("Page update is in the future")
    facets = re.findall(r'data-drupal-facet-item-id="sqap-status-[^"]+" data-drupal-facet-item-value="([^"]+)" '
                        r'data-drupal-facet-item-count="([0-9]+)"', page)
    totals = {key: int(count) for key, count in facets}
    blocks = re.findall(r"<article\b[^>]*>.*?</article>", page, re.S)
    if (not totals or len(totals) != len(facets) or not totals.keys() <= {"Open", "Closed"}
            or sum(totals.values()) != len(blocks) or page.count("node--view-mode-sqap-card") != len(blocks)):
        raise ValueError("Cannot reconcile area count with status filters")
    if not blocks:
        empty_page.check(page)
    parsed, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        name = None
        try:
            root = ET.fromstring(block.replace("&", "&amp;"))
            name = label(root, "sqap-card__title")
            parsed.append((pos, card(root, published, zone)))
        except (ValueError, ET.ParseError) as exc:
            skipped.append(dict(position=pos, zone=name, reason=str(exc)))
    counts = Counter(row["reference"] for _, row in parsed)
    rows = []
    for pos, row in parsed:
        if counts[row["reference"]] > 1:
            skipped.append(dict(position=pos, zone=row["zone"], reason="Duplicate reference"))
        else:
            rows.append(row)
    if (blocks and not rows) or Counter(r["listed_status"] for r in rows) - Counter(totals):
        raise ValueError("No verifiable areas or inconsistent status counts")
    stale = now - published > timedelta(hours=24)
    return rows, dict(latest_data=updated, page_over_24h_old=stale, total=len(blocks), published_counts=totals,
                      paging_complete=True, partial=bool(skipped or stale), skipped_count=len(skipped),
                      skipped=skipped, notice=NOTICE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Zone or estuary substring, or exact reference")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Supply a zone, estuary or reference")
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], max_bytes=1_500_000, timeout=16, same_page=True)
        rows, detail = parse(page, datetime.now(timezone.utc), zone)
        found = [r for r in rows if term in plain(r["zone"]) or term in plain(r["estuary"])
                 or (args.search or "").strip().casefold() == r["reference"]]
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(detail, returned=len(found))
        if not rows:
            meta["notice"] += " No areas listed. This does not establish that harvesting is permitted."
        elif not found and detail["skipped"]:
            raise ValueError(f"No match, but {detail['skipped_count']} listed areas could not be read")
        elif not found:
            raise InputError("No matching verified area. Absence does not establish harvest status.")
        return result_envelope(found, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney timezone data required", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify shellfish list: {exc}", meta)


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
