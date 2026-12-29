#!/usr/bin/env python3
"""Read the Australian Capital Territory heavy vehicle registration fee schedule."""
import unicodedata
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
URL = f"https://{HOST}/driving-transport-and-parking/vehicle-and-transport-related-fees/heavy-vehicle-registration-fees"
OWNER = "Access Canberra © Australian Capital Territory"
LICENCE = "CC BY 4.0"
WARNING = ("Published totals in AUD for the specified class and input tax credit schedule only. "
           "Amounts can change and may disagree with components. Repeated provider amounts are flagged. "
           "No amounts recalculated. No vehicle classification or tax entitlement determined.")
MOTORS = {"prime-mover": "Prime mover", "truck": "Trucks type 1 and 2", "combination": "Truck combinations"}
TRAILERS = {"dolly": "Converter or low loader dolly", "dog": "Dog heavy", "lead-middle": "Lead or middle",
            "pig": "Pig heavy", "semi": "Semi"}
SECTIONS = {(k, rate): f"{title} registration fees ({rate}% input tax credit entitlement)"
            for k, title in MOTORS.items() for rate in ("0", "100")}
SECTIONS.update({(k, None): f"{title} trailer registration fees" for k, title in TRAILERS.items()})
TERMS = ["3 months", "6 months", "12 months"]
COMPONENTS = {"Government fee component", "Roads component", "Regulatory component",
              "Motor accident injuries insurance provider component"}
HIDDEN = re.compile(r"<(?:s|strike|del|template|script|style)\b|\bhidden\b|line-through|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|\ufffd", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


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
    """Track hidden ancestors even when a wrapper spans a section boundary."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.inactive = []
        self.rows = []
        self.headings = []
        self.in_schedule = False
        self.paged = False

    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and "next" in (value or "").casefold().split() for key, value in attrs):
            self.paged = True
        if tag not in self.VOID and (self.inactive or HIDDEN.search(self.get_starttag_text())):
            self.inactive.append(tag)
        if tag == "h1":
            self.in_schedule = True
        if tag == "h2" and self.in_schedule:
            self.headings.append(bool(self.inactive))
        if tag == "tr":
            self.rows.append(bool(self.inactive))

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_schedule = False
        if self.inactive and self.inactive[-1] == tag:
            self.inactive.pop()


def table_rows(table, trailer, *, component=False):
    body, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S | re.I)
    require(not HIDDEN.search(table.replace(body, "")))
    headings = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', table, re.I | re.S)
    keys = [key for key, _ in headings]
    titles = [clean(raw) for _, raw in headings]
    require(len(set(keys)) == 4 and titles[1:] == TERMS)
    title = titles[0]
    if component:
        require(title in COMPONENTS)
    else:
        require(title == "Number of axles" if trailer else re.fullmatch("Totals? for .+ axles?", title))
    chunks = re.split(r"(<tr\b.*?</tr\s*>)", body, flags=re.I | re.S)
    records = chunks[1::2]
    require(len(records) == len(re.findall(r"<tr\b", body, re.I)) == len(re.findall(r"</tr\s*>", body, re.I)))
    vis = Visibility()
    vis.feed(body)
    vis.close()
    require(len(vis.rows) == len(records))
    candidates, skipped = [], []
    for pos, gap in enumerate(chunks[::2]):
        if clean(gap) or re.search(r"<t[dh]\b", gap, re.I):
            skipped.append(f"{title} outside row {pos}: {clean(gap)}")
    for pos, row in enumerate(records, 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', row, re.I | re.S)
        values = [clean(raw) for _, raw in cells]
        item = values[0] if values else ""
        if (vis.rows[pos-1] or not item or [k for k, _ in cells] != keys or row.lower().count("<td") != 4
                or HIDDEN.search(row) or clean(row) != " ".join(values)
                or not all(re.fullmatch(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", fee) for fee in values[1:])
                or (trailer and not re.fullmatch("[0-9]+ axles?", item))
                or (not trailer and not component and not item.endswith(" motor accident injuries insurance provider"))):
            label = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
            skipped.append(f"{title} row {pos} {clean(label[1]) if label else item}")
            continue
        candidates.append(dict(table=title, item=item, fees_aud=dict(zip(TERMS, values[1:]))))
    if not candidates and not skipped:
        skipped.append(f"{title} empty table")
    counts = Counter(r["item"].casefold() for r in candidates)
    rows = []
    for r in candidates:
        if counts[r["item"].casefold()] != 1:
            skipped.append(f"{title} duplicate {r['item']}")
        else:
            rows.append(r)
    if not trailer and not component:
        for r in rows:
            r["same_amount_as_another_provider"] = [
                term for term in TERMS
                if any(other is not r and other["fees_aud"][term] == r["fees_aud"][term] for other in rows)
            ]
    return title, rows, skipped


def table_labels(table):
    labels = re.findall(r"<tr[^>]*>\s*<td[^>]*>(.*?)</td>", table, re.S | re.I)
    return {clean(label).casefold() for label in labels}


def parse(page, group, credit, today, *, components_only=False):
    def section_marker(text):
        return f"<s>{text}</s>" if text in SECTIONS.values() else ""

    page = visible_html(page, prices=True, retain_hidden=r'<(?:tr|h2|span|div)\b',
                        markers={"script": section_marker, "style": section_marker})
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and "<!--" not in page)
    visibility = Visibility()
    visibility.feed(page)
    visibility.close()
    require(not visibility.paged)
    main, = re.findall(r"<h1\b[^>]*>Heavy vehicle registration fees</h1>(.*?)</main>", page, re.S)
    parts = re.split(r"<h2>(.*?)</h2>", main, flags=re.S)
    titles = [clean(raw) for raw in parts[1::2]]
    require(titles == list(SECTIONS.values()) and not HIDDEN.search(parts[0]))
    title = SECTIONS[group, credit]
    position = titles.index(title)
    require(len(visibility.headings) == len(titles) and not visibility.headings[position])
    heading = 2 * position + 1
    require(not HIDDEN.search(parts[heading]))
    section = parts[heading + 1]
    parts = re.split(r"(<table\b.*?</table>)", section, flags=re.S | re.I)
    require(len(parts) > 1 and section.lower().count("<table") == section.lower().count("</table>") == len(parts)//2)
    require(not any(HIDDEN.search(s) for s in parts[::2]))
    require(clean(parts[0]).count("Fees are correct as at") == 1)
    definition, date = re.findall(r"^(.+?) Fees are correct as at (1 July [0-9]{4})\. All fees are subject to change without notice\.", clean(parts[0]))[0]
    published = datetime.strptime(date, "%d %B %Y").date()
    require(published <= today)
    trailer = group in TRAILERS
    # After the breakdown marker the tables give components, not registration totals.
    rows, skipped, seen = [], [], set()
    breakdown = False
    components, providers = {}, {}
    total_classes, total_insurers = set(), set()
    for i, table in enumerate(parts[1::2]):
        if i and clean(parts[2*i]):
            require(not trailer and clean(parts[2*i]).startswith("Fee components breakdown"))
            breakdown = True
        if components_only and not breakdown:
            # Compare labels across views without requiring readable total amounts.
            heading = clean(table.split("</th>")[0]).casefold()
            require(re.fullmatch("totals? for .+ axles?", heading))
            total_classes.add(re.sub("^totals? for ", "", heading).rstrip("s"))
            suffix = " motor accident injuries insurance provider"
            total_insurers.update(label.removesuffix(suffix) for label in table_labels(table)
                                  if label.endswith(suffix))
            continue
        if breakdown and not components_only:
            heading = clean(table.split("</th>")[0]).lower()
            require("component" in heading and heading not in components)
            components[heading] = table_labels(table)
            continue
        if not trailer and not components_only:
            expected = {"prime-mover": "prime mover", "truck": "truck type", "combination": "combination truck"}[group]
            require(expected in clean(table.split("</th>")[0]).lower())
        name, records, errors = table_rows(table, trailer, component=components_only)
        require(name not in seen)
        seen.add(name)
        if components_only and not errors and name != "Government fee component":
            actual = {r["item"].casefold() for r in records}
            if name in ("Roads component", "Regulatory component"):
                actual = {label.removeprefix("for ").rstrip("s") for label in actual}
                missing = total_classes - actual
            else:
                missing = total_insurers - actual
            for label in sorted(missing):
                skipped.append(f"{name} missing entry for {label} listed in totals")
        if not trailer and not components_only and not errors:
            providers[name] = {r["item"].removesuffix(" motor accident injuries insurance provider").casefold()
                               for r in records}
        rows.extend(records)
        skipped.extend(errors)
    require(rows and not clean(parts[-1]) and (trailer or breakdown))
    if components_only:
        require(seen == COMPONENTS)
    elif not trailer:
        roads = components.get("roads component")
        insurers = components.get("motor accident injuries insurance provider component")
        require(roads and insurers)
        # One long combination caption uses singular "axle" for "2 or more axles".
        classes = {re.sub("^totals? for ", "", name.lower()).rstrip("s") for name in seen}
        listed = {label.removeprefix("for ").rstrip("s") for label in roads}
        for label in sorted(classes ^ listed):
            skipped.append(f"Totals and roads component disagree on {label}")
        for name, actual in providers.items():
            for provider in sorted(actual ^ insurers):
                skipped.append(f"{name} insurance component mismatch for {provider}")
    return published.isoformat(), definition, rows, skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def search_text(text):
    # The long combination table uses "2 or more axle" in the 0% schedule.
    return re.sub(r"\baxle\b", "axles", plain(text))


def lookup(args):
    if (args.group in MOTORS) != (args.credit is not None):
        raise Invalid("specify --credit 0 or 100 only for prime-mover, truck and combination")
    components = getattr(args, "components", False)
    if components and args.group in TRAILERS:
        raise Invalid("component tables are only published for prime-mover, truck and combination")
    term = search_text(args.search)
    if args.search is not None and not any(c.isalnum() for c in term):
        raise Invalid("enter a table or item substring")
    zone = ZoneInfo("Australia/Sydney")
    page = fetch_text(URL)
    today = datetime.now(zone).date()
    date, definition, rows, skipped = parse(page, args.group, args.credit, today, components_only=components)
    warning = ("Published component amounts in AUD. The government table includes a subtotal. "
               "Keep separate from registration totals. Amounts can change and may disagree with totals."
               if components else WARNING)
    if int(date[:4]) < today.year - (today.month < 7):
        warning += " Old schedule. Current charges are unknown."
    selected = [r for r in rows if term in search_text(r["table"]) or term in search_text(r["item"])]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
    meta["components_only"] = components
    meta.update(schedule=SECTIONS[args.group, args.credit], definition=definition, total_parsed=len(rows),
                returned=len(selected), partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                currency="AUD", paging_complete=True, warning=warning,
                match="matched" if selected else ("unknown" if skipped else "no match"))
    if not selected and skipped:
        return error_envelope(6, "Skipped fee rows may match the search", meta)
    if not selected:
        return error_envelope(2, "No matching table or item in the requested schedule", meta)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, LICENCE, URL, "| as at", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(m["schedule"], m["returned"], "of", m["total_parsed"], "entries", m["match"])
    print(m["warning"])
    print(m["definition"])
    if m["partial"]:
        print("Partial schedule. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        print(r["table"], r["item"], *(f"{k} {v}" for k, v in r["fees_aud"].items()), sep=" | ")
        if r.get("same_amount_as_another_provider"):
            print("Repeated provider amount. Verify with Access Canberra.", *r["same_amount_as_another_provider"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=[*MOTORS, *TRAILERS])
    parser.add_argument("--credit", choices=["0", "100"])
    parser.add_argument("--components", action="store_true", help="read motor fee breakdown tables only")
    parser.add_argument("--search")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args)
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Provide IANA time zone data for Australia/Sydney to verify July dates",
                              provenance(URL, OWNER, licence=LICENCE))
    except (ValueError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify vehicle fees, conditions or July dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if data["meta"].get("partial"):
            print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
