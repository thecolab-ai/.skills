#!/usr/bin/env python3
"""Read The Camp's Lake Hāwea seasonal camping rates without making a booking."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "The Camp, Lake Hawea Holiday Park"
HOST = "thecamp.co.nz"
BASE = "https://" + HOST
POWER = BASE + "/accommodation/powered-sites/"
TENT = BASE + "/accommodation/tent-sites/"
TERMS = BASE + "/terms-conditions/"
INDEX = BASE + "/wp-sitemap-posts-page-1.xml"
PAGES = {POWER: ("Powered sites", "Powered site Seasonal Rates"),
         TENT: ("Unpowered sites", "Tent Site Seasonal Rates")}
PEAK = "Peak Season (20 Dec until after Waitangi Day)"
SEASONS = ("01 October – 30 April (excluding Peak Season)", PEAK, "01 May – 30 September")
MONEY = r"(\$[1-9][0-9]*(?:\.[0-9]{2})?)"
REGULAR = (MONEY + r" per night for (1 adult|2 adults)\. Extra adults " + MONEY +
           r"/night\. Children \(5 – 15 years\) " + MONEY + r"/night\. Under 5 years free\.")
HOLIDAY = (MONEY + r"/night for (1 adult|2 people)\. Extra adults are " + MONEY +
           r"/night\. Children \(5 – 15yrs\) are " + MONEY + r"/night and children under 5 years free\.")
NOTE = ("NZD assumed from location. GST, applicable years, exact peak end, availability and final prices unknown. "
        "These are overnight rate labels only. Separate deposit, cancellation and rebooking terms apply.")


def require(ok):
    if not ok:
        raise ValueError("Unverified page")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15)
    if final != url:
        raise ValueError("Redirected campsite source")
    return body.decode("utf-8", "replace")


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def visible(raw):
    return not re.search(r"<(?:del|strike|s|template|noscript)\b|\bhidden\b|line-through|display\s*:\s*none|"
                         r"visibility\s*:\s*collapse|\ufffd", unescape(raw), re.I)


def page(source, url):
    body = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", source, flags=re.S | re.I)
    require(body.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", body, re.I))
    require(re.findall(r'<link rel="canonical" href="([^"]+)"', body) == [url])
    return body


def dates(xml, now):
    root = ET.fromstring(xml)
    stamps = {}
    edits = {}
    warnings = [NOTE]
    for url in (*PAGES, TERMS):
        stamp, = [e.findtext("{*}lastmod") for e in root.findall("{*}url") if e.findtext("{*}loc") == url]
        modified = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
        require(modified.tzinfo and modified <= now)
        if (now - modified).days > 365:
            warnings.append("Page edit over one year old, possibly stale: " + url)
        stamps[url] = stamp
        edits[url] = modified
    return stamps, stamps[max(PAGES, key=edits.get)], warnings


def rules(body):
    policy, other = re.split(r"<h2\b[^>]*>Good Neighbour Policy</h2>", body)
    policy = policy[policy.index("<h2"):]
    require(visible(policy) and "The camp booking policy" in text(policy))
    summer, = re.findall(r"<h2\b[^>]*>REBOOKING POLICY \(SUMMER PERIOD\)</h2>.*?(?=<h2)", other, re.S)
    require(visible(summer))
    fields = []
    for part, pattern in (
            (policy, "Prices may change without prior notification"),
            (policy, "Minimum stay periods may be enforced during peak holiday periods/weekends"),
            (policy, r"A [1-9]\d?(?:\.\d+)?% surcharge fee applies for all payments made via card"),
            (summer, "All Powered site bookings are to be allocated as 1 Family per site")):
        field, = [text(li) for li in re.findall(r"<li\b[^>]*>.*?</li>", part, re.S) if re.fullmatch(pattern, text(li))]
        fields.append(field)
    require(policy.count("% surcharge") == 1)
    return dict(prices=fields[0], minimum_stay=fields[1], card=fields[2], summer_rebooking=fields[3])


def standard_ranges(value):
    return re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", " – ", value)


def rates(body, url):
    title, heading = PAGES[url]
    intro, _ = body.split("<h3>Summer Holidays Bookings</h3>")
    start, details, divider, section = re.split(r"(<h2\b[^>]*>.*?</h2>)", intro, flags=re.S)[1:]
    require(text(start) == title and text(divider) == heading and visible(start + details + divider))
    features = (["Prices are based on two people per site.", "A valid EWOF is required before you can plug in",
                 "All vehicles must fit on your allocated site."]
                if url == POWER else ["Maximum 6 people per site."])
    labels = [text(t) for t in re.findall(r"<(?:li|p)\b[^>]*>.*?</(?:li|p)>", details, re.S)]
    require(all(labels.count(f) == 1 for f in features))
    facilities = [label for label in labels if re.match(
        r"All sites have access to shared facilities\b|Includes access to shared facilities\b|Paid Laundry facilities\b",
        label, re.I)]
    pattern = r"<p\b[^>]*>.*?</p>"
    rows = re.findall(pattern, section, re.S)
    rest = re.sub(pattern, "", section, flags=re.S)
    require(visible(rest) and not text(rest) and len(rows) == section.count("<p") == section.count("</p>"))
    counts = Counter(standard_ranges(text(row).partition(":")[0].strip()) for row in rows)
    require(any(s in counts for s in SEASONS))
    results, skipped = [], []
    for pos, row in enumerate(rows, 1):
        label, _, amounts = text(row).partition(":")
        season = standard_ranges(label.strip())
        match = re.fullmatch(HOLIDAY if season == PEAK else REGULAR, standard_ranges(amounts.strip()))
        expected = "1 adult" if url == TENT else "2 people" if season == PEAK else "2 adults"
        if season not in SEASONS or counts[season] != 1 or not visible(row) or not match or match[2] != expected:
            skipped.append(f"{title} row {pos} / {season if season in SEASONS else 'unknown season'}")
            continue
        results.append(dict(site=title, season=label.strip(), base_per_night=match[1], included=match[2],
                            extra_adult_per_night=match[3], child_5_to_15_per_night=match[4],
                            under_5="free", site_rules=features, facilities=facilities, source_url=url))
    skipped.extend(f"{title} missing {s}" for s in SEASONS if s not in counts)
    return results, skipped, len(rows)


def lookup(args):
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", provenance(POWER, OWNER))
    url = INDEX
    try:
        stamps, latest, warnings = dates(fetch(url), datetime.now(NZ))
        url = TERMS
        conditions = rules(page(fetch(url), url))
        results, skipped = [], []
        count = 0
        for url in PAGES:
            body = page(fetch(url), url)
            rows, issues, size = rates(body, url)
            results.extend(rows)
            skipped.extend(issues)
            count += size
        require(results)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, OverflowError):
        return error_envelope(6, "Unverified seasons, booking terms, page identity or dates", provenance(url, OWNER))
    meta = provenance(POWER, OWNER, latest_data=latest)
    meta.update(page_edits=stamps, date_source=INDEX, terms_url=TERMS, conditions=conditions, warnings=warnings,
                currency="NZD", currency_assumed=True, timezone="Pacific/Auckland", total=count, returned=len(results),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
    return result_envelope(results, meta)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "retrieved", m["retrieved_at"], m["timezone"])
        for url, edited in m["page_edits"].items():
            print(url, "edited", edited)
        print(*m["warnings"], *m["conditions"].values(), sep="\n")
        print(m["returned"], "of", m["total"], "source rows, no paging")
        for issue in m["skipped"]:
            print("Partial, skipped", issue)
        previous = None
        for row in data["results"]:
            if row["site"] != previous:
                print(row["site"], *row["site_rules"], *row["facilities"])
            previous = row["site"]
            print(row["site"], row["season"], row["base_per_night"], "per night for", row["included"],
                  "| extra adult", row["extra_adult_per_night"], "| child 5–15", row["child_5_to_15_per_night"],
                  "| under 5 free")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
