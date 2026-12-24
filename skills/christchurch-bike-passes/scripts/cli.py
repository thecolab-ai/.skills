#!/usr/bin/env python3
"""Read Christchurch Adventure Park riding and hire price tables."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "christchurchadventurepark.com"
BASE = f"https://{HOST}"
URL = BASE + "/bike"
TERMS = BASE + "/terms-and-conditions"
CHAPERONE = BASE + "/experiences/families-at-the-park/chaperone-pass"
OWNER = "Christchurch Adventure Park"
NOTE = ("NZD including GST. Price date unknown. Table labels and age definitions differ. "
        "Quote both. No confirmation of availability or eligibility.")
HEADINGS = {
    ("Pass", "Adult 18+", "Senior / Student Photo ID needed", "Youth 10–17"): "Riding",
    ("Pass", "Adult 18+", "Senior / Student with ID", "Youth 10–17"): "Regular riding",
    ("Hire", "Adult 18+", "Youth"): "Hire",
}
MONEY = r"\$[1-9]\d{0,2}(?:,\d{3})*(?:\.\d{2})?"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(fragment):
    if re.search(r"<(?:del|s|strike|sup|sub)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|\shidden(?=[\s=>])|\ufffd", fragment, re.I):
        raise ValueError("Unclear or withdrawn text")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, max_bytes=700_000, timeout=14, same_page=True)
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]
            or "</html>" not in page or re.search(r"""class="[^"]*pagination""", page, re.I)):
        raise ValueError("Incomplete, paged or unexpected source")
    empty_page.no_next_page(page)
    return page


def conditions(page, terms):
    age, = re.findall(r"<h4>AGE DEFINITION</h4>(.*?)</ul>", terms, re.S)
    payment, = re.findall(r"<p>PAYMENT TERMS: (.*?)</p>", terms, re.S)
    if ("New Zealand dollars" not in visible_text(payment) or "Prices include GST" not in visible_text(payment)
            or not all(word in visible_text(age) for word in ("purchase", "Youth:", "Adult:", "Senior:", "Student", "ID"))):
        raise ValueError("Unverified age or price basis")
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)
    notes = [visible_text(age)]
    for key in ("Under 10s ride free", "Chaperone Passes are bought", "Bike rentals are available"):
        p, = [p for p in paragraphs if key in p]
        notes.append(visible_text(p))
    return notes


def pass_row(row, headers, today):
    label, *prices = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    visible_text(row)
    if row.count("<td") != len(prices) + 1 or "rowspan" in row:
        raise ValueError
    name = visible_text(re.findall(r"<strong>(.*?)</strong>", label, re.S)[0])
    details = visible_text(label)
    if not name or (details == name and name != "Bike hire only"):
        raise ValueError
    riders = headers[1:]
    if name in ("Family Day Pass", "Chaperone Pass"):
        if 'colspan="3"' not in row or headers[0] != "Pass":
            raise ValueError
        riders = ["Whole pass"]
    elif "colspan" in row:
        raise ValueError
    if name == "Family Day Pass":
        if (not re.search(r"\b[1-9]\d* adults and [1-9]\d* youths\b", details)
                or not re.search(rf"\bExtra youths {MONEY} each\.?$", details) or details.count("$") != 1):
            raise ValueError
    warning = None
    if "Season" in name:
        start, end = [datetime.strptime(s, "%d %B %Y").date()
                      for s in re.findall(r"\d{1,2} [A-Za-z]+ \d{4}", details)]
        if start > end:
            raise ValueError
        if not start <= today <= end:
            warning = "Outside the listed season in Pacific/Auckland. Current price unknown."
    pattern = MONEY
    if "Fortnightly" in name:
        pattern += rf" per fortnight \(total {MONEY}\)"
    elif name == "Bike hire only":
        pattern += " per hour"
    rates = {}
    for rider, cell in zip(riders, prices, strict=True):
        price = visible_text(cell)
        if name == "Chaperone Pass":
            if f'href="{CHAPERONE[len(BASE):]}"' not in cell or "under 10" not in details:
                raise ValueError
            price = price.removesuffix(" How the Chaperone Pass works")
        if not re.fullmatch(pattern, price):
            raise ValueError
        rates[rider] = price
    return dict(section=HEADINGS[headers], name=name, details=details, rates_nzd=rates, warning=warning)


def catalogue(page, today):
    tables = re.findall(r"(<table\b[^>]*>)(.*?)</table>", page, re.S)
    if len(tables) != page.count("<table") or len(tables) != page.count("</table>"):
        raise ValueError("Incomplete price tables")
    seen, rows, skipped = set(), [], []
    for opening, table in tables:
        header, *items = re.findall(r"<tr\b.*?</tr>", table, re.S)
        headers = tuple(visible_text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", header, re.S))
        if headers == ("Grade", "What to expect"):
            continue
        if (headers not in HEADINGS or headers in seen or not items or "colspan" in header
                or len(items) + 1 != table.count("<tr") or table.count("<tr") != table.count("</tr>")):
            raise ValueError("Unverified table layout")
        seen.add(headers)
        container = opening + header + "".join(re.findall(r"<(?:thead|tbody)\b[^>]*>", table, re.I))
        for i, row in enumerate(items, 1):
            try:
                visible_text(container)
                rows.append(pass_row(row, headers, today))
            except (ValueError, IndexError):
                label = re.sub("<[^>]+>", "", row.split("</td>")[0])
                skipped.append(f"{HEADINGS[headers]} row {i} {html.unescape(label).strip()[:70]}")
    if seen != set(HEADINGS) or not rows:
        raise ValueError("Missing or unreadable price tables")
    return rows, skipped


def check_chaperone(row):
    row["chaperone_url"] = CHAPERONE
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", fetch(CHAPERONE), re.S)
    p, = [visible_text(s) for s in paragraphs if "Chaperone Pass for only" in s]
    price, = re.findall(rf"under the age of 10, .*?Chaperone Pass for only ({MONEY})\.(?: |$)", p)
    row["chaperone_page_nzd"] = price
    if price != row["rates_nzd"]["Whole pass"]:
        row["warning"] = "The park publishes conflicting Chaperone Pass prices. Current charge unknown."


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Part of the item name")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        today = today or nztime.now().date()
        page = fetch(URL)
        rows, skipped = catalogue(page, today)
        total = len(rows) + len(skipped)
        matches = [r for r in rows if term in plain(r["name"])]
        if not matches:
            if skipped:
                raise ValueError("No verifiable match in partial table")
            raise Invalid("No matching pass or hire name. Omit --search to list all.")
        url = TERMS
        notes = conditions(page, fetch(TERMS))
        for row in matches:
            if row["name"] == "Chaperone Pass":
                try:
                    check_chaperone(row)
                except (nzfetch.FetchError, ValueError):
                    skipped.append("Chaperone Pass cross-check")
                    row["warning"] = "Linked price unverified. Current Chaperone Pass charge unknown."
        meta = provenance(URL, OWNER)
        meta.update(total=total, returned=len(matches),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True,
                    conditions=notes, terms_url=TERMS, currency="NZD", gst_inclusive=True, price_date=None, note=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify park prices. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["source_url"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("{returned} of {total} rows | single page".format(**meta), NOTE)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["section"], row["details"], sep=" | ")
            for rider, price in row["rates_nzd"].items():
                print(rider, price)
            if "chaperone_url" in row:
                print(row["chaperone_url"], row.get("chaperone_page_nzd", "unknown"))
            if row["warning"]:
                print(row["warning"])
        print(TERMS, *meta["conditions"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
