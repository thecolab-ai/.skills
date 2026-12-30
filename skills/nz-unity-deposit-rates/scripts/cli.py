#!/usr/bin/env python3
"""Read Unity Credit Union savings and term deposit interest rates."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://unitymoney.co.nz/about-us/interest-rates/"
LICENCE = "Unity Credit Union. No open licence identified."
NOTICE = ("Indicative annual rates. NZD deposits. Effective date and freshness unknown. "
          "Rates may change without notice. Unity describes savings as secured shares. "
          "Early term withdrawals can reduce or forfeit interest.")
PRODUCTS = {"savings": "Savings accounts", "term": "Term deposits"}
DOLLARS = r"\$(?:\d+|\d{1,3}(?:,\d{3})+)"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def section(page, product):
    require(page.count("</html>") == 1
            and not re.search(r"""\srel\s*=\s*(?:["']\s*(?:[\w.-]+\s+)*)?next(?=[\s"'>])""", page, re.I),
            "Incomplete or paginated rates page")
    parts = page.split('<a class="btn-accordion one-faq"')
    blocks = [p for p in parts[1:] if plain(text(p.partition(">")[2].partition("</a>")[0])) == plain(PRODUCTS[product])]
    require(len(blocks) == 1, "Missing or ambiguous rate section")
    block = blocks[0]
    tables = block.split('<table class="table-structure">')[1:]
    require(tables and len(tables) == block.count("<table") == block.count("</table>")
            and (product == "savings" or len(tables) == 1), "Changed rate tables")
    return tables


def conditions(notes, title, account, term):
    items = [text(s) for s in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", notes, re.S)]
    terms = [v for v in items if v]
    require(" ".join(terms) == text(notes), "Changed rate notes")
    require(notes.count("<ul>") == notes.count("</ul>") == 1
            and notes.count("<li") == notes.count("</li>") and "indicative" in text(notes).lower(), "Incomplete rate conditions")
    require(re.search(rf"Maximum deposit {DOLLARS}(?:\.\d+)? million per (?:members?|customer)\b", text(notes)),
            "Missing deposit limit")
    if term:
        require(re.search(rf"Minimum deposit is {DOLLARS} for members and {DOLLARS} for members under \d+ years old",
                          text(notes)) and "Interest can be paid" in text(notes)
                and "calculated on a daily basis" in text(notes), "Check minimum and interest payments")
    else:
        if account.startswith("kids saver"):
            require(re.fullmatch(r"kids saver \(ages \d+ \d+ yrs\)", account)
                    and re.search(r"\d\s*[-\u2010-\u2015\u2212]\s*\d", title), "Check age restriction")
        require("whole account balance" in text(notes), "Missing balance basis")
        if account == "loyalty saver":
            require("existing accounts only" in text(notes), "Check existing accounts restriction")
        if account == "online saver":
            require("internet banking" in text(notes) and "email statements" in text(notes), "Check online terms")
        if account in ("online saver", "everyday saver"):
            require("paid monthly" in text(notes), "Check savings payment period")
    return terms


def label_key(label, term):
    return label.removesuffix("s") if term else label.replace(",", "")


def parse(page, product):
    term = product == "term"
    pattern = (r"[1-9]\d* months?" if term else
               rf"Interest|Up to {DOLLARS}|{DOLLARS} (?:to {DOLLARS}|and over)")
    rows, skipped, seen = [], [], set()
    for block in section(page, product):
        table, after = block.split("</table>")
        header, body = table.split("<tbody>")
        titles = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", header, re.S)]
        title = PRODUCTS[product] if term else text(header)
        account = plain(title).rstrip(" *")
        records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        require(records and len(records) == body.count("<tr") == body.count("</tr>") and "</tbody>" in body,
                "Incomplete rate rows")
        if term:
            require(titles == ["Term", "Interest rate"], "Unexpected term columns")
        else:
            require(titles == [title] and account not in seen and "saver" in account,
                    "Unrecognised savings table")
        seen.add(account)
        try:
            notes, close, _ = after.partition("</ul>")
            terms = conditions(notes + close, title, account, term)
        except ValueError as exc:
            skipped.extend(f"{title} row {i} ({exc})" for i in range(1, len(records) + 1))
            continue
        cells_by_row = [[text(x) for x in re.findall(r"<td>(.*?)</td>", record, re.S)] for record in records]
        labels = Counter(label_key(cells[0], term) for cells in cells_by_row if cells and cells[0])
        for i, (record, cells) in enumerate(zip(records, cells_by_row), 1):
            label = cells[0] if cells and cells[0] else f"row {i}"
            if labels[label_key(label, term)] > 1:
                skipped.append(f"{title} row {i} (duplicate {label})")
                continue
            match = re.fullmatch(r"(\d{1,2}\.\d{2})% p\.a\.(\*?)", cells[1]) if len(cells) == 2 else None
            if (not match or not re.fullmatch(pattern, label) or record.count("<td") != 2
                    or bool(match[2]) != (account == "loyalty saver")):
                skipped.append(f"{title} {label}")
                continue
            rows.append(dict(product=title, term_or_balance=label, rate_pct_pa=match[1], conditions=terms))
    require(rows, "No readable rates with verified terms")
    return rows, skipped


def fetch_page():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"unitymoney.co.nz"}, timeout=15,
                                         max_bytes=500_000, expect_json=False)
    require(final == URL, "Unexpected rates page redirect")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", choices=PRODUCTS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Unity Credit Union", licence=LICENCE, latest_data=None)
    try:
        args = parser.parse_args(argv)
        rows, skipped = parse(fetch_page(), args.product)
        meta = provenance(URL, "Unity Credit Union", licence=LICENCE, latest_data=None)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, latest_data=None,
                    notice=NOTICE, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Unity rates. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Unity Credit Union", meta["returned"], "of", meta["total"], "rate rows")
        print(NOTICE)
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        shown = set()
        for row in data["results"]:
            if row["product"] not in shown:
                print(row["product"], *row["conditions"], sep=" | ")
                shown.add(row["product"])
            print(row["term_or_balance"], row["rate_pct_pa"] + "% p.a.", sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
