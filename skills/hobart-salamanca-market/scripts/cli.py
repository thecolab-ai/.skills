#!/usr/bin/env python3
"""Read the dated Saturday stall list from Hobart's Salamanca Market."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Salamanca Market, City of Hobart"
URL = "https://www.salamancamarket.com.au/About-us/Stallholders-trading-this-Saturday"
HOST = "www.salamancamarket.com.au"
ZONE = "Australia/Hobart"
LICENCE = "© Salamanca Market. Personal use. Direct reproduction requires City of Hobart consent."
NOTICE = ("Published list for the specified date only. Attendance may change. "
          "Missing names do not establish absence. Sites can be shared.")


def plain(text, *, site=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-" if site else " ", text)
    if site:
        text = re.sub(r"\s*-\s*", "-", text)
    return " ".join(text.casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def link(value):
    url = urljoin(URL, html.unescape(value))
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != HOST:
        raise ValueError("Unexpected market link")
    return url


def name_key(value):
    return re.sub(r"\s*&\s*", "&", re.sub(r"\band\b", "&", plain(value)))


def parse(page, details=None):
    if details is None:
        details = {}
    source = page
    page = re.sub(r"<!--.*?-->|<(template|script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"unavailable|unable to load|service error", text(page), re.I)
            or re.search(r"maintenance", text(re.sub(r"<tbody>.*?</tbody>", "", page, flags=re.S)), re.I)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", html.unescape(page), re.I)):
        raise ValueError("Incomplete market page")
    dates = re.findall(r"attending Salamanca Market on (Saturday \d{1,2} \w+ \d{4})", text(page))
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    if len(dates) != 1 or len(tables) != 1 or page.count("<table") != 1:
        raise ValueError("Expected one dated Saturday roster")
    day = datetime.strptime(dates[0], "%A %d %B %Y").date()
    if day.weekday() != 5:
        raise ValueError("Roster date does not match Saturday")
    maps = re.findall(r'href="([^"]*market-map[^"]*\.pdf)"', page, re.I)
    if len(maps) > 1:
        raise ValueError("Ambiguous market map")
    directory = URL + "/Casual-Stallholders"
    if f'href="{directory}"' in page:
        details["casual_directory_url"] = directory
    table = tables[0]
    row_pattern = r"<tr\b[^>]*>(.*?)</tr>"
    lines = re.findall(row_pattern, table, re.S)
    skeleton = re.sub(row_pattern, "", table, flags=re.S)
    if (not lines or text(lines[0]) != "Stallholder Name Site #" or table.count("<tr") != len(lines)
            or table.count("</tr>") != len(lines)
            or not re.fullmatch(r"<table\b[^>]*>\s*(?:<colgroup>.*?</colgroup>\s*)?"
                                r"<thead>\s*</thead>\s*<tbody>\s*</tbody>\s*</table>", skeleton, re.S)):
        raise ValueError("Missing or changed roster columns")
    if len(lines) == 1 and re.search(r"<td\b", source, re.I):
        raise ValueError("Unverified empty market roster")
    rows, seen, skipped = [], set(), []
    for position, line in enumerate(lines[1:], 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)
        name = text(cells[0]) if cells else ""
        try:
            if len(cells) != 2 or line.count("<td") != 2 or line.count("</td>") != 2:
                raise ValueError("Changed row width")
            links = re.findall(r'href="([^"]+)"', cells[0])
            label = text(cells[1])
            if (not name or not re.fullmatch(r"(?:Plaza )?\d+(?:\.\d+)*(?:[-‐‑‒–—―−]\d+)?", label)
                    or len(links) > 1 or len(links) != line.count("href=") or (name, label) in seen):
                raise ValueError("Unexpected or duplicate entry")
            rows.append(dict(stallholder=name, site=label, link=link(links[0]) if links else None))
            seen.add((name, label))
        except ValueError:
            skipped.append(f"row {position}" + (f" ({name})" if name else ""))
    if skipped:
        details["skipped"] = skipped
        if not rows:
            raise ValueError(f"No verifiable entries. Skipped {len(skipped)}: {', '.join(skipped)}")
    return day, link(maps[0]) if maps else None, rows


def today():
    return datetime.now(ZoneInfo(ZONE)).date()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--name", help="Part of the listed stallholder name")
    filters.add_argument("--site", help="Exact site label, e.g. 'Plaza 10'")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if (args.name is not None and not plain(args.name)) or (args.site is not None and not plain(args.site)):
            raise InputError("Supply a nonblank site or name")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=12, max_bytes=700_000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected market roster redirect")
        page = raw.decode("utf-8")
        details = {}
        day, market_map, rows = parse(page, details)
        skipped = details.get("skipped", [])
        listed = len(rows)
        if args.name:
            query, key = plain(args.name), name_key(args.name)
            rows = [r for r in rows if query in plain(r["stallholder"]) or key in name_key(r["stallholder"])]
        if args.site:
            site = plain(args.site, site=True)
            rows = [r for r in rows if site == plain(r["site"], site=True)]
        if skipped and not rows:
            raise ValueError(f"Skipped {len(skipped)} entries that may match: {', '.join(skipped)}")
        if listed and not rows:
            raise InputError(f"No match on {day}. Omit filters to see names and exact site labels.")
        now = today()
        relation = "past" if day < now else "today" if day == now else "future"
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(market_date=day.isoformat(), date_relative_to_hobart=relation, timezone=ZONE,
                    listed=listed, returned=len(rows), paging_complete=True, map_pdf=market_map, warning=NOTICE)
        meta.update(details)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} invalid or repeated entries: {', '.join(skipped)}."
        if not listed:
            meta["warning"] = "No stallholders listed. Attendance unknown. " + NOTICE
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ZoneInfoNotFoundError:
        code, message = 3, "The Australia/Hobart time zone database is required."
    except ValueError as exc:
        code, message = 6, f"Unverified market roster: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, f"{day} ({relation}, {ZONE})", f"{len(rows)} of {listed}", sep=" | ")
            print(meta["warning"])
            if market_map:
                print("Map", market_map)
            if "casual_directory_url" in meta:
                print("Approved casual traders (any date)", meta["casual_directory_url"])
            for row in rows:
                print(row["stallholder"], row["site"], row["link"] or "no link", sep=" | ")
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
