#!/usr/bin/env python3
"""Read Tasmania's recreational fishing licence fee schedules in AUD."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402


SOURCES = {
    "inland": ("www.ifs.tas.gov.au", "/the-rules/angling-licence", "Tasmanian Inland Fisheries Service"),
    "sea": ("fishing.tas.gov.au", "/recreational-fishing/recreational-sea-fishing-licences",
            "Department of Natural Resources and Environment Tasmania"),
}
LICENCE = "© Tasmanian Government. Non-commercial with credit unless otherwise authorised."
INLAND = {"One Season Licence": 6, "Five Season Licence": 4, "Short-term Licences": 3,
          "Other Fees": 4, "Whitebait": 2}
SEA = ("Standard Licence:", "Concession Licence:", "Adding a licence type")
PRICE = r"\$[0-9]+\.[0-9]{2}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    clean = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", value, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", clean)).replace("\u200b", "").split())


def section(body, start, end, checks):
    if body.count(start) != 1:
        raise ValueError(f"Missing or repeated {start}")
    part = body[body.index(start):]
    if end not in part or not all(word in part[:part.index(end)] for word in checks):
        raise ValueError(f"Missing conditions under {start}")
    return part[:part.index(end)].strip()


def cells(table, tag):
    return [text(x) for x in re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", table, re.S)]


def rows(table, count):
    found = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (re.search("rowspan|colspan", table) or len(found) != count or table.count("<tr") != count
            or table.count("<td") != table.count("</td>")):
        raise ValueError("Unexpected fee row count or structure")
    for row in found:
        fields = cells(row, "td")
        if not fields or not all(fields) or " ".join(fields) != text(row):
            raise ValueError("Incomplete fee row")
        yield fields


def inland(page, body, tables):
    (start, end), = re.findall(r"The full price list for the (\d{4})-(\d\d) season", body)
    year = int(start)
    if int(end) != (year + 1) % 100 or len(tables) != len(INLAND):
        raise ValueError("Check inland licence season or table count")
    notes = section(body, "When and where do I need an angling licence?", "No fee for junior angling licences",
                    ["separate licence for whitebait", "under 14", "Seniors Card", "Health Care Cards",
                     "do not qualify", "1 August to 31 July"])
    entries = []
    if re.findall(r"<h4>([^<]+)</h4>\s*<table\b", page) != list(INLAND):
        raise ValueError("Unexpected fee table order")
    for (heading, count), table in zip(INLAND.items(), tables):
        header, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
        data, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        expected = ["Fee type" if heading == "Other Fees" else "Licence type"]
        expected += ["1 Rod", "2 Rods"] if heading not in ("Other Fees", "Whitebait") else ["Fee"]
        if (header.count("<tr") != 1 or header.count("</tr>") != 1 or cells(header, "th") != expected
                or table.count("<td") != data.count("<td")):
            raise ValueError("Changed fee columns")
        labels = set()
        for label, *prices in rows(data, count):
            if (label in labels or len(prices) != len(expected) - 1
                    or any(p != "No Fee" and not re.fullmatch(PRICE, p) for p in prices)):
                raise ValueError("Duplicate or incomplete licence fee")
            labels.add(label)
            entries.append(dict(group=heading, category=label, charges=dict(zip(expected[1:], prices))))
    return date(year, 8, 1), date(year + 1, 7, 31), notes, entries


def sea(body, tables):
    (start, end, expiry), = re.findall(
        r"current licensing year is 1 November (\d{4}) - 31 October (\d{4}) ?\. "
        r"Licences are valid from the date of purchase until 31 October (\d{4})\.", body)
    if int(end) != int(start) + 1 or end != expiry or "Licence fees Standard Licence:" not in body:
        raise ValueError("Unexpected sea licence dates or fee heading")
    validity = section(body, "Licences are valid from", "OR:", ["Short term licences"])
    notes = section(body, "What fishing requires a licence?", "Freshwater fishing",
                    ["rod and line", "Lobster", "Abalone", "Scallop", "Graball", "Mullet", "Beach Seine",
                     "Set Line", "*not available to children", "Aboriginal fishers", "Unique Identifying Code"])
    if notes.count("*") != 7:
        raise ValueError("Changed age notes")
    fee_table, = [t for t in tables if "Standard Licence:" in text(t)]
    entries = []
    for prefix, (category, charges) in zip(SEA, rows(fee_table, 3)):
        adding = prefix.startswith("Adding")
        if (not category.startswith(prefix) or charges.count("$") != (3 if adding else 4)
                or len(re.findall(PRICE + r"(?!\d)", charges)) != charges.count("$")
                or (adding and "after initial purchase" not in category)
                or (not adding and "Each additional licence type" not in charges)
                or (prefix.startswith("Concession") and "Health Care Card holders are not eligible" not in category)):
            raise ValueError("Changed marine licence charges or conditions")
        entries.append(dict(group="Licence fees", category=category, charges={"Fee": charges}))
    return date(int(start), 11, 1), date(int(end), 10, 31), validity + " " + notes, entries


def lookup(mode, page, today):
    if "</html>" not in page or "\ufffd" in page or empty_page.next_page(page):
        raise ValueError("Incomplete or unexpected page")
    tables = re.findall(r"<table(.*?)</table>", page, re.S)
    if page.count("<table") != len(tables):
        raise ValueError("Incomplete fee table")
    body = text(page)
    first, last, notes, entries = inland(page, body, tables) if mode == "inland" else sea(body, tables)
    warning = "Page revision date unknown. Licence period does not establish open fishing dates or eligibility."
    if not first <= today <= last:
        warning += " Outside published licence year. Current fees unknown."
    return entries, dict(latest_data=first.isoformat(), licence_year_end=last.isoformat(),
                         conditions=notes, warning=warning, currency="AUD", paging_complete=True,
                         total=len(entries), returned=len(entries))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    source = "inland"
    try:
        args = parser.parse_args(argv)
        source = args.schedule
        host, path, owner = SOURCES[source]
        url = f"https://{host}{path}"
        page = nzfetch.fetch_text(url, allowed_hosts=[host], timeout=12, max_bytes=500_000, same_page=True)
        entries, extra = lookup(source, page, datetime.now(ZoneInfo("Australia/Hobart")).date())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        host, path, owner = SOURCES[source]
        message = f"Licence fees unknown. Check the schedule and source: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(f"https://{host}{path}", owner, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(url, owner, licence=LICENCE)
    meta.update(extra)
    if args.json:
        print(json.dumps(result_envelope(entries, meta), ensure_ascii=False))
    else:
        print(owner, url, "retrieved", meta["retrieved_at"], LICENCE)
        print(len(entries), "entries in AUD | licence year", meta["latest_data"], "to", meta["licence_year_end"])
        print(meta["warning"])
        print(meta["conditions"])
        for row in entries:
            print(row["group"], row["category"], *(f"{k} {v}" for k, v in row["charges"].items()), sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
