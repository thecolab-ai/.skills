#!/usr/bin/env python3
"""Read the NT Parks Visitor Pass fees and park list."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://nt.gov.au/parks/visitor-pass"
OWNER = "Northern Territory Government"
LICENCE = "Northern Territory copyright, limited fair dealing"
ACST = timezone(timedelta(hours=9, minutes=30))
HEADERS = ["Pass type", "Adult", "Child (5 to 17 years)", "Family (2 adults and 4 children)", "Concession"]
DURATIONS = ["1-day pass", "3-day pass", "2-week pass", "1-month pass", "Annual pass (12 months)"]
NOTICE = ("AUD. Page revision date only. Current prices and access unconfirmed. "
          "Missing parks do not establish free entry.")


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table(markup, headers, skipped):
    head, body = markup.split("</thead><tbody>")
    labels = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    if labels != headers or not body.endswith("</tbody>"):
        raise ValueError("Changed pass table columns")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not rows or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Incomplete pass table")
    values = []
    seen = set()
    if headers == HEADERS and len(rows) != len(DURATIONS):
        raise ValueError("Missing pass durations")
    for number, row in enumerate(rows, 1):
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        label = cells[0] if cells else ""
        if row.count("<td") != len(cells) or row.count("</td>") != len(cells):
            cells = []
            label = DURATIONS[number - 1] if headers == HEADERS else label
        if headers == HEADERS and len(cells) == len(headers) - 1 and label.startswith("$"):
            # A price shifted into the first column is not a duration.
            label = ""
        if headers == HEADERS and label and label != DURATIONS[number - 1]:
            raise ValueError("Changed pass durations")
        if label and label.casefold() in seen:
            raise ValueError("Duplicate pass entry")
        seen.add(label.casefold())
        if (len(cells) != len(headers) or not all(cells)
                or (headers == HEADERS and not all(re.fullmatch(r"\$[1-9]\d*(?:\.\d{2})?", x)
                                                  for x in cells[1:]))):
            skipped.append(label or f"{headers[0]} row {number}")
            continue
        values.append(cells)
    if not values:
        raise ValueError("No verifiable pass rows")
    return values


def parse(page, now, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page):
        raise ValueError("Incomplete or paginated visitor pass page")
    stamps = [clean(body).removeprefix("Last updated: ").strip()
              for body in re.findall(r'<p class="mb-3 updated">(.*?)</p>', page, re.S)]
    modified, = re.findall(r'<meta name="dcterms.modified" content="([0-9-]+) ', page)
    updated = datetime.strptime(modified, "%Y-%m-%d").date()
    if (updated > now.astimezone(ACST).date() or len(stamps) > 1
            or (stamps and datetime.strptime(stamps[0], "%d %B %Y").date() != updated)):
        raise ValueError(f"Future or conflicting update date: {modified}")
    if page.count("<table") != 2 or page.count("</table>") != 2:
        raise ValueError("Changed visitor pass tables")
    fees, parks = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    prices = table(fees, HEADERS, skipped)
    amounts = []
    for duration, *values in prices:
        amounts.append(dict(duration=duration, prices_aud=dict(zip(HEADERS[1:], [x[1:] for x in values]))))
    locations = [dict(park=name, region=region) for name, region in table(
        parks, ["National park or reserve", "Region"], skipped)]
    # Select the page's qualifications, including the federal parks exclusion.
    conditions = [clean(p) for p in re.findall(r"<p>(.*?)</p>", page, re.S)
                  if clean(p).startswith(("The visitor pass allows", "You can only get your visitor pass",
                                          "You must be logged in the parks booking system"))]
    for prefix in ("All visitors will still", "Concession rates apply", "NT residents", "You can't use the visitor pass"):
        para, = re.findall(r"<p>(" + re.escape(prefix) + r".*?)</p>", page, re.S)
        conditions.append(clean(para))
    return modified, conditions, amounts, locations


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"nt.gov.au"}, timeout=15, max_bytes=300000)
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("view", choices=["fees", "parks"])
    parser.add_argument("--find", type=str.strip, help="park or region name fragment for parks")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.find is not None and (not plain(args.find) or args.view != "parks"):
            raise InvalidInput("Use --find with parks and a nonblank search")
        page = fetch_page(URL)
        meta = provenance(URL, OWNER, licence=LICENCE)
        now = datetime.now(timezone.utc)
        skipped = []
        updated, conditions, fees, parks = parse(page, now, skipped)
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
        rows = fees if args.view == "fees" else parks
        # Skips cover both tables. The duration table always has five source rows.
        skipped_fees = len(DURATIONS) - len(fees)
        total = len(DURATIONS) if args.view == "fees" else len(parks) + len(skipped) - skipped_fees
        if args.find:
            term = plain(args.find)
            rows = [r for r in rows if any(term in plain(v) for v in r.values())]
            # These parks appear only in the separate-pass paragraph, outside the NT list.
            exclusion = re.match(r"You can't use the visitor pass to enter (Kakadu) and "
                                 r"(Uluru-Kata Tjuta) National Parks\.", conditions[-1])
            if not rows and exclusion and "separate pass" in conditions[-1]:
                rows = [dict(park=name + " National Park", region=None, excluded=True,
                             condition=conditions[-1]) for name in exclusion.groups()
                        if term in plain(name) or term == plain(name + " National Park")]
                if rows:
                    total = len(exclusion.groups())
                    meta["separate_pass"] = True
        if not rows and skipped:
            raise ValueError("Cannot confirm match with skipped entries: " + ", ".join(skipped))
        if not rows:
            raise InvalidInput("No matching entry. Pass requirement unknown. Omit --find for the list.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NT pass page: {exc}", meta)
    meta.update(total=total, returned=len(rows), paging_complete=True, latest_data=updated,
                timezone="Australia/Darwin", notice=NOTICE, conditions=conditions, view=args.view)
    if (now.astimezone(ACST).date() - datetime.fromisoformat(updated).date()).days > 365:
        meta["notice"] += " Page over a year old. Current fees and park list unknown."
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} • {LICENCE}\n{URL} • retrieved {meta['retrieved_at']}")
        print(f"Updated {meta['latest_data']} NT • {meta['returned']}/{meta['total']} entries • {meta['notice']}")
        if meta.get("skipped"):
            print(f"Skipped {meta['skipped_count']}: " + ", ".join(meta["skipped"]))
        print(*meta["conditions"], sep="\n")
        for r in data["results"]:
            if meta["view"] == "fees":
                print(r["duration"], *(f"{k} {v}" for k, v in r["prices_aud"].items()), sep=" | ")
            else:
                print(r["park"], "Separate pass required" if r.get("excluded") else r["region"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
