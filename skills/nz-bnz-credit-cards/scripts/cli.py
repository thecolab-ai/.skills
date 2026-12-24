#!/usr/bin/env python3
"""Canonical Python CLI for nz-bnz-credit-cards."""
from __future__ import annotations

import argparse
import json
import sys
import re
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.bnz.co.nz/personal-banking/credit-cards/compare-credit-cards"
PUBLISHER = "Bank of New Zealand"
LICENCE = "© Bank of New Zealand, website terms apply"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


CARDS = ["BNZ Lite Visa", "BNZ Advantage Visa Platinum"]
NOTICE = ("Undated comparison. Rates are variable, fees may change and lending criteria apply. "
          "Interest-free purchase days require payment of the full current statement balance by "
          "each due date. Separate cash advance and other charges may apply.")
MONEY = r"\$(0|[1-9]\d{0,2}(?:,\d{3})*)(\.\d{2})?"
RATE = r"(\d{1,2}(?:\.\d{1,2})?)% per annum"
REPAYMENT = r"\d{1,2}(?:\.\d+)?% or " + MONEY + r" \(whichever is more\)"


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def table_rows(markup):
    headers = None
    rows = {}
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.S):
        cells = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) != 3 or tr.count("<td") != 3 or not all(cells[1:]):
            raise ValueError("Incomplete comparison row")
        label = cells[0].rstrip("^ ")
        if headers is None:
            headers = cells[1:]
            if label:
                raise ValueError("Unexpected heading")
        elif not label or label in rows:
            raise ValueError("Missing or repeated comparison label")
        else:
            rows[label] = cells[1:]
    if not headers or len(rows) + 1 != markup.count("<tr"):
        raise ValueError("Missing comparison rows")
    return headers, rows


def parse(page):
    if "</html>" not in page or "\ufffd" in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Paged or incomplete comparison")
    body, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    for condition in ("This rate is variable", "Account fees are subject to change.",
                      "pay the full current balance shown on each statement by the due date "
                      "to take advantage of the interest-free days on purchases.",
                      "Total maximum ATM cash advance value, in a 24 hour period"):
        if condition not in text(body):
            raise ValueError("Review rate, fee or access conditions")
    first, second = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    heads, top = table_rows(first)
    names, bottom = table_rows(second)
    if (names != CARDS or not all(head.startswith(name + " A ") for name, head in zip(names, heads))
            or set(top) & set(bottom)):
        raise ValueError("Review card columns and fee headings")
    rows = {**top, **bottom}
    result = []
    for i, card in enumerate(names):
        def read(label, pattern):
            value = rows[label][i]
            if not re.fullmatch(pattern, value):
                raise ValueError(f"Check {label} units or conditions")
            return value

        def money(label, period=""):
            return read(label, MONEY + period).split()[0][1:].replace(",", "")

        result.append(dict(
            card=card,
            purchase_percent_pa=read("Purchase interest rate", RATE).split("%")[0],
            cash_advance_percent_pa=read("Cash advance", RATE).split("%")[0],
            account_fee_half_yearly_nzd=money("Account fee", " half-yearly"),
            additional_card_half_yearly_nzd=money("Joint/additional card", " half-yearly"),
            minimum_credit_limit_nzd=money("Minimum credit limit"),
            atm_cash_advance_limit_24h_nzd=money("ATM cash advance limit per day"),
            interest_free_days_up_to=int(read("Interest free days", r"Up to [1-9]\d?").split()[-1]),
            minimum_monthly_repayment=read("Minimum monthly repayment", REPAYMENT)))
    return result


def lookup(argv):
    parser = ArgumentParser(description="BNZ personal credit card rates and fees", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=600_000, allowed_hosts={"www.bnz.co.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        rows = parse(page)
        meta.update(latest_data=None, currency="NZD", notice=NOTICE, total=len(rows),
                    returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        return error_envelope(6, f"Check BNZ cards: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['total']} cards | NZD | {NOTICE}")
        for row in data["results"]:
            print(row["card"])
            print(f"  Purchase {row['purchase_percent_pa']}% p.a., cash advance {row['cash_advance_percent_pa']}% p.a.")
            print(f"  Half-yearly fees: account {row['account_fee_half_yearly_nzd']}, "
                  f"joint/additional card {row['additional_card_half_yearly_nzd']}")
            print(f"  Minimum credit limit {row['minimum_credit_limit_nzd']}, "
                  f"ATM cash advance limit per 24 hours {row['atm_cash_advance_limit_24h_nzd']}")
            print(f"  Up to {row['interest_free_days_up_to']} interest-free purchase days, "
                  f"minimum monthly repayment {row['minimum_monthly_repayment']}")
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
