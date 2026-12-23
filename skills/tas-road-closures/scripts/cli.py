#!/usr/bin/env python3
"""Read the Tasmania Police Current Road Conditions & Closures board."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.police.tas.gov.au/community-alerts/"
OWNER = "Tasmania Police"
ZONE = "Australia/Hobart"
STAMP = '<div class="road-closures-sync__stamp">'
ITEM = '<div class="accordion-item road-accordion__item">'
WARNING = ("Conditions can change without notice. Review dates and expected opening notes "
           "do not establish reopening. Unlisted roads have unknown status.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def record(block):
    title, = re.findall(r'<div class="road-accordion__title">(.*?)</div>', block, re.S)
    opening, = re.findall(r'<div class="road-accordion__opening">(.*?)</div>', block, re.S)
    title, opening = text(title), text(opening)
    if not title or not opening.startswith("Expected Opening: "):
        raise ValueError("Missing road title or expected opening")
    pairs = re.findall(r'<span class="road-accordion-content__label">(.*?)</span>\s*'
                       r'<span class="road-accordion-content__value">(.*?)</span>', block, re.S)
    fields = {text(k): text(v) for k, v in pairs}
    keys = {"Status:", "Affected Location:", "Reason:", "Date Reviewed:"}
    if (set(fields) - {"Authority:"} != keys or not all(fields.values())
            or len(fields) != len(pairs) or len(pairs) != block.count("road-accordion-content__label")
            or len(pairs) != block.count("road-accordion-content__value")):
        raise ValueError("Missing, duplicate or unexpected restriction field")
    restriction = fields["Status:"]
    road, separator, heading_status = title.rpartition(" – ")
    if not road or not separator or heading_status != restriction:
        raise ValueError("Road heading and restriction disagree")
    reviewed = datetime.strptime(fields["Date Reviewed:"], "%d %B %Y").date()
    return dict(title=title, restriction=restriction, affected_location=fields["Affected Location:"],
                reason=fields["Reason:"], authority=fields.get("Authority:"),
                expected_opening=opening.removeprefix("Expected Opening: "), reviewed=reviewed.isoformat())


def parse(page):
    section, end, _ = page.partition(STAMP)[2].partition("Find emergency road closures mapped")
    if page.count(STAMP) != 1 or not end or "</html>" not in page:
        raise ValueError("Missing or incomplete road board")
    if re.search(r'pagination|rel="next"|load more|next page', section, re.I):
        raise ValueError("Unexpected pagination on road board")
    header, *blocks = section.split(ITEM)
    if not blocks or any(page.count(key) != len(blocks) for key in
                         ("road-accordion__title", "road-accordion__item", "road-accordion__opening", "Date Reviewed:")):
        raise ValueError("No verifiable complete list of restrictions. Road status unknown.")
    stamp = datetime.strptime(text(header), "Last Updated: %I:%M%p, %d/%m/%Y")
    rows = [record(block) for block in blocks]
    if any(row["reviewed"] > stamp.date().isoformat() for row in rows):
        raise ValueError("Road review later than the board update")
    return stamp, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="substring of the heading or affected location")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL, OWNER)
    try:
        road = parser.parse_args(argv).road
        if road is not None and not road.strip():
            raise InputError("Supply a road or locality")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.police.tas.gov.au"}, timeout=12, max_bytes=2_000_000)
        stamp, rows = parse(page)
        meta = provenance(URL, OWNER, latest_data=stamp.isoformat(timespec="minutes"),
                          licence="Copyright Department of Police, Fire & Emergency Management")
        today = datetime.now(ZoneInfo(ZONE)).date()
        if stamp.date() != today:
            raise ValueError(f"Board update is outside today's Tasmania date ({today}). Conditions unknown.")
        meta.update(timezone=ZONE, listed=len(rows), paging_complete=True, warning=WARNING)
        if road:
            needle = " ".join(road.casefold().split())
            rows = [r for r in rows if needle in r["title"].casefold() or needle in r["affected_location"].casefold()]
            if not rows:
                raise InputError("No matching road notice. Access unknown.")
        meta["returned"] = len(rows)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data for Australia/Hobart"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Police road board error: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} of {meta['listed']} notices | Updated {meta['latest_data']} {ZONE}")
            print(WARNING)
            for row in rows:
                print(f"\n{row['title']} | Reviewed {row['reviewed']} | Authority: {row['authority'] or 'not supplied'}")
                print(f"{row['affected_location']}\nReason: {row['reason']}\nExpected opening: {row['expected_opening']}")
            print(URL, meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
