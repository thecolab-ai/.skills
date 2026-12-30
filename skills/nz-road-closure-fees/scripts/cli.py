#!/usr/bin/env python3
"""Read one NZ council's temporary road closure fees."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "waitaki": ("Waitaki District Council",
        "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Roads-and-Footpaths"),
    "mackenzie": ("Mackenzie District Council",
        "https://www.mackenzie.govt.nz/services/roading-and-transport/roading-fees-and-charges"),
    "manawatu": ("Manawatū District Council",
        "https://www.mdc.govt.nz/services/fees-and-charges/roading-fees"),
    "otorohanga": ("Ōtorohanga District Council",
        "https://www.otodc.govt.nz/about-council/fees-and-charges"),
}

NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|<a\b[^>]*\bhref\s*=\s*['"]?[^"'<>]*[?&](?:amp;)?(?:start|page)="""
    r"|<a\b[^>]*>\s*Next(?: Page)?\s*</a>", re.I)


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def council_key(value):
    term = plain(value)
    for key, (owner, _) in SOURCES.items():
        full = plain(owner)
        if term in (key, full, full.removesuffix(" council"), full.removesuffix(" district council")):
            return key
    return term


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period temporary road closure schedule. Fees unknown.")


def unavailable(raw):
    return re.search(r"<(?:del|s|strike|template|script|style)\b|line-through|\ufffd|\shidden\b"
                     r"|class\s*=\s*[^>]*\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden", raw, re.I)


def conditions_text(raw):
    require(not unavailable(raw))
    return clean(raw)


def table(block, header):
    require(block.count("<table") == block.count("</table>") == 1)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    require(len(rows) > 1 and len(rows) == block.count("<tr") == block.count("</tr>"))
    # Check the shared table and section markup separately from individual rows.
    require(not unavailable(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S)))
    require(not unavailable(rows[0]) and not re.search("rowspan|colspan", rows[0], re.I))
    require([conditions_text(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] == header)
    require(rows[0].count("<th") == len(header) and "<td" not in rows[0])
    return rows[1:]


def modified(page, today):
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    value = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(value.tzinfo is not None and value.astimezone(NZ).date() <= today)
    return value.astimezone(NZ).date().isoformat()


def select(page, needle):
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>"))
    block, = [t for t in tables if plain(needle) in plain(clean(t))]
    return block


MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}"


def positioned_entries(rows):
    # A zero span continues through the table, including section headings.
    end = 0
    for i, row in enumerate(rows):
        for span in re.findall(r"""\browspan\s*=\s*['"]?\s*\+?([0-9]+)""", html.unescape(row), re.I):
            n = int(span)
            if n != 1:
                end = max(end, i+n if n else len(rows))
        cells = [clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        label = cells[0] if cells else ""
        valid = (i >= end and not unavailable(row) and "colspan" not in row.lower()
                 and len(cells) == len(re.findall(r"<t[dh]\b", row, re.I)) == 2
                 and len(re.findall(r"</t[dh]>", row, re.I)) == 2)
        yield label, cells[1] if valid else None, i < end


def entries(rows):
    for label, amount, _ in positioned_entries(rows):
        yield label, amount


def waitaki(page, period):
    title = "Temporary road closures - Events"
    rows = table(select(page, title), ["Activity", "Basis for charge", f"{period} charges (incl GST)"])
    start, = [i for i, row in enumerate(rows) if plain(clean(row)).startswith(plain(title))]
    end, = [i for i, row in enumerate(rows) if clean(row).startswith("Overweight / over dimension")]
    require(start < end and not any("rowspan" in row.lower() for row in rows[:start]))
    group = rows[start:end]
    first = re.match(r'\s*<tr\b[^>]*>\s*(<td rowspan="([0-9]+)"[^>]*>.*?</td>)', group[0], re.S)
    require(first and plain(conditions_text(first[1])) == plain(title) and "colspan" not in first[1])
    title = clean(first[1])
    span = int(first[2])
    require(0 < span <= len(group))
    group[0] = group[0].replace(first[1], "", 1)
    late = "Temporary road closures late applications - Events"
    multiple = "Multiple road closures"
    specs = {"Private/commercial events (single)": MONEY, "Public events (single)": MONEY,
             multiple: r"Base Fee \+ " + MONEY + " / extra road", late: r"Base Fee\(s\) \+ " + MONEY}
    items = []
    late_rows = set()
    for i, row in enumerate(group):
        if plain(clean(row)).startswith(plain(late)):
            # The late fee is a separate activity with a blank middle cell.
            middle = r'<td(?: class="")?>(?:\s|&nbsp;)*</td>'
            cells = list(re.finditer(r"<td\b[^>]*>.*?</td>", row, re.S))
            if len(cells) == 3 and re.fullmatch(middle, cells[1][0]):
                group[i] = row[:cells[1].start()] + row[cells[1].end():]
                late_rows.add(i)
    for i, (label, amount) in enumerate(entries(group)):
        key = late if plain(label) == plain(late) else label
        if (key == late and (i < span or i not in late_rows)) or (key != late and i >= span):
            amount = None
        if plain(label).startswith(plain(multiple)):
            key = multiple
            extra = re.fullmatch(r"Multiple road closures \(Base fee \+ (\$[0-9]+) / extra each additional road to be closed\)", label)
            if not extra or amount != f"Base Fee + {extra[1]}.00 / extra road":
                amount = None
        items.append((key, label, amount))
    return [(title, "", specs, items)], "GST inclusive. The late application cut-off is not given here."


def mackenzie(page, period):
    title = "Temporary Road Closures"
    rows = table(select(page, title), [title, f"Fees {period}"])
    specs = {
        "Temporary road closure costs (prior to 42 days’ notice period) - base fixed fee plus disbursements":
            "Base " + MONEY + r" \+ disbursements",
        "Application fee for Temporary Road closure for event and/or group of roads (prior to 42 days’ notice period)":
            r"Base fee \+ " + MONEY,
        "Temporary road closure costs – late applications (less than 42 days’ notice period). "
        "This does not include advertising and traffic management; these are the event organisers or contractor’s cost.": MONEY,
        "External Advertising": "Actual cost", "Damage Assessment Inspection": "Actual cost",
    }
    return [(title, "", specs, [(k, k, v) for k, v in entries(rows)])], "GST treatment unspecified here."


def manawatu(page, period):
    rows = table(select(page, "Fee Description"), ["Fee Description", f"Fee ($) {period}"])
    key = "Temporary Road Closure Public Notification"
    items = [(k, k, v) for k, v in entries(rows) if "road closure" in k.casefold()]
    return [("Public notification", "", {key: "At cost"}, items)], "Notification only. GST treatment unspecified here."


def otorohanga(page, year):
    title = "Temporary Road Closure"
    block, = re.findall(r"<p>Temporary Road Closure Fees and Charges approved for (.*?)</table>", page, re.S)
    intro, body = block.split("<table")
    dates = f"1 July {year} to 30 June {year+1}."
    require(conditions_text(intro) == dates + " All fees and charges are inclusive of GST (except as noted *).")
    rows = table("<table" + body + "</table>", [title, "Fee (incl GST)"])
    shared = {"Plus Bond - Can be waived at the discretion of the Group Manager Engineering or designate": MONEY,
              "External Advertising": "Actual Costs",
              "Repairs (and repair work will be quoted and first deducted from the bond)": "Actual Costs"}
    sections = {
        "Approved Community Events – Local Roads": {"Application Fee": "No Charge", "External Advertising": "Actual Costs"},
        "Other Events – Sealed Roads": {"Application fee for administering the road closure": MONEY, **shared},
        "Other Events – Unsealed Roads": {"Application fee for administering road closure and damage assessment": MONEY, **shared},
    }
    headings = {plain(heading): specs for heading, specs in sections.items()}
    groups = []
    # A displaced heading or condition makes that section unreliable even
    # after the span itself ends. The source has a single row group.
    require(body.lower().count("<tbody") <= 1)
    for row, (label, amount, shifted) in zip(rows, positioned_entries(rows)):
        if 'class="feesubheading"' in row:
            affected = shifted
            heading = conditions_text(row)
            require(plain(heading) in headings and 'colspan="2"' in row)
            groups.append([heading, "", headings[plain(heading)], []])
        elif 'class="feenote"' in row:
            require(groups and not groups[-1][1] and not groups[-1][3])
            affected = affected or shifted
            note = conditions_text(row)
            if len(groups) == 1:
                require("non commercial, not for profit" in plain(note) and "annually for 3 years" in note)
            else:
                require("Each application considered on its merits" in note)
            groups[-1][1] = note
        else:
            require(groups and groups[-1][1])
            groups[-1][3].append((label, label, None if affected else amount))
    require([plain(g[0]) for g in groups] == list(headings) and all(g[1] for g in groups))
    return groups, "GST inclusive except where marked *."


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page)
    require(page.count("</html>") == 1 and not NEXT_LINK.search(page))
    visible = re.sub(r"<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    require(not re.search(r"service (?:temporarily )?unavailable|down for maintenance|failed to load|unable to load",
                          clean(visible), re.I))
    year = today.year - (today.month < 7)
    period = f"{year}/{str(year+1)[-2:]}"
    if council == "otorohanga":
        groups, note = otorohanga(page, year)
    else:
        groups, note = {"waitaki": waitaki, "mackenzie": mackenzie, "manawatu": manawatu}[council](page, period)
    updated = modified(page, today) if council in ("manawatu", "mackenzie") else None
    fees, skipped = [], []
    for heading, terms, specs, items in groups:
        # Compare labels across punctuation styles. Keep prices and display text verbatim.
        keys = {plain(k): k for k in specs}
        # A minus before the notice period changes the number, unlike a dash between words.
        items = [(keys.get(plain(k), k), label, None if re.search(r"[-\u2010-\u2015\u2212]\s*\d", label) else amount)
                 for k, label, amount in items]
        counts = Counter(k for k, _, _ in items)
        for i, (key, label, amount) in enumerate(items, 1):
            if key not in specs or counts[key] != 1 or not re.fullmatch(specs[key], amount or ""):
                skipped.append(f"{heading} row {i} / {label or 'unknown charge'}")
            else:
                fees.append(dict(section=heading, conditions=terms or None, charge=label, fee_nzd=amount))
        if len(items) < len(specs):
            skipped.extend(f"{heading} missing / {k}" for k in specs if not counts[k])
    require(fees)
    return fees, skipped, period, updated, note


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=council_key, help="short or full council name")
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["waitaki"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000, expect_json=False)
        expected, actual = urlsplit(url), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
                or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        fees, skipped, period, updated, note = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. See reuse terms."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="Temporary road closure fees only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify temporary road closure fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m.get("latest_data", "date unknown"), "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        section = None
        for row in data["results"]:
            if row["conditions"] and row["section"] != section:
                print(row["section"], row["conditions"])
            section = row["section"]
            print(row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
