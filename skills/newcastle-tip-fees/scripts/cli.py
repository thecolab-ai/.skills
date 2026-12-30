#!/usr/bin/env python3
"""Read the City of Newcastle's Summerhill waste fees, optionally filtered by text."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch


URL = "https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/summerhill-waste-management-centre/fees-and-payment"
OWNER = "City of Newcastle"
LICENCE = "© City of Newcastle. No open licence identified."
HEADINGS = ["General solid waste loads", "Sorted loads", "Unit pricing", "Secure waste disposal",
            "Government waste levies", "Payment arrangements"]
TONNE = ["Type of waste", "Charge per tonne", "Minimum charge"]
HEADERS = [TONNE, TONNE, ["Type of waste", "Charge per item"], ["Secure Waste Disposal Services", "Charge"]]
# Detect a dropped row even when the remaining table is well formed.
BASELINE = [
    ("Mixed (non-putrescible)", "Mixed (putrescible)", "Special or difficult", "Asbestos", "Classified soil"),
    ("Cardboard", "Electrical waste (e-waste) - Commercial", "Electrical waste (e-waste) - Domestic",
     "Garden organics", "Recyclables - mixed domestic", "Recyclable bottles", "Scrap metal", "Soft plastic", "Soil -"),
    ("Batteries", "Fridges", "Gas Bottles", "Mattresses", "Solar photovoltaic", "Tyres"),
    ("Secure Burial",),
]
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)(?:\.\d{2})?"
ROW = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
HIDDEN = re.compile(r"<(?:s|strike|del|template)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
                    r"""|<[^>]*\s(?:hidden(?=\s|=|/?>)|aria-hidden\s*=\s*['"]?true\b)""", re.I)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw.replace("<br>", " "))).split())


def prices(raw, index):
    # A two-row unit price is one waste type. Never carry a label beyond its declared span.
    if HIDDEN.search(raw) or "\ufffd" in raw:
        raise ValueError("hidden, withdrawn or broken text")
    match = re.fullmatch(r'<tr>\s*<td(?: colspan="1")?( rowspan="2")?>(.*?)</td>\s*(.*)', raw, re.S)
    if not match or re.search(r'<(?!/?(?:strong|em)>|br>|a href="[^"]+">|/a>)', match[2]):
        raise ValueError("unrecognised waste label")
    label = text(match[2])
    if not label or (index != 3 and not re.match(r"<strong>[^<>]+</strong>", match[2])):
        raise ValueError("missing waste type")
    row = dict(section=HEADINGS[index], waste_type=label)
    cell = r"\s*<td>([^<>]+)</td>\s*"
    if index < 2:
        fees = re.fullmatch(cell + cell + "</tr>", match[3])
        if not fees or match[1]:
            raise ValueError("changed tonnage columns")
        rate, minimum = map(text, fees.groups())
        if not re.fullmatch(MONEY + r"\^?|FREE", rate) or not re.fullmatch(MONEY + "|n/a", minimum):
            raise ValueError("unknown tonne or minimum price")
        row.update(per_tonne=rate, minimum=minimum)
    elif index == 2:
        if bool(match[1]) != label.startswith(("Gas Bottles", "Batteries", "Solar photovoltaic")):
            raise ValueError("unexpected household or component split")
        fees = re.fullmatch(cell + "</tr>" + (r"\s*<tr>" + cell + "</tr>" if match[1] else ""), match[3])
        if not fees:
            raise ValueError("changed item columns or missing continuation")
        charges = list(map(text, fees.groups()))
        if match[1]:
            prefixes = ("Panels", "Inverters") if "photovoltaic" in label else ("Households", "Commercial")
            if not all(re.fullmatch(prefix + " - (?:" + MONEY + r"|FREE\*?)", charge)
                       for prefix, charge in zip(prefixes, charges)):
                raise ValueError("unverified item split")
        elif not re.fullmatch(MONEY, charges[0]):
            raise ValueError("unverified item charge")
        row["per_item"] = charges
    else:
        fees = re.fullmatch(cell + "</tr>", match[3])
        if not fees or match[1] or not re.fullmatch(MONEY + " per tonne PLUS optional " + MONEY
                                                    + " photographic evidence per load", text(fees[1])):
            raise ValueError("changed secure charge")
        row["charge"] = text(fees[1])
    phones = re.findall(r'<a href="tel:([0-9]+)">([^<]*)</a>', match[2])
    if any(text(n) and re.sub(r"\D", "", n) != target for target, n in phones):
        row["warning"] = "Printed telephone number differs from its link. Contact number unverified."
    return row


def waste_label(group):
    cell = re.search(r"<td\b[^>]*>(.*?)</td>", group, re.S)
    if not cell:
        return ""
    # The bold heading can be followed by instructions without a colon.
    heading = re.match(r"<strong>([^<>]+)</strong>", cell[1])
    return text(heading[1] if heading else cell[1]).rstrip(":")


def table(section, index):
    head = "".join("<th>" + h + "</th>" for h in HEADERS[index])
    match = re.fullmatch(r"(.*?)<table><thead><tr>" + head + r"</tr></thead><tbody>(.*?)</tbody></table>(.*)",
                         section.strip(), re.S)
    if not match or "<table" in match[1] + match[3]:
        raise ValueError("changed columns or tables in " + HEADINGS[index])
    before, body, after = match.groups()
    raw_rows = ROW.findall(body)
    if not raw_rows or ROW.sub("", body).strip() or len(raw_rows) != body.count("<tr"):
        raise ValueError("damaged table in " + HEADINGS[index])
    groups = []
    for raw in raw_rows:
        if groups and 'rowspan="2"' in groups[-1] and groups[-1].count("</tr>") == 1 and raw.count("<td") == 1:
            groups[-1] += raw
        else:
            groups.append(raw)
    rows, skipped = [], []
    names = [waste_label(group) for group in groups]
    counts = Counter(plain(name) for name in names)
    for number, (group, label) in enumerate(zip(groups, names), 1):
        try:
            row = prices(group, index)
            if counts[plain(label)] > 1:
                raise ValueError("Duplicate waste type")
            rows.append(dict(row, waste_label=label))
        except ValueError as exc:
            skipped.append(f"{HEADINGS[index]} entry {number} ({label or 'unnamed'}): {exc}")
    labels = [name.casefold() for name in names]
    missing = []
    for name in BASELINE[index]:
        if not any(label.startswith(name.casefold()) for label in labels):
            missing.append(name)
    return rows, skipped, missing, before, after


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page or page.count("<table") != 4
            or re.search(r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)|pagination|>Load more""", page, re.I)):
        raise ValueError("incomplete or different fee schedule")
    if "<!--" in page or '<div class="content-page-content" data-article-content>' not in page:
        raise ValueError("missing fee content")
    prefix, rest = page.split('<div class="container text-block">')
    block, _ = rest.split("</div>", 1)
    wrappers = "".join(re.findall(r"<(?:html|body|main|article)\b[^>]*>", prefix))
    wrapper = prefix.rsplit('<div class="content-page-content" data-article-content>', 1)[-1]
    if re.search(r'<(?:p|strong|em|br)\s+[^>]*>|<(?:span|div|ul|li)\b', ROW.sub("", block), re.I):
        raise ValueError("unexpected markup around fee conditions")
    if HIDDEN.search(wrappers + wrapper + ROW.sub("", block)) or "\ufffd" in ROW.sub("", block):
        raise ValueError("withdrawn or unreadable fee conditions")
    sections = re.split(r"<h2>(.*?)</h2>", block)
    if sections[1::2] != HEADINGS:
        raise ValueError("changed fee sections")
    year = today.year if today.month >= 7 else today.year - 1
    period = f"{year}/{(year + 1) % 100:02d}"
    intro = text(sections[0].replace("</p>", " "))
    if f"fees and charges are for {period} and include GST." not in intro or "A minimum charge applies to most loads." not in intro:
        raise ValueError("cannot confirm current financial year, GST and minimum charges")
    rows, skipped, missing, notes = [], [], [], []
    for i, section in enumerate(sections[2:9:2]):
        valid, issues, absent, before, after = table(section, i)
        rows.extend(valid)
        skipped.extend(issues)
        missing.extend(absent)
        notes.extend(text(n) for n in (before, after) if text(n))
    levy, payment = sections[-3], sections[-1]
    notes.extend([text(levy), text(payment.replace("</p>", " "))])
    if (len(notes) != 6 or not notes[0].startswith("^") or "Conditions apply" not in notes[0]
            or "per item" not in notes[1] or "mixed load" not in notes[1] or not notes[2].startswith("*")
            or "Domestic quantities" not in notes[2] or "fact sheets" not in notes[3]
            or period not in notes[4] or "Additional charges" not in notes[5] or not rows):
        raise ValueError("incomplete charges or conditions")
    return period, rows, skipped, missing, notes


ALIASES = {
    "batteries lead acid/car": ("battery", "car battery", "car batteries",
                               "lead acid battery", "lead acid batteries"),
    "garden organics": ("green waste", "garden waste"),
    "electrical waste (e waste)": ("ewaste", "electronic waste"),
}


def matches(rows, term):
    """Put direct label matches before incidental mentions such as exclusions."""
    direct, mentions = [], []
    for row in rows:
        label = plain(row["waste_label"])
        if term in label or any(label.startswith(prefix) and term in terms for prefix, terms in ALIASES.items()):
            direct.append(row)
        elif term in plain(row["waste_type"]) or any(term in plain(price) for price in row.get("per_item", [])):
            mentions.append(row)
    return direct + mentions


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--waste", help="substring of the waste description or item price label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.waste or "")
        if args.waste is not None and not term:
            raise ValueError("Supply nonblank waste text")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"newcastle.nsw.gov.au"}, timeout=16, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirected away from the requested page")
        page = raw.decode("utf-8", "replace")
        period, rows, skipped, missing, notes = parse(page, datetime.now(ZoneInfo("Australia/Sydney")))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              "Cannot access Summerhill schedule", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Summerhill schedule: {exc}", meta)
    selected = matches(rows, term)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=period)
    meta.update(total=len(rows) + len(skipped), returned=len(selected), partial=bool(skipped or missing),
                missing_or_renamed=missing, skipped=skipped,
                skipped_count=len(skipped), paging_complete=True, conditions=notes,
                scope="Summerhill fee tables. AUD assumed, GST included. Minimum charge applies to most loads. "
                      "No quote or assurance of acceptance. Check special conditions with Council.")
    if not selected:
        if skipped or missing:
            return error_envelope(6, "Cannot verify a match in the incomplete schedule.", meta)
        return error_envelope(2, "No verified waste description or item price matches.", meta)
    return result_envelope(selected, meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, *m.get("skipped", []), *m.get("missing_or_renamed", []), file=sys.stderr)
    else:
        print(LICENCE, URL, m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["scope"])
        if m["missing_or_renamed"]:
            print("Partial, missing or renamed:", ", ".join(m["missing_or_renamed"]))
        for issue in m["skipped"]:
            print("Partial:", issue)
        for row in doc["results"]:
            print(row["section"], row["waste_type"], sep=" | ")
            if "per_tonne" in row:
                print("  Per tonne", row["per_tonne"], "| minimum", row["minimum"])
            elif "per_item" in row:
                print("  Per item", " | ".join(row["per_item"]))
            else:
                print(" ", row["charge"])
            if "warning" in row:
                print(" ", row["warning"])
        print("Schedule notes", *m["conditions"], sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
