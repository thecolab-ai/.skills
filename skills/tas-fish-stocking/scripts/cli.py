#!/usr/bin/env python3
"""Read one page of the Tasmanian Inland Fisheries Service stocking database."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.ifs.tas.gov.au/fisheries/stocking/"
PUBLISHER = "Inland Fisheries Service"
LICENCE = "Tasmanian Government. Non-commercial reproduction with attribution."
HEADINGS = ["Date", "Water", "Number", "Species", "Weight (g)", "Type", "Stocked from"]
WARNING = ("Historical releases on this page only. Numbers and weights are as published. "
           "Stocking history does not establish current fish populations.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={"www.ifs.tas.gov.au"}, timeout=12, max_bytes=500_000)
    if "</html>" not in page:
        raise ValueError("Incomplete stocking database")
    return single(r"<main\b[^>]*>(.*?)</main>", page)


def waters(page, selected=""):
    dropdown = single(r'<select name="water"[^>]*>(.*?)</select>', page)
    options = re.findall(r'<option value="(\d*)"([^>]*)>(.*?)</option>', dropdown, re.S)
    names = {text(name).casefold(): key for key, _, name in options if key}
    if (not names or "" in names or len(names) != len(options) - 1
            or len(options) != dropdown.count("<option") or len(set(names.values())) != len(names)
            or [key for key, attrs, _ in options if "selected" in attrs] != [selected]):
        raise ValueError("Changed or inconsistent water selector")
    return names


def query(number, water_id):
    params = {}
    if number is not None:
        params["page"] = number
    if water_id:
        params["water"] = water_id
    return "?" + urlencode(params) if params else ""


def pagination(section, number, water_id, count):
    if not 1 <= count <= 10:
        raise ValueError("Empty or unexpected page size")
    if "pagination" not in section:
        if number != 1 or count == 10 or "<a " in section or "Page " in section:
            raise ValueError("Cannot verify paging")
        return 1
    current, total = map(int, single(r"Page (\d+) of (\d+)", section))
    links = [html.unescape(h) for h in re.findall(r'<a href="([^"]+)">', section)]
    expected = [query(n, water_id) for n in (number - 1, number + 1) if 1 <= n <= total]
    if (current != number or number > total or links != expected or len(links) != section.count("<a ")
            or (number < total and count != 10)):
        raise ValueError("Unexpected page or navigation links")
    return total


def parse(page, number, water_id, name):
    head, body, navigation = single(r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>(.*)", page)
    headings = [text(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if headings != HEADINGS or len(rows) != body.count("<tr") or body.count("<td") != 7 * len(rows):
        raise ValueError("Changed stocking table")
    total = pagination(navigation, number, water_id, len(rows))
    records = []
    for row in rows:
        day, water, count, species, grams, kind, origin = map(text, re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S))
        date = datetime.strptime(day, "%d/%m/%Y").date().isoformat()
        if (not water or (name and name != water.casefold()) or not species
                or not re.fullmatch(r"[1-9]\d*", count)
                or (grams and not re.fullmatch(r"\d+(?:\.\d+)?", grams))
                or (records and date > records[-1]["date"])):
            raise ValueError("Inconsistent stocking entry, name or sort order")
        records.append(dict(date=date, water=water, fish_count=int(count), species=species,
                            weight_g=grams or None, type=kind or None, stocked_from=origin or None))
    return records, total


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--water", help="exact water name, ignoring case")
    parser.add_argument("--page", type=int, default=1, help="one-based page, default 1")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    retry = None
    try:
        args = parser.parse_args(argv)
        name = args.water.strip().casefold() if args.water is not None else None
        if name == "" or args.page < 1:
            raise InputError("Supply a water name and use positive page numbers")
        names = waters(fetch(SOURCE)) if name else {}
        if name and name not in names:
            raise InputError("Unknown water. Use an exact name from the stocking database.")
        key = names[name] if name else ""
        url += query(args.page if args.page > 1 else None, key)
        page = fetch(url)
        current_names = waters(page, key)
        if name and current_names != names:
            raise ValueError("Water names changed during retrieval")
        rows, total = parse(page, args.page, key, name)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=rows[0]["date"])
        meta.update(timezone="Australia/Hobart", page=args.page, total_pages=total, returned=len(rows),
                    total_records=len(rows) if total == 1 else None,
                    paging_complete=total == 1, next_page=args.page + 1 if args.page < total else None,
                    warning=WARNING)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified stocking data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{PUBLISHER} | {len(rows)} records | Page {args.page} of {total} | Australia/Hobart")
            print(WARNING)
            print(" | ".join(HEADINGS))
            for row in rows:
                print(" | ".join(str(v) if v is not None else "unknown" for v in row.values()))
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
