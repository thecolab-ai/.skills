#!/usr/bin/env python3
"""Canonical Python CLI for nz-asb-credit-cards."""
from __future__ import annotations

import argparse
import json
import sys
import re
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.asb.co.nz/credit-cards"
PUBLISHER = "ASB Bank Limited"
LICENCE = "ASB Bank Limited, no open licence identified"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


CARDS = {"ASB Visa Flex", "ASB Visa Light", "ASB Visa Rewards", "ASB Visa Platinum Rewards"}
NOTICE = ("ASB personal Visa comparison only. Effective date and freshness unknown. "
          "Rates and fees can change. Credit criteria and terms apply. "
          "Other charges including cash advance and service fees may apply. "
          "Excludes promotions and transactions on linked cheque or savings accounts.")


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def single(pattern, value, label):
    matches = re.findall(pattern, value, re.S)
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous ASB {label}")
    return matches[0]


WITHDRAWN = re.compile(
    r"<(?:del|strike|s|template|script|style)\b|<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['\"]?true"
    r"|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|line-through|class\s*=\s*['\"][^'\"]*\bhidden\b)",
    re.I,
)


def parse(page):
    if ("</html>" not in page or empty_page.next_page(page) or "\ufffd" in page
            or "Credit criteria, rates and fees apply and are subject to change." not in page
            or "Cash advance and service fees may apply." not in page):
        raise ValueError("Incomplete or changed ASB comparison")
    section = single(r">Our credit card options</h2>(.*?)>Compare all the features of our credit cards</h4>",
                     page, "comparison section")
    blocks = section.split('<div class="hero-product"')[1:]
    if len(blocks) != 5 or "<ul>" in blocks[-1]:
        raise ValueError("Unexpected card count")
    terms, = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", page, re.S)
              if "Interest rate on cash advances currently " in p]
    if WITHDRAWN.search(terms):
        raise ValueError("Unverified cash advance terms")
    standard, flex = single(r"Interest rate on cash advances currently (\d{1,2}\.\d{2}%) p\.a\. applies "
                            r"excluding ASB Visa Flex cash advance interest rate currently (\d{1,2}\.\d{2}%) "
                            r"p\.a\. applies\.</p>", terms, "cash advance terms")
    rows, seen = [], set()
    for block in blocks[:-1]:
        path, name = single(r'<h4 class="half-margin"><a href="(/credit-cards/visa-[a-z-]+\.html)"[^>]*>'
                            r'([^<]+)</a></h4>', block, "name or link")
        if name not in CARDS or path != "/credit-cards/" + name[4:].lower().replace(" ", "-") + ".html":
            raise ValueError("Unrecognised ASB card")
        seen.add(name)
        if WITHDRAWN.search('<div class="hero-product"' + block):
            continue
        intro = text(single(r"<p>(.*?)</p>\s*<ul>", block, "card introduction"))
        features = single(r"<ul>(.*?)</ul>", block, "features")
        items = [text(s) for s in re.findall("<li>(.*?)</li>", features, re.S)]
        if len(items) != features.count("<li") or len(items) < 3 or not all(items):
            raise ValueError("Incomplete ASB features")
        fee = re.fullmatch(r"\$([1-9]\d*) annual card fee\.", items[0])
        if fee:
            amount = int(fee[1])
        elif items[0] == "$0 account fee." and "no annual card fee" in intro.lower():
            amount = 0
        else:
            raise ValueError("Missing or changed annual fee")
        purchase = re.fullmatch(r"(\d{1,2}\.\d{2}%) p\.a\. purchase( and cash advance)? interest rate\.", items[1])
        if not purchase or bool(purchase[2]) != (name == "ASB Visa Flex") or (purchase[2] and purchase[1] != flex):
            raise ValueError("Inconsistent purchase or cash advance rate")
        foreign = [s for s in items if s.startswith("No foreign currency fee ") and s.endswith(".")]
        if len(foreign) != 1:
            raise ValueError("Missing or changed foreign currency fee statement")
        if sum("foreign currency fee" in s or "interest rate" in s or "account fee" in s
               or "card fee" in s for s in items) != 3:
            raise ValueError("Changed rate or fee statements")
        rows.append(dict(card=name, annual_card_fee_nzd=amount, purchase_pa=purchase[1],
                         cash_advance_pa=flex if purchase[2] else standard, foreign_currency=foreign[0],
                         url="https://www.asb.co.nz" + path))
    if seen != CARDS or not rows:
        raise ValueError("Duplicate or missing ASB card")
    return rows


def lookup(argv):
    parser = ArgumentParser(description="ASB personal Visa comparison", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=500_000, allowed_hosts={"www.asb.co.nz"}, same_page=True)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        rows = parse(page)
        meta.update(latest_data=None, total=len(CARDS), returned=len(rows), paging_complete=True,
                    rate_unit="percent per annum", notice=NOTICE)
        missing = sorted(CARDS - {row["card"] for row in rows})
        if missing:
            meta.update(partial=True, warning=f"Withheld cards with hidden or struck content ({len(missing)}): "
                        + ", ".join(missing))
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['returned']} of {meta['total']} cards | retrieved {meta['retrieved_at']} | {SOURCE_URL}")
        print(NOTICE)
        if meta.get("warning"):
            print(meta["warning"])
        print("Card | Annual card fee NZD | Purchase p.a. | Cash advance p.a. | Foreign currency")
        for r in data["results"]:
            print(r["card"], r["annual_card_fee_nzd"], r["purchase_pa"], r["cash_advance_pa"],
                  r["foreign_currency"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
