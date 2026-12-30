#!/usr/bin/env python3
"""Read the current Aqwest consumption, supply and fire service tables."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://aqwest.com.au/your-water/fees-and-charges"
OWNER = "Bunbury Water Corporation (Aqwest)"
TERMS = "https://aqwest.com.au/terms-of-use"
PERTH = timezone(timedelta(hours=8))
TABLES = {
    "consumption": ("Consumption charges", r"Consumption - (?:residential \((?:\d+-\d+|over \d+)KL\)|non-residential)"),
    "supply": ("Supply charges", r"Supply charge - (?:residential|vacant land|non-residential - \d+mm)"),
    "fire": ("Fire service supply charges", r"Supply charge - fire service - \d+mm"),
}
HEADER = "<thead><tr><th>Description</th><th>Charge - GST free</th></tr></thead>"
INACTIVE = re.compile(r"\bhidden\b|display\s*:\s*none|line-through|visibility\s*:\s*collapse|"
                      r"<(?:del|s|strike|template|noscript|script|style)\b|<!--", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def table_rows(key, block):
    title, label_pattern = TABLES[key]
    heading, body = block.split("<tbody>")
    content, end = body.split("</tbody>")
    require(heading.endswith(HEADER) and end.startswith("</table>"), "Changed GST header or table")
    rows = re.findall(r"<tr\b.*?</tr>", content, re.S)
    require("".join(rows) == content.strip() and len(rows) == content.count("<tr") and
            not re.search(r"rowspan|<!--|-->", content, re.I), "Unverified row boundaries")
    price = r"\$(?:\d{1,3}(?:,\d{3})*|\d+)\.\d\d" + (" per KL" if key == "consumption" else "")
    labels = Counter(re.findall(r"<tr\b[^>]*><td\b[^>]*>\s*([^<>]+?)\s*</td>", content))
    valid, skipped = [], []
    for pos, row in enumerate(rows, 1):
        pair = re.fullmatch(r"<tr><td>([^<>]+)</td><td>([^<>]+)</td></tr>", row)
        if pair:
            label, amount = (v.strip() for v in pair.groups())
            if labels[label] == 1 and re.fullmatch(label_pattern, label) and re.fullmatch(price, amount):
                valid.append(dict(table=title, description=label, charge=amount, tax="GST free"))
                continue
        skipped.append(f"{title} row {pos}")
    return valid, skipped


def check_bands(results):
    """Check that the integer KL labels cover zero through the open-ended tier."""
    intervals, invalid, warnings = [], set(), []
    for row in results:
        label = row["description"]
        if not label.startswith("Consumption - residential"):
            continue
        limits = [int(n) for n in re.findall(r"\d+", label)]
        start, end = (limits[0] + 1, float("inf")) if "over" in label else limits
        if start > end:
            invalid.add(label)
            warnings.append("Reversed range: " + label)
        else:
            intervals.append((start, end, label))
    last, previous = -1, None
    for start, end, label in sorted(intervals):
        if start > last + 1:
            warnings.append(f"Unverified residential coverage from {last + 1} to {start - 1} KL")
        if start <= last:
            invalid.update((previous, label))
            warnings.append(f"Overlapping bands: {previous} and {label}")
        if end > last:
            last, previous = end, label
    if last != float("inf"):
        warnings.append("Missing open-ended residential band")
    return invalid, warnings


def parse(page, now):
    # The site repeats data in scripts after the rendered article.
    require(page.rstrip().endswith("</html>") and page.count("<main ") == 1 and
            not re.search(r"""rel\s*=\s*['"]?next""", page, re.I), "Incomplete or paged fee schedule")
    prefix, main = page.split('<main id="main"')
    body = prefix.split("<body", 1)[1] if "<body" in prefix else ""
    body = re.sub(r"<!--/?\$\??-->|<template id=\"B:\d+\"></template>", "", body)
    body = body.replace('<div hidden=""></div>', "")
    require(not INACTIVE.search(unescape(prefix.split("<head", 1)[0])) and
            prefix.count("<!--") == prefix.count("-->"), "Unverified document")
    require(body and "Fees and charges</h1>" in body and not INACTIVE.search(unescape(body)),
            "Unverified fees page")
    article, _ = main.split("</article>", 1)
    year = now.year - (now.month < 7)
    period = f"{year}/{year + 1}"
    sections = article.split("<h2>")
    require(len(sections) >= 6 and sections[5].startswith("New water service connection</h2>") and
            sections[1].startswith(f"Aqwest Fees and Charges {period}</h2>") and
            article.count("Aqwest Fees and Charges") == 1, "Missing or out-of-period Aqwest fees")
    require(not INACTIVE.search(unescape("".join(sections[:2]))), "Inactive fee schedule")
    results, skipped, empty = [], [], []
    for i, (key, (title, _)) in enumerate(TABLES.items(), 2):
        section = sections[i]
        name, block = section.split("</h2>")
        require(name.strip() == title and len(re.findall(r"<h2>" + title + r"\s*</h2>", article, re.I)) == 1 and
                block.count("<table") == block.count("</table>") == 1, "Changed table coverage")
        outside = re.sub(r"<tbody>.*?</tbody>", "", block, flags=re.S)
        require(not INACTIVE.search(unescape(outside)) and
                re.sub(r"<[^>]+>", "", outside).strip() == "DescriptionCharge - GST free",
                "Changed or inactive table")
        good, bad = table_rows(key, block)
        if not good and not bad:
            empty.append(title)
        results.extend(good)
        skipped.extend(bad)
    invalid, warnings = check_bands(results)
    skipped.extend(sorted(invalid))
    results = [r for r in results if r["description"] not in invalid]
    require(results, "No verified fees")
    return results, dict(latest_data=period, timezone="AWST (UTC+8)", currency="AUD",
                         total=len(results) + len(skipped), verified=len(results), skipped=skipped,
                         partial=bool(skipped or warnings or empty), band_warnings=warnings,
                         paging_complete=True, empty_tables=empty, terms=TERMS)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--charge", choices=TABLES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"aqwest.com.au"}, timeout=18)
        if final.removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected redirect, cannot verify requested data")
        page = raw.decode("utf-8")
        rows, detail = parse(page, datetime.now(PERTH))
        selected = [r for r in rows if not args.charge or r["table"] == TABLES[args.charge][0]]
        require(selected, "No verified fees in selected table")
        meta = provenance(URL, OWNER, licence="Copyright Aqwest. Commercial reuse restricted.")
        meta.update(detail, returned=len(selected))
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Aqwest charges ({exc})", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["licence"], m["terms"])
        print(m["returned"], "of", m["total"], "consumption, supply and fire service rows, AUD")
        if m["partial"]:
            print("Partial. Unknown charges:", *m["empty_tables"], *m["skipped"], *m["band_warnings"])
        for row in data["results"]:
            print(row["table"], row["description"], row["charge"], row["tax"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
