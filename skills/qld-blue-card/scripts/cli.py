#!/usr/bin/env python3
"""Read Queensland Blue Card Services fees or published processing times."""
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

SOURCE_URL = "https://www.qld.gov.au/jobs/blue-card/applications/payment"
PUBLISHER = "Queensland Government, Blue Card Services"
LICENCE = "© The State of Queensland 2026, CC BY 4.0 unless otherwise stated"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


PROGRESS = "https://www.qld.gov.au/jobs/blue-card/applications/progress"
AEST = timezone(timedelta(hours=10))
TITLES = {"fees": "Pay for your blue card application", "times": "Processing times for blue card applications"}


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def date(text):
    return datetime.strptime(text, "%d %B %Y").date()


def match(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated source section")
    return hits[0]


def conditions(block):
    items = [clean(raw) for raw in re.findall(r"<li>(.*?)</li>", block, re.S)]
    if (not items or len(items) != block.count("<li") or len(items) != block.count("</li>")
            or any(not item or "\ufffd" in item for item in items)):
        raise ValueError("Incomplete conditions")
    return items


def fees(body, today, notices):
    table = match(r"<table\b[^>]*>(.*?)</table>", body)
    headings = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (headings != ["Type of application", "Fee"] or len(lines) < 2
            or len(lines) != table.count("<tr") or len(lines) != table.count("</tr>")):
        raise ValueError("Changed application fee table")
    start = date(match(r"Application fees current from ([^<]+)\.</p>", body))
    if start > today:
        raise ValueError("Fee schedule dated in the future")
    if (today - start).days >= 365:
        notices.append("Annual fee schedule at least a year old. Current fees unknown.")
    renewal = clean(match(r"<p>(Renewal fees .*?)</p>", body))
    if renewal != "Renewal fees are the same as new applications.":
        raise ValueError("Renewal terms changed")
    terms = conditions(match(r"You do not pay an application fee if you are:</p>\s*<ul>(.*?)</ul>", body))
    if not all(any(key in t.casefold() for t in terms) for key in ("volunteer", "student", "unpaid", "exemption")):
        raise ValueError("Missing no-fee conditions")
    rows, skipped = [], []
    for pos, line in enumerate(lines[1:], 1):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        if (len(cells) != 2 or line.count("<td") != 2 or not cells[0] or "\ufffd" in cells[0]
                or not re.fullmatch(r"\$\d+\.\d\d|No fee", cells[1])):
            skipped.append(dict(row=pos, application=cells[0] if cells else None))
            continue
        rows.append(dict(application=cells[0], fee=cells[1]))
    return rows, skipped, dict(currency="AUD", effective_from=start.isoformat(), renewal=renewal,
                               no_application_fee_conditions=terms)


def times(body):
    opening, rest = body.split("<h2>When your application may take longer</h2>")
    delays, assessment = rest.split("<h3>Risk assessments</h3>")
    risk, combined = assessment.split("<h3>Combined applications</h3>")
    rows, skipped = [], []

    def stage(name, section, pattern, list_pattern=None, required=(), suffix=""):
        try:
            texts = [clean(p) for p in re.findall(r"<p>(.*?)</p>", section, re.S)]
            if name == "delays":
                texts = [" ".join(texts[:2])]
            statement, = [text for text in texts if re.fullmatch(pattern, text) and "\ufffd" not in text]
            terms = conditions(match(list_pattern, section)) if list_pattern else []
            if required and (len(terms) != len(required)
                             or any(word not in term for word, term in zip(required, terms))):
                raise ValueError("Changed timeframe conditions")
        except ValueError:
            skipped.append(dict(stage=name))
            return
        rows.append(dict(stage=name, statement=statement + suffix, conditions=terms))

    stage("approval", opening,
          r"Most blue card or exemption card applications are approved within [1-9]\d* business days if:",
          r"days</strong> if:</p>\s*<ul>(.*?)</ul>", ("criminal history", "other concerning information"))
    stage("delivery", opening, r"After your application is approved, we will post your card\. "
          r"It can take up to [1-9]\d* days to arrive\.")
    stage("delays", delays, r"Some applications take longer than [1-9]\d* business days\. .*extra checks.*")
    stage("risk assessment", risk, r"Most risk assessments are completed within [1-9]\d* business days\.",
          r"Some take longer if:</p>\s*<ul>(.*?)</ul>", ("complex", "more information"), " Some take longer if:")
    stage("combined", combined, r"If you apply for both a blue card and disability worker screening at the same time:",
          r"<ol>(.*?)</ol>", ("first", "after"))
    return rows, skipped, {}


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=TITLES)
    parser.add_argument("--item", help="Substring of a fee table label")
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        if args.command == "times":
            url = PROGRESS
        if args.item is not None and (args.command != "fees" or not args.item.strip()):
            raise InputError("Use --item with nonblank text for fees only")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.qld.gov.au"}, timeout=15, max_bytes=600000)
        if "</html>" not in page or re.search(r"\brel\s*=\s*['\"]?next\b", page, re.I):
            raise ValueError("Incomplete or paginated page")
        body = match(r"<main\b[^>]*>(.*?)</main>", page)
        if clean(match(r"<h1\b[^>]*>(.*?)</h1>", body)) != TITLES[args.command]:
            raise ValueError("Wrong page")
        updated = date(match(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", body))
        today = datetime.now(AEST).date()
        if updated > today:
            raise ValueError("Future page update")
        notices = []
        if (today - updated).days > 365:
            notices.append("Page over a year old. Current details unknown.")
        if args.command == "fees":
            rows, skipped, details = fees(body, today, notices)
        else:
            rows, skipped, details = times(body)
            notices.append("Published timeframes only. Individual outcomes and dates unknown.")
        total = len(rows) + len(skipped)
        if args.item:
            rows = [r for r in rows if args.item.strip().casefold() in r["application"].casefold()]
        if not rows:
            if skipped:
                raise ValueError("No verifiable match in incomplete source")
            raise InputError("No matching fee. Omit --item to list the published labels.")
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(**details, timezone="Australia/Brisbane", notices=notices, total=total, returned=len(rows),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify Blue Card Services page: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, m["source_url"], LICENCE)
        print("Updated", m["latest_data"], "AEST. Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"])
        for notice in m["notices"]:
            print(notice)
        for skipped in m["skipped"]:
            print("Partial. Skipped", skipped)
        if "currency" in m:
            print("AUD from", m["effective_from"], m["renewal"])
            print("No application fee for", *m["no_application_fee_conditions"], sep="\n  ")
        for row in data["results"]:
            if "fee" in row:
                print(row["application"], row["fee"], sep=" | ")
            else:
                print(row["statement"], *row["conditions"], sep="\n  ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
