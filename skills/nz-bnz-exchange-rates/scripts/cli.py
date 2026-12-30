#!/usr/bin/env python3
"""Canonical Python CLI for nz-bnz-exchange-rates."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.bnz.co.nz/personal-banking/international/exchange-rates"
PUBLISHER = "Bank of New Zealand"
LICENCE = "© Bank of New Zealand, website terms apply"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


CODES = set("AUD BHD CAD CNY DKK EUR FJD XPF GBP HKD INR JPY KWD MYR NOK PKR PGK PHP WST SGD SBD "
            "ZAR KRW SEK CHF THB TOP AED USD VUV".split())
NOTICE = ("Indicative international payment rates up to NZD 99,999 per transaction. "
          "Foreign units per NZD 1. Updated on business days only. Rates may change without notice.")


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=600_000, allowed_hosts={"www.bnz.co.nz"})
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def payment_row(markup, item, code):
    if re.search(r"<(?:s|strike|del)\b|line-through", markup, re.I):
        raise ValueError("Withdrawn exchange rate")
    country, receive, send = [text(s) for s in re.findall(r"<td>(.*?)</td>", markup, re.S)]
    if (markup.count("<td") != 3 or not isinstance(item["country"], str) or not plain(item["country"])
            or country != f"{item['country']} ({code})"
            or receive != item["ttbuy"] or send != item["ttsell"]):
        raise ValueError("Inconsistent BNZ currency or payment rate")
    for value in (receive, send):
        if value and (not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,8})?", value) or float(value) <= 0):
            raise ValueError(f"Invalid rate for {code}")
    if receive and send and float(receive) < float(send):
        raise ValueError(f"Check send and receive directions for {code}")
    return dict(code=code, country=item["country"], you_receive=receive or None, you_send=send or None)


THRESHOLDS = re.compile(r"<h3>FX volume thresholds</h3>\s*<p>(.*?)</p>\s*<ul>(.*?)</ul>", re.S)


def volume_thresholds(page):
    # These are pricing bands only. The table gives figures for the first band.
    found = THRESHOLDS.findall(page)
    if len(found) != 1 or "NZ Dollar thresholds" not in text(found[0][0]):
        return None
    if re.search(r"<(?:s|strike|del)\b|line-through", "".join(found[0]), re.I):
        return None
    items = found[0][1]
    if re.sub(r"<li>.*?</li>", "", items, flags=re.S).strip():
        return None
    bands = [text(s) for s in re.findall(r"<li>(.*?)</li>", items, re.S)]
    if not bands or bands[0] != "$0 - $99,999":
        return None
    # Each lower limit must follow the preceding inclusive upper limit.
    lower = 0
    for band in bands[:-1]:
        start, sep, end = band.partition(" - ")
        if not sep or start != f"${lower:,}" or not re.fullmatch(r"\$[0-9]{1,3}(?:,[0-9]{3}){0,4}", end):
            return None
        upper = int(end[1:].replace(",", ""))
        if upper < lower:
            return None
        lower = upper + 1
    return bands if bands[-1] == f"${lower:,}+" else None


def parse(page, now):
    if ("</html>" not in page or "\ufffd" in page
            or re.search(
                    r"""\bhref\s*=\s*["']?[^"'\s>]*(?:\?|&(?:amp;)?)page=\d+|"""
                    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])""", page, re.I)):
        raise ValueError("Incomplete or paged rate list")
    encoded, = re.findall(r'data-component="ForeignExchangeRatesTable" data-parameters="([^"]+)"', page)
    data = json.loads(html.unescape(encoded))
    stamp = data["effectiveDate"]
    # BNZ also prints 24-hour times with a redundant AM/PM suffix.
    fmt = "%I:%M%p"
    if re.match(r"(?:1[3-9]|2[0-3]):[0-5]\dPM|00:[0-5]\dAM", stamp):
        fmt = "%H:%M" + stamp[5:7]
    wall = datetime.strptime(stamp, fmt + " (New Zealand local time), %d %B %Y")
    nz = wall.replace(tzinfo=NZ)
    if nz.utcoffset() != nz.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or skipped NZ daylight saving hour")
    age = now.timestamp() - nz.timestamp()
    if age < 0:
        raise ValueError(f"Future BNZ rate time {stamp}")
    outside_tables = re.sub(r"<table\b.*?</table>", "", THRESHOLDS.sub("", page), flags=re.S | re.I)
    if re.search(r"<(?:s|strike|del)\b|line-through", outside_tables, re.I):
        raise ValueError("Withdrawn BNZ payment conditions")
    body = text(outside_tables)
    if any(fragment not in body for fragment in (
            "individual transactions up to NZD$99,999.",
            "All rates listed are foreign units to one NZ Dollar (NZ$1).",
            "updated on business days only.", "Indicative Foreign Exchange Rates as at: " + stamp)):
        raise ValueError("Changed BNZ timestamp, units or payment terms")
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if len(tables) != 2 or page.count("<table") != 2:
        raise ValueError("Expected BNZ popular and full tables")
    result = {}
    skipped = set()
    for table, field, expected in zip(tables, ("heroRates", "rates"),
                                      (set("AUD USD GBP EUR JPY".split()), CODES)):
        rates = data[field]
        head, *rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
        outside_rows = re.sub(r"<tr>.*?</tr>", "", table, flags=re.S)
        if ([text(v) for v in re.findall(r"<th>(.*?)</th>", head, re.S)]
                != ["Country", "You receive intl payment", "You send intl payment"]
                or not isinstance(rates, list) or len(rates) != len(rows)
                or len(rows) != len(expected) or table.count("<tr") != len(rows) + 1
                or re.search(r"<(?:s|strike|del)\b|line-through", outside_rows + head, re.I)):
            raise ValueError("Changed rates columns or row count")
        seen = set()
        for markup, item in zip(rows, rates):
            code = item.get("currency") if isinstance(item, dict) else None
            if not isinstance(code, str) or code not in expected:
                # The verified code list identifies the missing row after this pass.
                continue
            if code in seen:
                raise ValueError("Duplicate BNZ currency")
            seen.add(code)
            try:
                record = payment_row(markup, item, code)
            except (ValueError, KeyError, TypeError):
                skipped.add(code)
                continue
            if code in result and result[code] != record:
                skipped.add(code)
            result[code] = record
        skipped.update(expected - seen)
    for code in skipped:
        result.pop(code, None)
    if not any(r["you_send"] and r["you_receive"] for r in result.values()):
        raise ValueError("No complete payment rates")
    return nz.isoformat(), age > 86400, sorted(result.values(), key=lambda r: r["code"])


def lookup(argv):
    parser = ArgumentParser(description="BNZ indicative international payment rates", allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--code", type=lambda s: plain(s).upper(), help="three-letter currency code")
    filters.add_argument("--country", type=plain, help="part of BNZ's country label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.country == "":
            raise InputError("Supply a country name")
        if args.code is not None and args.code not in CODES:
            raise InputError("Unknown currency. Omit --code for all listed codes")
        page = fetch_text(SOURCE_URL)
        page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        stamp, old, rows = parse(page, datetime.now(NZ))
        skipped = sorted(CODES - {r["code"] for r in rows})
        selected = [r for r in rows if (not args.code or r["code"] == args.code)
                    and (not args.country or args.country in plain(r["country"]))]
        if not selected:
            if skipped:
                raise ValueError("Unverified rates: " + ", ".join(skipped))
            raise InputError("Unknown country. Omit --country for all listed labels")
        meta.update(skipped=skipped, skipped_count=len(skipped), volume_thresholds_nzd=volume_thresholds(page))
        meta.update(latest_data=stamp, timezone="Pacific/Auckland", catalogue_total=len(CODES), older_than_24h=old,
                    partial=bool(skipped) or any(not r["you_send"] or not r["you_receive"] for r in selected), scope=NOTICE,
                    total=len(selected), returned=len(selected), paging_complete=not skipped)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        return error_envelope(6, f"Check BNZ rates: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | as at {meta['latest_data']} | {meta['total']} of {meta['catalogue_total']} currencies")
        print(NOTICE)
        if meta["skipped"]:
            print(f"Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if meta["volume_thresholds_nzd"]:
            print("BNZ volume thresholds (NZD), rates shown for first band only:",
                  " | ".join(meta["volume_thresholds_nzd"]))
        if meta["older_than_24h"]:
            print("Source time over 24 hours old. Current rate unknown.")
        for row in data["results"]:
            print(f"{row['code']} {row['country']} | You receive {row['you_receive'] or 'unknown'} "
                  f"| You send {row['you_send'] or 'unknown'}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
