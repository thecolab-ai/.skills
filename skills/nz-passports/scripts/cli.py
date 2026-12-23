#!/usr/bin/env python3
"""Read public New Zealand passport timeframes, fees and courier charges."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Department of Internal Affairs"
RIGHTS = "Crown copyright. Personal or in-house use only without permission."
BASE = "https://www.passports.govt.nz/passport-costs"
URLS = {"times": BASE + "/passport-timeframes", "fees": BASE, "courier": BASE + "/passport-courier-costs"}
TITLES = {"times": "Passport timeframes", "fees": "Passport costs", "courier": "Passport courier costs"}
CHANNELS = {"Online applications": "NZD", "Paper applications processed in NZ": "NZD",
            "After-hours call out service in NZ": "NZD", "Paper applications processed in Australia": "AUD",
            "After-hours call out service in Australia": "AUD", "Paper applications processed in the UK": "GBP",
            "After-hours call out service in the UK": "GBP"}
HEADERS = ["Delivery zone", "If you apply in New Zealand or online", "If you apply in Australia",
           "If you apply in the United Kingdom"]
PRICE = r"(?:NZD\$|AUD\$|GBP£)\d{1,3}(?:,\d{3})?\.\d{2}"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def times(body):
    standard, = re.findall(r"<h2>Passports with standard processing</h2>\s*<p>(.*?)</p>", body, re.S)
    urgent, = re.findall(r"<h2>Passports with urgent processing</h2>\s*<p>(.*?)</p>", body, re.S)
    paragraphs = [clean(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)]
    weekly, = [p for p in paragraphs if p.startswith("Last week ")]
    definition, = [p for p in paragraphs if "working day" in p and "Monday to Friday" in p]
    factors, = re.findall(r"<h2>Other factors that can impact passport timeframes:</h2>\s*<ul>(.*?)</ul>", body, re.S)
    delays = [clean(item) for item in re.findall(r"<li>(.*?)</li>", factors, re.S)]
    stat = re.fullmatch(r"Last week (\d+(?:\.\d+)?)% of passports were issued within [1-9]\d* working days\.", weekly)
    if (not stat or float(stat[1]) > 100 or "working days" not in standard or "delivery" not in standard
            or not all(re.search(r"[1-9]\d* working days", p) for p in (standard, urgent))
            or "aim" not in urgent or "public holidays" not in definition
            or len(delays) < 2 or not all(delays)):
        raise ValueError("Missing or changed processing data")
    return [{"measure": "standard", "text": clean(standard)},
            {"measure": "last week", "text": weekly},
            {"measure": "urgent", "text": clean(urgent)}], [definition, *delays]


def fees(body):
    sections = body.split('class="accordion__heading-button">')[1:]
    if len(sections) != len(CHANNELS):
        raise ValueError("Missing or new fee section")
    rows = []
    for section, (name, currency) in zip(sections, CHANNELS.items()):
        title, _, rest = section.partition("</button>")
        panel, = re.findall(r'<div class="accordion-content">(.*?)</div>', rest, re.S)
        if clean(title) != name:
            raise ValueError("Changed application channel")
        after = name.startswith("After-hours")
        services = ["Cost"] if after else ["Standard passport", "Urgent passport"]
        groups = re.findall(r"<h4>([^<]+)</h4>\s*<ul>(.*?)</ul>", panel, re.S)
        if [k for k, _ in groups] != services or panel.count("<li") != len(groups) * 2:
            raise ValueError("Changed fee groups")
        notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", panel, re.S) if "<a " not in p]
        if (not notes or (after and ("weekday" not in notes[0] or "weekend" not in notes[0]))
                or (not after and "courier delivery" not in " ".join(notes))
                or (name == "Online applications" and "GST" not in " ".join(notes))):
            raise ValueError("Missing fee conditions")
        for service, group in groups:
            adult, child = [clean(item) for item in re.findall(r"<li>(.*?)</li>", group, re.S)]
            for label, amount in (("Adult", adult), ("Child", child)):
                if (not re.fullmatch(label + r"(?: passport:)? " + PRICE + r"(?: \(GST inclusive\))?", amount)
                        or currency not in amount):
                    raise ValueError("Unexpected fee label, currency or amount")
            rows.append(dict(channel=name, service="After-hours" if after else service,
                             adult=adult, child=child, conditions=notes))
    return rows, []


def courier(body):
    before, table, after = re.split(r"<table\b[^>]*>|</table>", body)
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", before + after, re.S)]
    if not all(word in " ".join(notes) for word in ("online", "paper", "urgent", "standard", "price changes")):
        raise ValueError("Missing courier conditions")
    header, *parts = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if ([clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)] != HEADERS
            or len(parts) != 9 or table.count("<tr") != 10):
        raise ValueError("Changed delivery zones or columns")
    rows = []
    for part in parts:
        zone, nz, au, uk = [clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", part, re.S)]
        for cell, currency in zip((nz, au, uk), ("NZD", "AUD", "GBP")):
            if re.fullmatch(PRICE, cell) and cell.startswith(currency):
                continue
            if currency == "NZD" or cell not in {
                    "Apply online or in New Zealand", "Apply online or in Australia",
                    "Apply online or in New Zealand or Australia", "Lodge your application online or in NZ",
                    "Lodge your application in the UK"}:
                raise ValueError("Changed delivery charge or alternative")
        rows.append(dict(zone=zone, nz_or_online=nz, australia=au, uk=uk))
    if len({r["zone"] for r in rows if r["zone"]}) != len(rows):
        raise ValueError("Missing or duplicate delivery zone")
    return rows, notes


def parse(page, topic, today):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page, re.I)
            or re.findall(r"<h1>(.*?)</h1>", page, re.S) != [TITLES[topic]]):
        raise ValueError("Expected one complete passport page")
    stamp, = re.findall(r'Page last updated: <time datetime="([^"]+)">', page)
    age = (today - date.fromisoformat(stamp)).days
    if age < 0 or (topic == "times" and age > 14):
        raise ValueError(f"Stale weekly figure or future date ({stamp})")
    notices = [clean(s) for s in re.findall(r'<h2 class="sr-only">Notice</h2>(.*?)</div>', page, re.S)]
    if page.count('class="banner-link"') != len(notices) or not all(notices):
        raise ValueError("Notice structure changed")
    body, = re.findall(r"<!-- Asset Contents Start -->(.*?)<!-- Asset Contents End -->", page, re.S)
    rows, notes = {"times": times, "fees": fees, "courier": courier}[topic](body)
    meta = provenance(URLS[topic], OWNER, licence=RIGHTS, latest_data=stamp)
    meta.update(total=len(rows), paging_complete=True, notices=notices, conditions=notes,
                note=("Page date only. Exact reporting week unspecified. No guaranteed processing or delivery date."
                      if topic == "times" else "Page date only. Current fees unconfirmed. Keep application and delivery costs separate."))
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.passports.govt.nz"}, timeout=12, max_bytes=500_000)
        result = parse(page, args.topic, datetime.now(NZ).date())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Passport information unknown: {exc}", provenance(url, OWNER, licence=RIGHTS),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(url, result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {meta['total']} rows | Updated {meta['latest_data']} | {meta['note']}")
        for note in meta["notices"] + meta["conditions"]:
            print(note)
        if args.topic == "courier":
            print(" | ".join(HEADERS))
        for row in result["results"]:
            print(" | ".join(" ".join(v) if isinstance(v, list) else v for v in row.values()))
        print(f"{url} | Retrieved {meta['retrieved_at']} | {RIGHTS}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
