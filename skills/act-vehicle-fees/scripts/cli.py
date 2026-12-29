#!/usr/bin/env python3
"""Read the Australian Capital Territory transfer and inspection fee schedule."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from provenance import error_envelope, provenance, result_envelope

HOST = "www.accesscanberra.act.gov.au"
BASE = f"https://{HOST}/driving-transport-and-parking/vehicle-and-transport-related-fees/"
URLS = {"transfer": BASE + "transferring-vehicle-registration-fees", "inspection": BASE + "vehicle-inspection-fees"}
TITLES = {"transfer": "Transferring vehicle registration fees", "inspection": "Vehicle inspection fees"}
OWNER = "Access Canberra © Australian Capital Territory"
LICENCE = "CC BY 4.0"
WARNING = ("Amounts in AUD subject to change without notice. Separate fee listings only. "
           "Keep all vehicle descriptions, exceptions and conditions. No registration totals or duty.")
# Stable item prefixes check coverage independently of the fee values.
CATEGORIES = {
    "transfer": ("Fee payable when the operatorship", "Late transfer fee",
                 "Fee payable when establishing registration", "Re-registration of a vehicle",
                 "Fee payable when registering a goods trailer"),
    "inspection": ("Motorcycle", "Light vehicle", "Heavy vehicle", "Trailer (up to 4.5 tonne GVM)", "Trailer (over 4.5 tonne GVM)",
                   "Re-examination of vehicle", "Basic identity inspection", "Written-off vehicle",
                   "Change of details inspection", "Change of details inspection with engineering certificate"),
}
NONDISPLAY = re.compile(r"<(?:script|style)\b", re.I)
HIDDEN = re.compile(r"<(?:s|strike|del|template)\b|\bhidden\b|line-through|display\s*:\s*none|visibility\s*:\s*collapse|\ufffd", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed fee schedule")


class Visibility(HTMLParser):
    """Check page links and track hidden ancestors of the title and rows."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.inactive = []
        self.rows = []
        self.in_body = False
        self.saw_title = False

    def handle_starttag(self, tag, attrs):
        rel = dict(attrs).get("rel") or ""
        require("next" not in rel.casefold().strip("‘’“”").split())
        if tag in self.VOID:
            return
        if self.inactive or tag in ("script", "style") or HIDDEN.search(self.get_starttag_text()):
            self.inactive.append(tag)
        if tag == "h1":
            require(not self.inactive)
            self.saw_title = True
        if tag == "tbody" and self.saw_title:
            self.in_body = True
        if tag == "tr" and self.in_body:
            self.rows.append(bool(self.inactive))

    def handle_endtag(self, tag):
        if tag in ("tbody", "main"):
            self.in_body = False
        if tag == "main":
            self.saw_title = False
        if self.inactive and self.inactive[-1] == tag:
            self.inactive.pop()


def parse(page, topic, today):
    page = visible_html(page, prices=True, retain_hidden=r'<tr\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and "<!--" not in page)
    (title, section), = re.findall(r"<h1\b[^>]*>(.*?)</h1>(.*?)</main>", page, re.S)
    require(clean(title) == TITLES[topic] and section.lower().count("<table") == section.lower().count("</table>") == 1)
    intro, table, tail = re.split(r"(<table\b.*?</table>)", section, flags=re.S | re.I)
    date, = re.findall(r"Fees are correct as at (1 July [0-9]{4})\.", clean(intro))
    require("subject to change without notice" in clean(intro))
    published = datetime.strptime(date, "%d %B %Y").date()
    require(published <= today)
    notes = clean(tail)
    if topic == "transfer":
        require(all(phrase in notes for phrase in ("in addition to", "outside of 14 days", "extenuating circumstances",
                                                   "may not apply", "not refundable", "MAI charges")))
    body, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S | re.I)
    # The inspection page includes one layout rule before the table. Reject
    # other script or style content in dates, headers and conditions.
    outside = re.sub(r"<style>\s*div\.overflowtable\s*\{\s*overflow:\s*auto;\s*\}\s*</style>",
                     " ", title + section.replace(body, ""), flags=re.I)
    require(not HIDDEN.search(outside) and not NONDISPLAY.search(outside))
    header = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', table, re.I | re.S)
    item_title = "Description" if topic == "transfer" else "Vehicle inspection type"
    require([clean(title) for _, title in header] == [item_title, "Fee"])
    keys = [key for key, _ in header]
    require(len(set(keys)) == 2)
    chunks = re.split(r"(<tr\b.*?</tr\s*>)", body, flags=re.I | re.S)
    records = chunks[1::2]
    require(len(records) == len(re.findall(r"<tr\b", body, re.I)) == len(re.findall(r"</tr\s*>", body, re.I)))
    visibility = Visibility()
    visibility.feed(page)
    visibility.close()
    require(len(visibility.rows) == len(records))
    rows, skipped = [], []
    missing = set(CATEGORIES[topic])

    def account_for(label):
        # The engineering certificate entry extends the shorter inspection name.
        matches = [prefix for prefix in CATEGORIES[topic] if label.casefold().startswith(prefix.casefold())]
        if matches:
            missing.discard(max(matches, key=len))

    for pos, gap in enumerate(chunks[::2]):
        if clean(gap) or re.search(r"<t[dh]\b", gap, re.I):
            account_for(clean(gap))
            skipped.append(f"outside row {pos}: {clean(gap)}")
    for pos, row in enumerate(records, 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', row, re.I | re.S)
        item = clean(cells[0][1]) if cells else ""
        fee = clean(cells[1][1]) if len(cells) == 2 else ""
        account_for(item)
        if (NONDISPLAY.search(row) or visibility.rows[pos - 1] or not item or [k for k, _ in cells] != keys
                or row.lower().count("<td") != 2 or HIDDEN.search(row)
                or clean(row) != f"{item} {fee}" or not re.fullmatch(r"Nil \(Hume only\)|\$[0-9]+\.[0-9]{2}", fee)):
            skipped.append(f"row {pos} {item or 'unreadable label'}")
            continue
        rows.append(dict(item=item, fee_aud=fee))
    counts = Counter(r["item"].casefold() for r in rows)
    for r in rows:
        if counts[r["item"].casefold()] > 1:
            skipped.append(f"duplicate {r['item']}")
    rows = [r for r in rows if counts[r["item"].casefold()] == 1]
    # Unreadable or renamed rows can explain an unmatched category. Only
    # count additional omissions when there are fewer rows than expected.
    deficit = len(CATEGORIES[topic]) - len(rows) - len(skipped)
    if deficit == len(missing):
        skipped.extend(f"missing {prefix}" for prefix in sorted(missing))
    elif deficit > 0:
        skipped.extend(["missing row (category unknown)"] * deficit)
    require(rows)
    return published.isoformat(), rows, skipped, notes or None, sorted(missing)


def lookup(topic):
    url = URLS[topic]
    zone = ZoneInfo("Australia/Sydney")
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, expect_json=False)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError(f"Unexpected redirect from {url}")
    page = raw.decode("utf-8", "replace")
    today = datetime.now(zone).date()
    date, rows, skipped, notes, missing = parse(page, topic, today)
    warning = WARNING
    if int(date[:4]) < today.year - (today.month < 7):
        warning += " Old schedule. Current charges are unknown."
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=date)
    meta.update(schedule=TITLES[topic], total=len(rows) + len(skipped), returned=len(rows),
                partial=bool(skipped or missing), unconfirmed_categories=missing,
                skipped=skipped, skipped_count=len(skipped), currency="AUD", paging_complete=True,
                warning=warning, conditions=notes)
    return result_envelope(rows, meta)


def display(data):
    m = data["meta"]
    print(OWNER, LICENCE, m["source_url"], "| as at", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(m["schedule"], m["returned"], "of", m["total"], "entries")
    print(m["warning"])
    if m["conditions"]:
        print(m["conditions"])
    if m["skipped"]:
        print("Partial schedule. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    if m["unconfirmed_categories"]:
        print("Partial schedule. Unconfirmed categories", " | ".join(m["unconfirmed_categories"]))
    for r in data["results"]:
        print(r["item"], r["fee_aud"], sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        data = lookup(args.topic)
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Provide IANA time zone data for Australia/Sydney to verify July dates",
                              provenance(url, OWNER, licence=LICENCE))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify vehicle fees, conditions or July dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
