#!/usr/bin/env python3
"""Read Brisbane resource recovery centre fees, including the separate DAIA member schedule."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.brisbane.qld.gov.au/bins-waste-and-recycling/waste-and-recycling-facilities/resource-recovery-centres"
OWNER = "Brisbane City Council"
CREDIT = "© Brisbane City Council 2016. CC BY 4.0. Selected and reformatted."
TITLE = '<span class="cmp-accordion__title">'
CARS, LIGHT, HEAVY = "Cars and station wagons", "Vehicles and trailers", "Heavy vehicles"
VEHICLES = {"domestic": [CARS, LIGHT, HEAVY], "commercial": [LIGHT, HEAVY]}
DAIA = {
    "All vehicles with a 4.5-tonne combined gross vehicle mass (CGVM) and under":
        ("up to 100 kg of waste", "100 kg to 500 kg of waste", "each tonne of waste above 500 kg"),
    "All other vehicle combinations with a CGVM more than 4.5 tonnes": ("each tonne of waste",),
}
GENERAL = "General waste (mixed general waste and green waste)"
GREEN = "Green waste only"
FOAM = "More than 5 cubic metres of polystyrene (or similar lightweight material)"
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)(?:\.\d{2})?"
WITHDRAWN = re.compile(
    r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
    r"""|<[^>]*\s(?:hidden(?=\s|=|/?>)|aria-hidden\s*=\s*['"]?true\b)""", re.I)
NOTE = ("Standard fees, AUD assumed. Effective date unknown. DAIA member rates excluded. "
        "Keep printed weight bands. Confirm boundary cases and voucher eligibility with Council.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.brisbane.qld.gov.au"}, timeout=20, max_bytes=1500000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def table_stamp(before, now):
    component = before.rsplit("<div ", 1)[-1]
    stamp, = re.findall(r'repo:modifyDate&quot;:&quot;([^&]+)&quot;', component)
    changed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if changed.tzinfo is None or changed > now:
        raise ValueError("Future table revision")
    return stamp


def bands(vehicle):
    if vehicle == CARS:
        return ["Up to 500kg"]
    if vehicle == HEAVY:
        return ["Each tonne"]
    return ["Up to 100kg", "100kg to 500kg", "Each tonne above 500kg"]


def fees(table, vehicle):
    header = r'<table (?:border="1" cellspacing="0" cellpadding="1"|cellpadding="1" cellspacing="0" border="1")>\s*<tbody>\s*<tr>\s*'
    header += r'\s*'.join(f'<th scope="col">{label}</th>' for label in ("Waste type", "Load weight", "Fee"))
    match = re.fullmatch(header + r'\s*</tr>(.*)</tbody>\s*</table>', table, re.S)
    if not match:
        raise ValueError("Unrecognised fee headings")
    body = match[1]
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if not rows or len(rows) != body.count("<tr") or re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip():
        raise ValueError("Incomplete fee table")
    expected = {(name, weight) for name in (GENERAL, GREEN) for weight in bands(vehicle)}
    expected.update({(FOAM, ""), ("Mattress", "")})
    current = None
    values, issues, seen = {}, [], set()
    for pos, raw in enumerate(rows, 1):
        name = weight = ""
        try:
            row = re.fullmatch(r"<tr>\s*<td>([^<>]*)</td>\s*<td>([^<>]*)</td>\s*<td>(.*?)</td>\s*</tr>", raw, re.S)
            if not row:
                current = None
                raise ValueError("changed cells")
            name, weight, fee = map(clean, row.groups())
            if name:
                current = name if name in (GENERAL, GREEN) else None
            elif weight not in bands(vehicle)[1:]:
                current = None
            if current:
                key = current, weight
                pattern = MONEY
            elif name == FOAM:
                key = FOAM, weight
                pattern = MONEY + " per load plus " + MONEY + " per tonne"
            elif name in ("Mattress disposal", "Mattress recycling"):
                key = "Mattress", weight
                pattern = MONEY + " per mattress"
            else:
                raise ValueError("unverified waste type")
            if key not in expected or key in seen:
                values.pop(key, None)
                raise ValueError("unexpected or repeated band")
            seen.add(key)
            if "<" in re.sub(r"</?p>", "", row[3]) or not re.fullmatch(pattern, fee):
                raise ValueError("unverified price or unit")
            values[key] = dict(waste_type=name or current, load_weight=weight or None, fee=fee)
        except ValueError as exc:
            identity = " ".join(filter(None, (name or current, weight)))
            issues.append(f"row {pos} {identity}".rstrip() + f": {exc}")
    for name, weight in sorted(expected - values.keys()):
        issues.append(f"unknown fee for {name} {weight}".strip())
    return list(values.values()), issues


def member_fees(section, now, counts):
    """DAIA rates are two lists with their own weight thresholds and voucher rule."""
    section, end, _ = section.partition("</section>")
    before, body = section.split(TITLE + "Fees for DAIA Qld members</span>")
    terms = clean(before.partition("</h4>")[2])
    if (not end or "(DAIA)" not in clean(before) or "uncontaminated green waste only" not in terms
            or "Members cannot use waste and green waste vouchers" not in terms):
        raise ValueError("Cannot verify DAIA member conditions")
    wrapper = re.sub(r"<li\b[^>]*>.*?</li>", "", section, flags=re.S)
    if WITHDRAWN.search(wrapper) or "<table" in section:
        raise ValueError("Unexpected DAIA schedule")
    stamp = table_stamp(body.split("<p>", 1)[0], now)
    groups = re.findall(r"<p>([^<>]+):</p>\s*<ul>(.*?)</ul>", body, re.S)
    restriction = clean(body.rsplit("</ul>", 1)[-1]).removeprefix("Note ")
    if (len(groups) != len(DAIA) or body.count("<ul") != len(groups)
            or sum(items.count("<li") for _, items in groups) != body.count("<li")
            or not all(t in restriction for t in ("more than 4.5 tonnes", "Nudgee", "Willawong"))):
        raise ValueError("Incomplete DAIA schedule")
    results, issues = [], []
    for (heading, items), (vehicle, weights) in zip(groups, DAIA.items()):
        if plain(heading) != plain(vehicle):
            raise ValueError("Unrecognised DAIA vehicle restriction")
        entry_pattern = re.compile(r"<li\b[^>]*>.*?</li>", re.S)
        entries = entry_pattern.findall(items)
        if len(entries) != items.count("<li") or entry_pattern.sub("", items).strip():
            raise ValueError("Unexpected DAIA fee list")
        counts[vehicle] = max(len(entries), len(weights))
        for pos, entry in enumerate(entries, 1):
            name = clean(entry).partition(":")[0]
            if not any(plain(name) == plain(weight) for weight in weights):
                issues.append(f"{vehicle}: unrecognised row {pos} {name}".strip())
        rates = []
        for weight in weights:
            matches = [item for item in entries if plain(clean(item).partition(":")[0]) == plain(weight)]
            item = matches[0] if len(matches) == 1 else ""
            label, _, amount = clean(item).partition(":")
            fee = amount.strip().removesuffix(".")
            if WITHDRAWN.search(item) or not re.fullmatch(MONEY, fee):
                issues.append(f"{vehicle}: unknown fee for {weight}")
                continue
            rates.append(dict(waste_type="Uncontaminated green waste only", load_weight=label, fee=fee))
        if rates:
            results.append(dict(vehicle=clean(heading), table_modified=stamp,
                                conditions=restriction if "more than" in vehicle else None,
                                rates=rates))
    if not results:
        raise ValueError("No verifiable DAIA fees")
    if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=366):
        issues.append("DAIA schedule revision over 366 days old. Current rates unknown.")
    return results, issues, terms


def parse(page, stream, now, counts=None):
    if counts is None:
        counts = {}
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page:
        raise ValueError("Unclosed HTML comment")
    if (not any(f'rel="canonical" href="{URL}{slash}"' in page for slash in ("", "/")) or "</html>" not in page or
            re.search(
                    r"""\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+|"""
                    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|load more|pagination""", page, re.I)):
        raise ValueError("Unexpected or incomplete fee document")
    _, section = page.split("<h2>Fees and charges</h2>")
    intro, section = section.split("<h3>Domestic waste</h3>")
    domestic, commercial = section.split("<h3>Commercial waste</h3>")
    commercial, members = commercial.split("<h4>Demolition and Asbestos Industry Association")
    if stream == "daia":
        return member_fees(members, now, counts)
    if "<table" in intro or WITHDRAWN.search(intro):
        raise ValueError("Changed voucher conditions")
    vouchers = clean(intro).partition("Waste vouchers ")[2].removesuffix(" Find out more")
    if not all(token in vouchers for token in ("voucher", "kilograms", "mattresses", "Nudgee", "Willawong")):
        raise ValueError("Cannot verify voucher conditions")
    levy = [clean(p) for p in re.findall(r"<p>.*?</p>", intro, re.S) if "Waste Disposal Levy" in p]
    block = domestic if stream == "domestic" else commercial
    parts = block.split(TITLE)[1:]
    names = [s.partition("</span>")[0] for s in parts]
    if len(parts) != block.count("<table"):
        raise ValueError("Cannot pair tables with vehicle headings")
    results, issues = [], []
    for vehicle in VEHICLES[stream]:
        counts[vehicle] = 2 * len(bands(vehicle)) + 2
        if names.count(vehicle) != 1:
            issues.append(vehicle + ": missing or repeated vehicle heading")
            continue
        part = parts[names.index(vehicle)]
        try:
            before, table, after = re.split(r"(<table\b.*?</table>)", part, flags=re.S)
            stamp = table_stamp(before, now)
            if WITHDRAWN.search(before + after):
                raise ValueError("Withdrawn heading or restriction")
            conditions = clean(after).removeprefix("Note ")
            if vehicle != CARS and "4.5 tonnes" not in conditions:
                raise ValueError("Missing vehicle restriction")
            if vehicle == HEAVY and not all(s in conditions for s in ("Nudgee", "Willawong", "vouchers")):
                raise ValueError("Missing heavy vehicle conditions")
            if stream == "commercial" and levy:
                conditions = " ".join([conditions, *levy])
            rates, errors = fees(table, vehicle)
            # Include extra source rows even if all the usual bands are present.
            counts[vehicle] = max(counts[vehicle], table.count("<tr") - 1)
        except ValueError as exc:
            issues.append(f"{vehicle}: {exc}")
            continue
        issues.extend(f"{vehicle}: {error}" for error in errors)
        if rates:
            if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=366):
                issues.append(f"{vehicle}: table revision over 366 days old. Current rates unknown.")
            results.append(dict(vehicle=vehicle, table_modified=stamp, conditions=conditions or None, rates=rates))
    if any(n not in VEHICLES[stream] for n in names):
        issues.append("Unrecognised vehicle schedule")
    if not results:
        raise ValueError("No verifiable schedules. " + ", ".join(issues))
    return results, issues, vouchers


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stream", required=True, choices=[*VEHICLES, "daia"])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        stream = parser.parse_args(argv).stream
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        page = fetch_text(URL)
        counts = {}
        rows, issues, vouchers = parse(page, stream, datetime.now(timezone.utc), counts)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Council fees: {exc}", meta)
    meta = provenance(URL, OWNER, licence=CREDIT, latest_data=max(r["table_modified"] for r in rows))
    expected = sum(counts.values())
    if stream == "daia":
        scope = "DAIA Qld member fees for uncontaminated green waste only. AUD assumed. Effective date unknown."
    else:
        scope = NOTE
    count = sum(len(r["rates"]) for r in rows)
    meta.update(stream=stream, currency="AUD", latest_data_kind="latest returned table revision",
                effective_date=None, scope=scope, voucher_notes=vouchers, partial=bool(issues), issues=issues,
                total_expected=expected, returned=count, skipped_count=expected-count, paging_complete=True)
    return result_envelope(rows, meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", m["retrieved_at"])
        print(m["stream"], m["returned"], "of", m["total_expected"], "fees.", m["scope"])
        print(m["voucher_notes"])
        for issue in m["issues"]:
            print("Partial:", issue)
        for group in doc["results"]:
            print(group["vehicle"], "table modified", group["table_modified"])
            if group["conditions"]:
                print(group["conditions"])
            for rate in group["rates"]:
                print(rate["waste_type"], rate["load_weight"] or "—", rate["fee"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
