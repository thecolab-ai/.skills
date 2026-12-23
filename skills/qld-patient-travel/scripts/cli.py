#!/usr/bin/env python3
"""Look up Queensland Patient Travel Subsidy Scheme rates and exclusions."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.qld.gov.au/health/services/travel/subsidies/ptss-subsidies"
PUBLISHER = "Queensland Government"
LICENCE = "© The State of Queensland 2026, CC BY 4.0 unless otherwise stated"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
HEADERS = {"travel": "Mode of transport", "accommodation": "Type of accommodation"}
NOTE = ("Published PTSS rates for approved assistance only. The page gives no rate effective date. "
        "Individual eligibility, approved costs and payments are unknown.")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


class SharedMarkup(HTMLParser):
    """Check shared terms and table containers before removing markup."""

    def handle_starttag(self, tag, attrs):
        fields = {k: (v or "").casefold() for k, v in attrs}
        classes = fields.get("class", "").split()
        # Queensland uses revealable accordion panels for both live tables.
        panel = (tag == "div" and "accordion-collapse" in classes
                 and fields.get("hidden") == "until-found")
        style = re.sub(r"\s+", "", fields.get("style", ""))
        if (tag in {"del", "s", "strike", "template"} or ("hidden" in fields and not panel)
                or fields.get("aria-hidden") == "true" or {"hidden", "d-none"}.intersection(classes)
                or any(word in style for word in ("display:none", "visibility:hidden", "line-through"))):
            raise ValueError("Hidden or withdrawn subsidy table or conditions")


def conditions(section, body):
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]

    def paragraph(prefix, *required):
        value, = [p for p in paragraphs if p.startswith(prefix)]
        if "\ufffd" in value or any(term not in value for term in required):
            raise ValueError(f"Unverified {section} terms")
        return value

    if section == "travel":
        block, = re.findall(r"<h3>What is not covered\?</h3>\s*<ul>(.*?)</ul>", body, re.S)
        exclusions = [clean(t) for t in re.findall(r"<li>(.*?)</li>", block, re.S)]
        if (len(exclusions) != block.count("<li") or not all(exclusions) or "\ufffd" in html.unescape(block)
                or any(word not in " ".join(exclusions) for word in ("mode", "GST", "terminals", "parking", "escort"))):
            raise ValueError("Incomplete travel exclusions")
        terminal = paragraph("If the patient is required to travel more than", "transport terminal")
        distance, = re.findall(r"more than (\d+) kilometres", terminal)
        if f"fewer than {distance}km " not in " ".join(exclusions):
            raise ValueError("Conflicting transport terminal thresholds")
        return dict(approval=paragraph("The mode of transport is approved", "hospital", "PTSS guideline"),
                    terminal=terminal, boundary=f"Exactly {distance} km is unspecified on this page.",
                    facility_booking=paragraph("If the local hospital or health facility books travel",
                                               "will not receive"), exclusions=exclusions)
    return dict(duration=paragraph("The PTSS accommodation subsidy provides", "medically required").split(". ")[0] + ".",
                inpatient=paragraph("Any time the patient stays", "inpatient", "Approved escorts"),
                private=paragraph("Patients may be eligible for the PTSS private", "family or friends"),
                gst=paragraph("If patients book their own commercial", "GST"),
                facility_booking=paragraph("If the local hospital or health facility books accommodation",
                                           "will not receive", "additional costs"))


def rates(section, body):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    heads = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if (heads != [HEADERS[section], "Subsidy amount"] or len(lines) < 2
            or len(lines) != table.count("<tr") or len(lines) != table.count("</tr>")):
        raise ValueError("Unexpected rate table layout")
    rows, skipped = [], []
    for pos, line in enumerate(lines[1:], 1):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        label = cells[0] if cells else ""
        amount = cells[1] if len(cells) == 2 else ""
        valid = False
        if section == "travel":
            if label.startswith("Commercial"):
                valid = "lowest available discount fare" in amount
            elif label.startswith("Private motor vehicle"):
                valid = (re.match(r"A rate of \$\d+\.\d\d per km,", amount)
                         and all(t in amount for t in ("toll-free", "closest public hospital", "nearest available")))
        elif label in ("Private accommodation", "Commercial accommodation"):
            prefix = "Up to " if label.startswith("Commercial") else ""
            valid = re.fullmatch(prefix + r"\$\d+(?:\.\d\d)? per night", amount)
        # Only the published plain cells are verifiable. Nested markup can
        # strike out a price, hide it, or add footnote digits to it.
        plain = re.fullmatch(r'<tr>\s*(?:<td(?:\s+headers="[^"]*")?>[^<]*</td>\s*){2}</tr>', line)
        if not valid or not plain or "\ufffd" in label + amount:
            skipped.append(dict(section=section, row=pos, item=label or None))
            continue
        rows.append(dict(section=section, item=label, subsidy_amount=amount))
    return rows, skipped


def parse(page, selected):
    if "</html>" not in page or re.search(r"\brel\s*=\s*['\"]?next\b", page, re.I):
        raise ValueError("Incomplete or paginated source")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    content, = re.findall(r"<h1>PTSS subsidies</h1>(.*?)</main>", page, re.S)
    stamp, = re.findall(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", content)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    age = (datetime.now(AEST).date() - updated).days
    if age < 0:
        raise ValueError("Future page update")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", content, flags=re.S)
    scope, = re.findall(r"<p>(The PTSS is not intended [^<]+)</p>", parts[0])
    rows, skipped, terms = [], [], {}
    for key in HEADERS:
        if selected and selected != key:
            continue
        body, = [b for h, b in zip(parts[1::2], parts[2::2]) if clean(h) == key.title() + " subsidy"]
        # rates() already withholds individual marked-up rows. A withdrawal
        # outside these rows can affect every rate in the selected table.
        shared = re.sub(r"<tr\b[^>]*>\s*<td\b.*?</tr>", "", body, flags=re.S)
        guard = SharedMarkup()
        guard.feed(shared)
        guard.close()
        terms[key] = conditions(key, body)
        entries, gaps = rates(key, body)
        rows.extend(entries)
        skipped.extend(gaps)
    if not rows:
        raise ValueError("No verifiable rates in requested tables")
    warning = NOTE + (" Page over a year old. Current rates unconfirmed." if age > 365 else "")
    m = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
    m.update(currency="AUD", timezone="Australia/Brisbane", scope=clean(scope), warning=warning, conditions=terms,
             returned=len(rows), total=len(rows) + len(skipped), paging_complete=True, partial=bool(skipped),
             skipped_count=len(skipped), skipped=skipped)
    return result_envelope(rows, m)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", nargs="?", choices=HEADERS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.qld.gov.au"}, timeout=15, max_bytes=600000)
        return parse(page, args.section)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify PTSS rates and conditions: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, SOURCE_URL, LICENCE)
        print("Updated", m["latest_data"], "AEST. Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "rate rows, AUD")
        print(m["scope"], m["warning"])
        for skipped in m["skipped"]:
            print("Partial. Skipped", skipped)
        for key, details in m["conditions"].items():
            print(key.title())
            for row in data["results"]:
                if row["section"] == key:
                    print(row["item"], row["subsidy_amount"], sep=" | ")
            for name, value in details.items():
                if name == "exclusions":
                    print("What is not covered?", *value, sep="\n  ")
                else:
                    print(value)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
