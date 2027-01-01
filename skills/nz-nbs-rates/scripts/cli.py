#!/usr/bin/env python3
"""Canonical Python CLI for nz-nbs-rates."""
from __future__ import annotations

import argparse
import html
import json
import unicodedata
import sys
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.nbs.co.nz/interest-rates-and-fees"
PUBLISHER = "Nelson Building Society"
LICENCE = "© NBS, all rights reserved"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HOME = "NBS Home Loan rates"
LVR = HOME + " for loan to value ratio (LVR) greater than {}% and less than {}%"
FIXED_AND_VARIABLE = ["6 months fixed", "1 year fixed", "2 year fixed", "Variable*"]
WITH_FLEXI = FIXED_AND_VARIABLE + ["NBS Flexi Loan variable interest rate*"]
GROUPS = {
    "home": {
        HOME: WITH_FLEXI,
        LVR.format(80, 85): FIXED_AND_VARIABLE,
        LVR.format(85, 90): FIXED_AND_VARIABLE,
    },
    "terms": {"Term Investment rates": ["30 days"] + [
        f"{n} months" for n in (3, 6, 9, 12, 15, 18, 24, 36)]},
    "savings": {f"NBS {name} rates": [f"NBS {name} - All credit balances"]
                for name in ("Call", "Target")},
    "business": {f"NBS {name} lending rates": WITH_FLEXI for name in ("Business", "Commercial")},
}


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def parse(page, kind, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page
            or re.search(r"""\bhref\s*=\s*['"]?(?:[^<>"'\s]*/)?page/\d+\b|"""
                         r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=\d""", page, re.I)):
        raise ValueError("Incomplete or paginated rates page")
    groups, seen, skipped = [], [], []
    names = {plain(name): name for name in GROUPS[kind]}
    for table in re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S):
        head = re.search(r"<thead>(.*?)</thead>", table, re.S)
        heading = text(head[1]) if head else ""
        name = names.get(plain(heading))
        if not name:
            if kind == "home" and plain(heading).startswith(plain(HOME)):
                raise ValueError("Unknown LVR band")
            continue
        seen.append(name)
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        footer, = re.findall(r"<tfoot>(.*?)</tfoot>", table, re.S)
        conditions = text(footer)
        date, = re.findall(r"(?:current as of|Published rate effective from) (\d{1,2} \w+ \d{4})\b", conditions)
        stamp = datetime.strptime(date, "%d %B %Y").date()
        if stamp > today or "subject to change" not in conditions:
            raise ValueError(f"Future date or incomplete conditions for {name}")
        extra = {}
        if kind in ("home", "business"):
            required = ("Minimum 20% equity required" if kind == "business" or name == HOME
                        else "not available for low equity loans")
            dates = re.findall(r"\* Effective rate for new clients from (\d+ \w+ \d{4})\. "
                               r"Effective rate for existing clients from (\d+ \w+ \d{4})\.", conditions)
            if required not in conditions or len(dates) != 1:
                raise ValueError("Missing lending conditions or variable rate dates")
            extra["variable_effective_from"] = {
                key: datetime.strptime(value, "%d %B %Y").date().isoformat()
                for key, value in zip(("new_clients", "existing_clients"), dates[0])
            }
        if kind == "terms" and ("compounding" not in conditions or "early withdrawal fee" not in conditions):
            raise ValueError("Missing term investment conditions")
        rates = []
        rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        expected = GROUPS[kind][name]
        if body.count("<tr") != len(rows) or len(rows) != len(expected):
            raise ValueError(f"Check rows for {name}")
        prefix = "from " if kind == "business" else ""
        labels = set()
        for row, wanted in zip(rows, expected):
            cells = [text(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
            label = cells[0] if len(cells) >= 2 else ""
            key = plain(label)
            if key and key in labels:
                raise ValueError(f"Duplicate rate label in {name}")
            labels.add(key)
            pair = len(cells) == 2 and len(re.findall(r"<t[dh]\b", row, re.I)) == 2
            rate = re.fullmatch(prefix + r"(\d{1,2}\.\d{2})% p\.a\.", cells[1]) if pair else None
            if key != plain(wanted) or not rate:
                skipped.append(dict(table=heading, name=label if pair and label else wanted,
                                    reason=f"Check label or rate for {wanted}"))
                continue
            item = {"label": label, "percent_pa": float(rate[1])}
            if prefix:
                item["qualifier"] = "from"
            rates.append(item)
        if rates:
            groups.append({"table": heading, "rates": rates, "conditions": conditions, **extra,
                           "source_date": stamp.isoformat(), "older_than_90_days": (today - stamp).days > 90})
    if seen != list(GROUPS[kind]) or not groups:
        raise ValueError(f"Missing, reordered or duplicate {kind} tables")
    return groups, skipped


def lookup(argv):
    parser = ArgumentParser(description="NBS published interest rates", allow_abbrev=False)
    parser.add_argument("kind", choices=GROUPS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=1_000_000,
                                           allowed_hosts={"www.nbs.co.nz"})
        if final.partition("#")[0].removesuffix("/") != SOURCE_URL.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        groups, skipped = parse(page, args.kind, datetime.now(NZ).date())
        meta.update(latest_data=max(g["source_date"] for g in groups), timezone="Pacific/Auckland",
                    total=len(GROUPS[args.kind]), returned=len(groups), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    rate_count=sum(len(g["rates"]) for g in groups), unit="percent per annum",
                    freshness_unknown=any(g["older_than_90_days"] for g in groups))
        return result_envelope(groups, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check NBS rates: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['rate_count']} rates across {meta['returned']} tables | NZ dates")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for group in data["results"]:
            print(group["table"], group["source_date"])
            if group["older_than_90_days"]:
                print("Source date over 90 days old. Current applicability unknown.")
            for row in group["rates"]:
                prefix = "from " if row.get("qualifier") == "from" else ""
                print(f"  {row['label']}  {prefix}{row['percent_pa']:.2f}% p.a.")
            print(group["conditions"])
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
