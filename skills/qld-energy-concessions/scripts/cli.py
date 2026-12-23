#!/usr/bin/env python3
"""Look up Queensland residential park and multi-unit daily rebates or emergency energy assistance."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions"
PUBLISHER = "Queensland Government"
LICENCE = "© The State of Queensland 2026, CC BY 4.0 unless otherwise stated"
PAGES = {
    "daily": ("residential-homes-rebates",
              "Electricity and reticulated natural gas rebates for residential home parks and multi-unit residential premises"),
    "emergency": ("home-energy-emergency-assistance-scheme", "Home Energy Emergency Assistance Scheme"),
}
FUELS = ("Electricity Rebate", "Reticulated Natural Gas Rebate")
AEST = timezone(timedelta(hours=10))
NOTE = ("AUD. Queensland local dates (AEST, UTC+10). Page update only, effective dates unknown. "
        "Selected published conditions. Individual eligibility and payments unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def split_once(text, marker):
    if text.count(marker) != 1:
        raise ValueError("Missing or repeated concession section")
    return text.split(marker)


def conditions(fragment, required):
    if re.search(r"<(?!/?(?:p|a|div|ul|li|h[234]|strong)\b)|\bhidden\b|\bstyle\s*=", fragment, re.I):
        raise ValueError("Unverified conditions markup")
    pieces = re.findall(r"<(p|li|h[234])\b[^>]*>(.*?)</\1>", fragment, re.S)
    values = [clean(body) for _, body in pieces]
    joined = " ".join(values)
    if (len(pieces) != len(re.findall(r"<(?:p|li|h[234])\b", fragment)) or not all(values)
            or "\ufffd" in joined or not all(t in joined for t in required)):
        raise ValueError("Incomplete published conditions")
    return values


def daily_rows(raw):
    paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", raw, re.S)
    if re.sub(r"<p\b[^>]*>.*?</p>", "", raw, flags=re.S).strip():
        raise ValueError("Unverified daily rate markup")
    # A missing paragraph must not shift one fuel's price to the other.
    # Keep orphans as single unreadable entries for the partial report.
    parts = []
    for paragraph in paragraphs:
        if (parts and re.fullmatch(r"<p><strong>[^<]+</strong></p>", parts[-1])
                and "<strong>" not in paragraph):
            parts[-1] += paragraph
        else:
            parts.append(paragraph)
    pattern = (r"<p><strong>([^<]+)</strong></p><p>(The daily amount to be applied is "
               r"\$\d+\.\d{4} \(exclusive of GST\) and \$\d+\.\d{4} \(inclusive of GST\)\.)</p>")
    rows, skipped = [], []
    for pos, part in enumerate(parts, 1):
        m = re.fullmatch(pattern, " ".join(html.unescape(part).split()))
        if m and m[1] in FUELS:
            rows.append(dict(rebate=m[1], amount=m[2], position=pos))
        else:
            skipped.append(dict(position=pos, reason="unverified rebate label or rate"))
    for fuel in FUELS:
        hits = [r for r in rows if r["rebate"] == fuel]
        if len(hits) > 1:
            rows = [r for r in rows if r["rebate"] != fuel]
            skipped.extend(dict(position=r["position"], reason="duplicate " + fuel) for r in hits)
    if not rows:
        raise ValueError("No verifiable rebate rates")
    missing = [k for k in FUELS if not any(r["rebate"] == k for r in rows)]
    return rows, skipped, missing


def parse(section, page, meta):
    if page.count("</html>") != 1 or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated page")
    title = PAGES[section][1]
    content, = re.findall(re.escape("<h1>" + title + "</h1>") + "(.*?)</main>", page, re.S)
    stamp, = re.findall(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", content)
    updated = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    age = (datetime.now(AEST).date() - updated).days
    if age < 0:
        raise ValueError("Future page update")
    warnings = ["Page over a year old. Current rates and conditions unknown."] if age > 365 else []
    meta.update(latest_data=updated.isoformat(), title=title, scope=NOTE, warnings=warnings)
    if section == "daily":
        lead, rest = split_once(content, "<p>Information for:</p>")
        _, rest = split_once(rest, "<h3>Rebate amounts</h3>")
        rates, rest = split_once(rest, "<p><strong>How to calculate the rebate</strong></p>")
        _, rest = split_once(rest, "<h3>Conditions</h3>")
        terms, _ = split_once(rest, "<h3>Disagreements between residents and proprietors/owners</h3>")
        rules = conditions(lead + terms, ["proprietor/owner", "metered consumption", "Queensland Seniors Card",
                           "Electricity Rebate only", "LPG", "principal place of residence", "amount billed",
                           "Information for residents", "inclusively of GST"])
        rows, skipped, missing = daily_rows(rates)
    else:
        body, _ = split_once(content, "<h2>How to apply</h2>")
        intro, terms = split_once(body, "<h2>Eligibility</h2>")
        lead, amount = split_once(intro, "<li>pays up to ")
        value = re.fullmatch(r"(\$[1-9][0-9]{0,2}(?:,[0-9]{3})* once every [1-9]\d* years\.)</li></ul>", amount.strip())
        if not value:
            raise ValueError("Unverified emergency cap or frequency")
        rules = conditions(lead + "</ul>" + terms, ["reticulated natural gas", "past 12 months", "one-off",
                           "outstanding bill", "concession card", "maximum income rate", "payment plan",
                           "must also", "essential items", "Reasons for ineligibility", "Unexpected expenses"])
        rows = [dict(rebate=title, amount="pays up to " + value[1], position=1)]
        skipped, missing = [], []
    meta.update(conditions=rules, total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), missing=missing, partial=bool(skipped or missing))
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        url = SOURCE_URL + "/" + PAGES[args.section][0]
        meta["source_url"] = url
        page = nzfetch.fetch_text(url, allowed_hosts={"www.qld.gov.au"}, timeout=25, max_bytes=800000)
        return parse(args.section, page, provenance(url, PUBLISHER, licence=LICENCE))
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify energy concessions: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(PUBLISHER, LICENCE, m["source_url"])
        print(m["title"], "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries on one page.", NOTE)
        for warning in m["warnings"]:
            print(warning)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "Missing", m["missing"])
        for row in data["results"]:
            print(row["rebate"], "—", row["amount"])
        for line in m["conditions"]:
            print("-", line)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
