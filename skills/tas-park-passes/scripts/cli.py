#!/usr/bin/env python3
"""Read Tasmania's park pass and Cradle Mountain shuttle fee tables."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://parks.tas.gov.au/explore-our-parks/know-before-you-go/park-passes-and-entry-fees"
OWNER = "Tasmania Parks and Wildlife Service"
CREDIT = "© Tasmanian Government. Non-commercial use with attribution."
ZONE = "Australia/Hobart"
TABLES = {
    "daily": ("Daily Pass", 2),
    "icon": ("Icon Daily Pass", 3),
    "holiday": ("Holiday Passes", 2),
    "annual": ("Annual Park Pass", 2),
    "two-year": ("Two Year Parks Pass", 1),
    "shuttle": ("Cradle Mountain Shuttle Bus", 3),
}
NOTICE = ("AUD. Page modification time assumed Tasmania local. Fee effective date unknown. "
          "Other charges can apply. No eligibility or purchase confirmation.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).replace("\u200b", "").split())


def price_rows(table, key):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    count = TABLES[key][1]
    if len(rows) != count or table.count("<tr") != count or table.count("</tr>") != count:
        raise ValueError(f"Changed {key} fee count")
    result = []
    for row in rows:
        label, value = re.fullmatch(r"\s*<th\b[^>]*>(.*?)</th>\s*<td\b[^>]*>(.*?)</td>\s*", row, re.S).groups()
        label, value = clean(label), clean(value)
        if not label or "$" in label or any(row.count(t) != 1 for t in ("<th", "<td")):
            raise ValueError(f"Invalid {key} row label")
        entry = dict(category=label, price_aud=None, concession_aud=None, inclusion=None)
        if key == "shuttle" and label.startswith("24 hour") and value == "Included with purchase of Icon Day Pass":
            entry["inclusion"] = value
        else:
            amount = r"\$(\d+\.\d{2})"
            has_discount = key in ("annual", "two-year")
            pattern = amount + (r"\s*" + amount + r" - concession" if has_discount else "")
            match = re.fullmatch(pattern, value)
            if not match or any(float(p) <= 0 for p in match.groups()):
                raise ValueError(f"Unexpected {key} price or concession")
            entry["price_aud"] = match[1]
            if has_discount:
                entry["concession_aud"] = match[2]
        result.append(entry)
    if len({r["category"] for r in result}) != count:
        raise ValueError(f"Duplicate {key} category")
    return result


def parse(page, now):
    if "</html>" not in page or "\ufffd" in page or empty_page.next_page(page):
        raise ValueError("Incomplete or paginated pass list")
    stamp, = re.findall(r"<p>Last modified ([^<]+)", page)
    modified = datetime.strptime(stamp.strip(), "%d/%m/%Y %I:%M %p").replace(tzinfo=ZoneInfo(ZONE))
    if modified > now:
        raise ValueError(f"Future page revision: {stamp}")
    parts = page.split("</table>")
    if len(parts) != len(TABLES) + 1 or page.count("<table") != len(TABLES):
        raise ValueError("Missing or unexpected price tables")
    child, = re.findall(r"Children under 5 years are free of charge\.", parts[0])
    after = clean(parts[-1])
    concession, = re.findall(r"Concession pricing (.+?) Fee reviews", after)
    if "Excludes" not in concession:
        raise ValueError("Missing concession exception")
    results = []
    for key, part in zip(TABLES, parts):
        intro, table = part.split("<table")
        heading, details = intro.rsplit("<h2>", 1)[-1].split("</h2>")
        heading, details = clean(heading), clean(details)
        if not heading.startswith(TABLES[key][0]) or (key != "shuttle" and "shuttle" not in details):
            raise ValueError(f"Missing or changed {key} conditions")
        results.append(dict(kind=key, heading=heading, conditions=details or None,
                            prices=price_rows(table, key)))
    return modified.isoformat(timespec="minutes"), child, concession, results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kind", choices=TABLES, help="published table, default all six")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"parks.tas.gov.au"}, timeout=20, max_bytes=700000, same_page=True)
        meta = provenance(URL, OWNER, licence=CREDIT)
        now = datetime.now(timezone.utc)
        modified, child, concession, tables = parse(page, now)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Hobart time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify park prices: {exc}", meta)
    rows = [t for t in tables if not args.kind or t["kind"] == args.kind]
    meta.update(total=len(tables), returned=len(rows), paging_complete=True, latest_data=modified,
                timezone=ZONE, currency="AUD", children=child, concessions=concession, notice=NOTICE)
    if now - datetime.fromisoformat(modified) > timedelta(days=400):
        meta["notice"] += " The price page is over 400 days old."
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} • {CREDIT}\n{URL} • retrieved {meta['retrieved_at']}")
        print(f"Modified {meta['latest_data']} • {meta['returned']}/{meta['total']} tables • {meta['notice']}")
        print(meta["children"], meta["concessions"])
        for table in data["results"]:
            print(table["heading"], table["conditions"] or "")
            for r in table["prices"]:
                discount = f" / concession {r['concession_aud']}" if r["concession_aud"] else ""
                print(" ", r["category"], r["inclusion"] or r["price_aud"] + discount)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
