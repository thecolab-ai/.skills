#!/usr/bin/env python3
"""Read the advertised personal rates on BNZ's public product pages."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

MONEY = r"\$(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\.[0-9]{2})?"
ROOT = "https://www.bnz.co.nz/personal-banking/"
PATHS = {
    "investments": "investments/rates",
    "mortgages": "home-loans/compare-bnz-home-loan-rates",
    "rapid-save": "everyday-banking/rapid-save",
}
YEARS = ["1 year", "18 months", "2 years", "3 years", "4 years", "5 years"]
PIE = [f"{n} days" for n in range(30, 271, 30)] + YEARS
TABLES = {
    "investments": [
        ("rates-and-fees", "Term deposit rates", ["Term", "Interest rate p.a."], ["7 days"] + PIE),
        ("pie-rates-table", "BNZ Term PIE rates", ["Term", "Rate of return p.a."], PIE),
    ],
    "mortgages": [
        ("compare-rates", "Home loan rates",
         ["Term", "Standard Fixed or floating", "TotalMoney Offset",
          "Rapid Repay Revolving", "Mortgage One Revolving"], ["Floating", "6 months"] + YEARS),
        ("lep-table", "Low equity premium (LEP)", ["LVR", "Premium"],
         ["80.01% - 85%", "85.01% - 90%", "90.01% - 95%", "Over 95%"]),
    ],
    "rapid-save": [
        ("rates-and-fees", "Interest rates and fees", ["Type", "Rate/Fee"],
         ["Interest", "Monthly account fee", "Withdrawal fee"]),
    ],
}
# Select relevant paragraphs by content, since footnote numbering can change.
LOAN_NOTES = {
    "TotalMoney Terms": ("TotalMoney", "HL:TotalMoney terms"),
    "Additional Account": ("Rapid Repay and Mortgage One", "HL:Rapid repay fees"),
    "Available for customers managed": ("Mortgage One", "HL:MortgageOne"),
}
NOTES = {
    "Term deposit rates": ["Rates are subject to change. Account opening"],
    "BNZ Term PIE rates": ["Investments in the BNZ Term PIE"],
    "Home loan rates": ["All home loans are subject", "These rates are only available",
                        "TotalMoney Terms", "Additional Account", "Available for customers managed"],
    "Low equity premium (LEP)": [],
    "Interest rates and fees": ["Account opening and lending", "Interest and fees are calculated",
                                "The Rapid Save rate", "A “bank month”", "Within each bank month"],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    if not isinstance(value, str):
        raise ValueError("Expected text in BNZ table")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def parse(page, command):
    if "</html>" not in page or re.search(r'rel=["\x27]next["\x27]', page, re.I):
        raise ValueError("Incomplete or paginated BNZ page")
    section = page.partition('data-component="SmallPrint"')[2].partition("</article>")[0]
    paragraphs = [clean(p) for p in re.findall(r"<p>(.*?)</p>", section, re.S)]
    results = []
    for key, title, columns, labels in TABLES[command]:
        matches = re.findall(f'id="{key}" data-component="RichTextTable" data-parameters="([^"]+)"', page)
        if len(matches) != 1:
            raise ValueError(f"Missing or duplicated table for {title}")
        data = json.loads(html.unescape(matches[0]))
        if not isinstance(data, dict) or data.get("title") != title or not isinstance(data.get("table"), list):
            raise ValueError(f"Changed table format for {title}")
        table = data["table"]
        if command == "rapid-save":
            # Other rows concern overdrafts and linked cards.
            if len(table) != 8:
                raise ValueError("Changed Rapid Save table")
            table = table[:4]
        if len(table) != len(labels) + 1 or any(
            not isinstance(row, list) or len(row) != len(columns) for row in table
        ):
            raise ValueError(f"Incomplete or changed table for {title}")
        header, *rows = [[clean(cell) for cell in row] for row in table]
        if header != columns or [row[0] for row in rows] != labels:
            raise ValueError(f"Changed columns or terms for {title}")
        for i, row in enumerate(rows):
            for j, value in enumerate(row[1:]):
                pattern = r"\d{1,2}\.\d{2}%"
                if key == "compare-rates" and i and j:
                    pattern = "n/a"
                elif key == "lep-table" or command == "rapid-save":
                    pattern += r" p\.a\."
                if command == "rapid-save" and i:
                    pattern = MONEY
                    if i == 2:
                        pattern += f" for your first withdrawal each bank month, then {MONEY} per withdrawal"
                if not re.fullmatch(pattern, value):
                    raise ValueError(f"Unexpected rate or fee for {title}, {row[0]}")
        notes = []
        if command != "rapid-save":
            top = clean(data.get("bodyTextTop"))
            required = {"compare-rates": "per annum", "lep-table": "LVR"}.get(key, "paid")
            if required not in top:
                raise ValueError(f"Missing rate conditions for {title}")
            notes.append(top)
        if command == "investments":
            bottom = clean(data.get("bodyTextBottom"))
            product = "term deposit" if key == "rates-and-fees" else "BNZ Term PIE"
            if (not re.search(rf"\bfirst {MONEY} of total deposits\b", bottom)
                    or not re.search(rf"\bminimum {product} amount is {MONEY}\.$", bottom)):
                raise ValueError(f"Missing deposit limits for {title}")
            notes.append(bottom)
        for prefix in NOTES[title]:
            found = [p for p in paragraphs if p.startswith(prefix)]
            if len(found) != 1:
                raise ValueError(f"Check changed small print for {title}")
            if prefix == "The Rapid Save rate" and not re.search(
                rf"\bless than {MONEY} of total deposits\b", found[0]
            ):
                raise ValueError("Missing or invalid Rapid Save deposit limit")
            if prefix in LOAN_NOTES:
                products, ref = LOAN_NOTES[prefix]
                actual = [column.split(" Revolving")[0].removesuffix(" Offset")
                          for column, cell in zip(header, table[0]) if f'reference="{ref}"' in cell]
                if " and ".join(actual) != products:
                    raise ValueError(f"Changed footnote for {products}")
                notes.append(f"{products} — {found[0]}")
            else:
                notes.extend(found)
        results.append({"table": title, "rows": [dict(zip(header, row)) for row in rows],
                        "row_count": len(rows), "conditions": notes})
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in PATHS:
        sub.add_parser(name, allow_abbrev=False).add_argument("--json", action="store_true")
    url = ROOT + PATHS["investments"]

    def meta():
        return provenance(url, "Bank of New Zealand", licence="© Bank of New Zealand, website terms apply")

    try:
        args = parser.parse_args(argv)
        url = ROOT + PATHS[args.command]
        page = nzfetch.fetch_text(url, timeout=10, allowed_hosts={"www.bnz.co.nz"}, max_bytes=2_000_000)
        results = parse(page, args.command)
    except (InputError, nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta(), retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code

    info = dict(meta(), effective_date=None, currency="NZD", complete=True,
                total_rows=sum(t["row_count"] for t in results))
    if args.json:
        print(json.dumps(result_envelope(results, info), ensure_ascii=False))
    else:
        print(f"BNZ | {url} | Retrieved {info['retrieved_at']} | Effective date unknown")
        print(f"{info['total_rows']} rows (complete for this lookup) | NZD | Rates per annum")
        for table in results:
            print("\n" + table["table"])
            print(" | ".join(table["rows"][0]))
            for row in table["rows"]:
                print(" | ".join(row.values()))
            for note in table["conditions"]:
                print("-", note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
