#!/usr/bin/env python3
"""Read the casual parking tariff and payment conditions at Invercargill Airport."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "invercargillairport.co.nz"
TARIFF = "https://invercargillairport.co.nz/new-parking-charges/"
GUIDE = "https://invercargillairport.co.nz/parking-guidelines/"
OWNER = "Invercargill Airport"
ZONE = "Pacific/Auckland"
# Match by wording, never by row position. The guidelines spell 4hrs as 4hsr.
GUIDE_LABELS = {
    "0-30": "0-30 minutes", "30-45": "Up to 45 minutes", "45-60": "Up to 60 minutes",
    "1hr – 2hr": "1hr to 2hrs", "2hr – 4hr": "2hrs to 4hrs",
    "4-24 hrs": "4hsr to 24hrs", "Additional day": "Additional Day", "One week": None,
}
HIDDEN = re.compile(r"<(?:template|del|strike|s|noscript)\b|\bhidden\b|display\s*:\s*none|"
                    r"line-through|visibility\s*:\s*collapse|\b(?:col|row)span\b", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def duration_key(label):
    # Keep every range separator and sign, including leading and doubled ones.
    return "-".join(plain(part) for part in re.split("[-‐‑‒–—―−]", label))


DURATIONS = {duration_key(label): label for label in GUIDE_LABELS}


def guide_label(line):
    # Compare labels only. Never normalise away punctuation in a price.
    label, _, _ = line.rpartition(" ")
    return duration_key(label.rstrip(":"))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(source):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", source)).split())


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def widget(page, url, title, marker, now):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(f'<link rel="canonical" href="{url}"' in page and "</html>" in page,
            "wrong or incomplete page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo and modified <= now, "missing or future page timestamp")
    titles = {clean(s) for s in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)}
    require(titles == {title}, "unverified page heading")
    blocks = re.findall(r'<div\b[^>]*data-widget_type="text-editor.default"[^>]*>.*?</div>', page, re.S)
    block, = [b for b in blocks if marker in b]
    require("\ufffd" not in block, "unreadable text")
    return block, stamp


def guidelines(page, now):
    block, stamp = widget(page, GUIDE, "Parking Guidelines", "PARKING FEES", now)
    fees, terms = block.split("Parking Terms and Conditions")
    # Keep whole list items, including any nested paragraphs, out of the price rows.
    item = r"<li\b[^>]*>.*?</li>"
    items = re.findall(item, fees, re.S)
    require(len(items) == fees.count("<li") and not any(HIDDEN.search(i) for i in items),
            "hidden or withdrawn parking rules")
    rules = [clean(i) for i in items]
    prices_only = re.sub(item, "", fees, flags=re.S)
    paragraph = r"<p\b[^>]*>.*?</p>"
    outside = re.sub(paragraph, "", prices_only, flags=re.S)
    require(not HIDDEN.search(outside), "hidden or withdrawn parking guidelines")
    parts = [p for p in re.findall(paragraph, prices_only, re.S) if clean(p)]
    require([clean(p) for p in parts[:2]] == ["PARKING FEES", "Short Term Charges:"]
            and not any(HIDDEN.search(p) for p in parts[:2]), "changed fee headings")
    # A withdrawn price cannot corroborate the tariff. Keep independent bands.
    checks = [clean(p) for p in parts[2:] if not HIDDEN.search(p)]
    require(any("Credit/Debit" in r and "No Cash payments" in r for r in rules)
            and any(re.search(r"exit the carpark within [1-9][0-9]* minutes of paying", r) for r in rules)
            and any("No refunds" in r and "exited" in r for r in rules), "missing payment or exit rules")
    entries = re.findall(item, terms, re.S)
    if HIDDEN.search(re.sub(item, "", terms, flags=re.S)):
        entries = []
    for entry in entries:
        if HIDDEN.search(entry):
            continue
        rule = clean(entry)
        if plain(rule).startswith(("maximum stay ", "any vehicle parked in the designated mobility ",
                                   "commercial use of the car park ", "vehicles must have a current warrant ")):
            rules.append(rule)
    return checks, rules, stamp


def prices(page, now, checks):
    year, = set(re.findall(r"Parking Charges for ([0-9]{4}/[0-9]{4})", page))
    block, stamp = widget(page, TARIFF, "Parking Charges for " + year, "Tariff Configuration", now)
    date, = re.findall(r"<h2>Invercargill Airport Tariff Configuration as at ([^<]+)</h2>", block)
    start = datetime.strptime(date, "%d %B %Y").date()
    require(year == f"{start.year}/{start.year+1}" and start <= now.date(),
            "unverified tariff year or future schedule")
    require("<h3>Casual Tariff</h3>" in block and block.count("<table") == 1, "changed tariff table")
    table, = re.findall(r"<table\b.*?</table>", block, re.S)
    chunks = re.findall(r"<tr\b.*?</tr>", table, re.S)
    outside = re.sub(r"<tr\b.*?</tr>", "", block, flags=re.S)
    require(chunks and len(chunks) == block.count("<tr") and not HIDDEN.search(outside)
            and "$" not in outside, "incomplete, hidden or additional rates")
    refund, = [clean(t) for t in re.findall(r"<p\b[^>]*>(.*?)</p>", outside, re.S) if "refund" in t]
    require("do not honour refunds for completed transactions" in refund, "changed refund policy")
    cells = [[clean(td) for td in re.findall(r"<td\b[^>]*>(.*?)</td>", c, re.S)] for c in chunks]
    counts = Counter(duration_key(pair[0]) for pair in cells if pair)
    rows = []
    skipped = [f"missing {label}" for key, label in DURATIONS.items() if key not in counts]
    for i, (chunk, values) in enumerate(zip(chunks, cells), 1):
        label = values[0] if values else f"row {i}"
        try:
            require(not HIDDEN.search(chunk) and len(values) == chunk.count("<td") == 2
                    and clean(chunk) == " ".join(values), "hidden or changed cells")
            key = duration_key(label)
            require(key in DURATIONS and counts[key] == 1, "unexpected or repeated duration")
            amount = values[1].replace("$ ", "$")
            require(amount == "FREE" or re.fullmatch(r"\$[0-9]+\.[0-9]{2}", amount), "bad amount")
            duration = DURATIONS[key]
            prefix = GUIDE_LABELS[duration]
            wording = None
            if prefix:
                matches = [line for line in checks if guide_label(line) == duration_key(prefix)]
                require(len(matches) == 1, "cannot match guideline")
                wording = matches[0]
                require(wording.rsplit(" ", 1)[-1].upper() == amount, "guideline price differs")
            rows.append(dict(tariff_label=label, duration=label + " minutes" if duration[0].isdigit()
                             and "hr" not in duration else label, amount=amount, guideline=wording))
        except ValueError as exc:
            skipped.append(f"{label} ({exc})")
    for line in checks:
        if not any(p and guide_label(line) == duration_key(p) for p in GUIDE_LABELS.values()):
            skipped.append(f"unmatched guideline {line}")
    require(rows, f"no readable fees. {skipped}")
    return rows, skipped, len(chunks), year, start.isoformat(), stamp, refund


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = GUIDE
    try:
        parser.parse_args(argv)
        now = datetime.now(NZ)
        checks, rules, guide_modified = guidelines(fetch(url), now)
        url = TARIFF
        rows, skipped, total, year, date, modified, refund = prices(fetch(url), now, checks)
        meta = provenance(TARIFF, OWNER, latest_data=date)
        meta.update(tariff_year=year, modified=modified, guidelines_url=GUIDE, guidelines_modified=guide_modified,
                    timezone=ZONE, currency="NZD", refund=refund, rules=rules, total=total, returned=len(rows),
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                    note="Casual parking. Boundaries as published. No rounding, stay calculation or availability.")
        if (now.date().isoformat() >= str(int(year[:4]) + 1) + date[4:]
                or any((now - datetime.fromisoformat(s.replace("Z", "+00:00"))).days > 400
                       for s in (modified, guide_modified))):
            meta["note"] += " Stale parking information. Current charges unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        code, message = 6, f"Cannot verify parking charges. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, TARIFF, "modified", m["modified"], "retrieved", m["retrieved_at"])
        print(GUIDE, "modified", m["guidelines_modified"])
        print("NZD", m["tariff_year"], "as at", m["latest_data"], ZONE, m["note"])
        print(m["returned"], "of", m["total"], "rows. Paging complete.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["duration"], row["amount"], "| guideline", row["guideline"] or "not listed")
        print(m["refund"], *m["rules"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
