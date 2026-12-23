#!/usr/bin/env python3
"""Read DOC category fee guides for huts or campsites."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Department of Conservation (NZ)"
LICENCE = "Crown copyright. CC BY 4.0 with exceptions."
BASE = "https://www.doc.govt.nz/parks-and-recreation/places-to-stay/"
INDEX = "https://www.doc.govt.nz/sitemap.xml"
PAGES = {"campsite": BASE + "stay-at-a-campsite/facilities-and-fees/",
         "hut": BASE + "stay-in-a-hut/hut-categories/"}
GROUPS = {
    "hut": ["Great Walks huts", "Individually priced huts", "Serviced huts", "Standard huts",
            "Basic huts/bivvies", "Club huts"],
    "campsite": ["Serviced campsites", "Standard campsites", "Basic campsites",
                 "Backcountry campsites", "Great Walk campsites"],
}
MONEY = r"[1-9]\d*(?:\.\d{2})?"
RATE = rf"(?:free|\${MONEY}(?:(?: to \$|[-–]){MONEY})? per night)"
STRUCK = re.compile(r"<(?:del|s|strike)\b|line-through", re.I)
LABELS = ("Adult", "Child", "Infant")
SCOPE = ("General category fees only. Prices for specific places and effective dates unknown. "
         "Page edit from DOC sitemap. No availability or right to camp implied.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def require(ok):
    if not ok:
        raise ValueError("Missing or changed DOC fee information")


def clean(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", markup)).split())


def single(pattern, markup):
    item, = re.findall(pattern, markup, re.S)
    require(not STRUCK.search(item))
    value = clean(item)
    require(value and "\ufffd" not in value)
    return value


def fee_list(block, hut_ages):
    items = re.findall(r"<li>(.*?)</li>", block, re.S)
    require(len(items) == block.count("<li") == len(LABELS))
    rows = []
    for label, item in zip(LABELS, items):
        name, price = clean(item).split(": ")
        require(re.fullmatch(RATE, price))
        if hut_ages:
            require(name == label or label == "Child" and name in ("Child/youth", "Youth/Child"))
            name = hut_ages[label]
        else:
            require(re.fullmatch(label + r" \(\d+(?:\+|–\d+) years\)", name))
        rows.append(f"{name}: {price}")
    return rows


def category(name, section, ages):
    require(not STRUCK.search(section))
    require("\ufffd" not in section and section.count("</ul>") == section.count("<ul"))
    if name.endswith("campsites"):
        intro, section = section.split("<h3>Fees</h3>")
        require("$" not in intro)
    if name.startswith(("Standard", "Serviced")):
        note = None
        if ages or name.startswith("Standard"):
            note = single(r"<p>((?:<strong>)?Note:.*?)</p>", section)
            require("Prices vary" in note and "seasonal" in note and "check individual" in note)
        lists = re.findall(r"<ul>(.*?)</ul>", section, re.S)
        require(len(lists) == section.count("<ul") and section.count("$") == sum(s.count("$") for s in lists))
        if not ages:
            a, b = lists
            powered = "Powered sites where available" if name.startswith("Standard") else "Powered sites"
            require(re.findall(r"<p>([^<]+):</p>\s*<ul>", section) == ["Unpowered/tent sites", powered])
            rates = {"Unpowered/tent sites": fee_list(a, ages), powered: fee_list(b, ages)}
        elif name == "Serviced huts":
            a, b = lists
            require(re.findall(r"<p><strong>([^<]+)</strong></p>\s*<ul>", section)
                    == ["Fees for the hut", "Fees to camp at the hut"])
            rates = {"Hut": fee_list(a, ages), "Camping at hut": fee_list(b, ages)}
        else:
            a, = lists
            require(re.search(r"<p>Standard huts [^<]+</p>\s*<ul>", section))
            require(single(r"<p>(<strong>Fees to camp.*?</strong>.*?)</p>", section)
                    == "Fees to camp at the huts: Free")
            rates = {"Hut": fee_list(a, ages), "Camping at hut": ["Free"]}
        return dict(category=name, rates=rates, note=note)
    require("$" not in section)
    if name.startswith("Basic"):
        fee = single(r"<p>(?:<strong>Fees:</strong>\s*)?(Free)</p>", section)
    elif name == "Great Walks huts":
        fee = single(r"<p>(There is differential pricing [^<]+)</p>", section)
        require("international" in fee and "seasonal" in fee)
    else:
        fee = single(r"<p>(?:<strong>Fees:\s*</strong>\s*)?(Prices vary.*?)</p>", section)
        require("check" in fee)
    note = None
    if name == "Individually priced huts":
        require("Serviced alpine huts" in section)
        note = "Includes Serviced alpine huts."
    return dict(category=name, rates={"Category": [fee]}, note=note)


def parse(page, kind):
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    require(f"<title>{kind.title()} categories:" in page)
    body, = re.findall(r'<div class="pagedoc">(.*?)</div>\s*</doc-content-box>', page, re.S)
    conditions = [single(r"<p>((?:The )?[Ff]ees listed here apply to most " + kind + r"s [^<]+)</p>", page)]
    require("prices might vary" in conditions[0])
    ages = {}
    if kind == "campsite":
        extra = single(r"<p>(Do not book or occupy a campsite.*?)</p>", page)
        require("intend to stay" in extra and "fee of" in extra and "all DOC campsites" in extra)
        conditions.append(extra)
    else:
        block, = re.findall(r"<h2>Age ranges for fees</h2>\s*<ul>(.*?)</ul>", body, re.S)
        require(not STRUCK.search(block))
        items = re.findall(r"<li>([^<]+)</li>", block)
        require(len(items) == 3)
        for label, item in zip(LABELS, items):
            group, band = clean(item).split(": ")
            require(group == ("Child/youth" if label == "Child" else label)
                    and re.fullmatch(r"\d+(?:\+|–\d+) years", band))
            ages[label] = f"{group} ({band})"
    pieces = re.split(r"<h2>(.*?)</h2>", body, flags=re.S)
    require(body.count("<h2") == len(pieces) // 2)
    headings = ["" if STRUCK.search(h) else clean(h) for h in pieces[1::2]]
    prefix = ["Age ranges for fees"] if ages else ["How to pay", "Campsite Pass"]
    require(headings[:len(prefix)] == prefix)
    rows, skipped = [], []
    names = headings[len(prefix):]
    missing = [name for name in GROUPS[kind] if name not in names]
    for i, name in enumerate(names, 1):
        if name not in GROUPS[kind]:
            skipped.append(f"Unrecognised category at position {i}")
            continue
        try:
            require(names.count(name) == 1)
            rows.append(category(name, pieces[2 * (len(prefix) + i)], ages))
        except ValueError:
            skipped.append(name)
    require(rows)
    return rows, skipped, missing, conditions


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.doc.govt.nz"}, timeout=20, max_bytes=6_000_000)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    try:
        kind = parser.parse_args(argv).kind
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(BASE, OWNER))
    url, source = PAGES[kind], INDEX
    try:
        tree = ET.fromstring(fetch(INDEX))
        stamp, = [e.findtext("{*}lastmod") for e in tree.findall("{*}url") if e.findtext("{*}loc") == url]
        require(stamp)
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        require(modified.tzinfo and modified <= datetime.now(timezone.utc))
        source = url
        rows, skipped, missing, conditions = parse(fetch(url), kind)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(source, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError):
        return error_envelope(6, "Cannot verify DOC categories, dates or conditions", provenance(source, OWNER))
    warning = SCOPE
    if datetime.now(timezone.utc) - modified > timedelta(days=365):
        warning += " Page edit over a year old. Fees may be stale."
    if skipped or missing:
        warning += " Partial. Skipped or missing categories have unknown fees."
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(date_source=INDEX, currency="NZD", timezone="Pacific/Auckland", warning=warning,
                partial=bool(skipped or missing), skipped=skipped, missing=missing, conditions=conditions, total=len(rows) + len(skipped),
                returned=len(rows), paging_complete=True)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "| NZD per night | Pacific/Auckland", m["source_url"])
        print("Edited", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["warning"], *m["conditions"], sep="\n")
        print(m["returned"], "of", m["total"], "categories, no paging.")
        if m["missing"]:
            print("Missing", ", ".join(m["missing"]))
        if m["skipped"]:
            print("Skipped", ", ".join(m["skipped"]))
        for row in data["results"]:
            print("\n" + row["category"])
            for label, rates in row["rates"].items():
                print(label, *rates, sep=" | ")
            if row["note"]:
                print(row["note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
