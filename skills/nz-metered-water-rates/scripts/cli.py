#!/usr/bin/env python3
"""Read urban Tasman or standard domestic Whangārei metered water prices."""
import argparse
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
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-property/rates/how-rates-are-set"),
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Water-Fees"),
}
PRICE = r"\$([0-9]+\.[0-9]{2})"

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)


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


def clean(markup):
    # Keep a withdrawn amount from becoming a plain price when tags are removed.
    markup = re.sub(r"<(?:del|s|strike)\b[^>]*>", " [withdrawn] ", markup, flags=re.I)
    markup = markup.replace("<sup>3</sup>", "³")
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or stale water rate schedule. Prices unknown.")


def tasman(page, year, today):
    period = f"{year}/{year + 1}"
    require("How rates are set" in page and
            plain(f"Funding Impact Statement including rating maps {year}-{str(year+1)[2:]}") in plain(clean(page)))
    periods = re.findall(r"(\d{4}/\d{4}) rate \(GST inc\)", clean(page), re.I)
    require(periods and set(periods) == {period})
    stamp, = re.findall(r'Last modified: <time[^>]*>([^<]+)</time>', page)
    modified = datetime.strptime(stamp, "%d %b %Y, %H:%M").date()
    require(datetime(year, 6, 1).date() <= modified <= today)
    section, = re.findall(r"<h2>Urban water supply rates</h2>(.*?)<h3>Rural extensions to urban schemes</h3>", page, re.S)
    # A repeated paragraph could otherwise be swallowed by a damaged price field.
    require("line-through" not in section.lower())
    section = clean(section)
    require(section.count("per meter which is included on the rates invoice.") == section.count("/m³") == 2)
    prices = re.fullmatch(
        r"All urban metered water connections \(except Motueka\) within the Tasman District pay a service charge rate of"
        r" (.*?)per meter which is included on the rates invoice\. Motueka['’]s service charge rate is "
        r"(.*?)per meter which is included on the rates invoice\. "
        r"All urban metered water connections \(except Motueka\) within Tasman District are charged water at a rate of "
        r"(.*?)/m³\. Motueka metered connections are charged at (.*?)/m³\.?", section)
    require(prices and page.count("<h2>Urban water supply rates</h2>") == 1)
    rows, skipped = [], []
    for i, area in enumerate(("Urban metered except Motueka", "Motueka metered"), 1):
        service = re.fullmatch(PRICE, prices[i].strip())
        consumption = re.fullmatch(PRICE, prices[i + 2].strip())
        if service and consumption:
            rows.append(dict(supply=area, service_charge_nzd=service[1], nzd_per_m3=consumption[1]))
        else:
            skipped.append(area)
    require(rows)
    return rows, dict(latest_data=modified.isoformat(), rates_year=period, skipped_items=skipped,
                      date_basis="Rates page last modified. Rating year from page context.",
                      conditions="Service charge per meter on rates invoice. Billing interval and GST treatment "
                                 "unspecified in the urban water section. Excludes rural extensions.")


def amount_rows(table, expected):
    """Keep the label and amount in the same row, including the header."""
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(blocks) != expected or table.count("<tr") != expected or table.count("</tr>") != expected
            or len(re.findall(r"</?t[dh]\b", table)) != expected * 4
            or re.search(r"(?:row|col)span|line-through", table, re.I)):
        return []
    rows = []
    for i, block in enumerate(blocks):
        tag = "td" if i else "th"
        cells = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.S)
        if len(cells) != 2:
            return []
        rows.append([clean(c) for c in cells])
    return rows


def whangarei(page, year):
    period = f"{year}-{str(year+1)[2:]}"
    require(plain(f"Water fees and charges Our fees and charges for the {period} financial year are provided below. "
            "All fees are stated as GST inclusive (unless otherwise stated).") in plain(clean(page)))
    table, = re.findall(r"Water consumption rates</h2>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
    rows = amount_rows(table, 3)
    require(page.count("Water consumption rates</h2>") == 1 and rows and rows[0] == ["", "Amount"]
            and rows[1][0] == "Water supply charge"
            and plain(rows[2][0]) == plain("Volumetric consumption charge – per m³ (standard domestic charge)"))
    supply = re.fullmatch(PRICE, rows[1][1])
    rate = re.fullmatch(PRICE + " per m³", rows[2][1])
    require(supply and rate)
    meta = dict(skipped_items=[], latest_data=period, rates_year=period,
                date_basis="Financial year. Last revision unknown.",
                conditions="GST inclusive unless otherwise stated. Water supply charge basis and frequency unspecified.")

    if "Special meter reading</h2>" in page:
        sections = re.findall(r"Special meter reading</h2>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
        label = "For special meter readings requested by customers for each meter reading outside the normal reading cycle"
        table = sections[0] if len(sections) == page.count("Special meter reading</h2>") == 1 else ""
        reading = amount_rows(table, 2)
        amount = re.fullmatch(PRICE, reading[1][1]) if reading else None
        if amount and reading[0] == ["", "Amount"] and reading[1][0] == label:
            meta["special_meter_reading"] = dict(item=label, amount_nzd=amount[1])
        else:
            meta["skipped_items"].append("Special meter reading")
    return [dict(supply="Standard domestic", service_charge_nzd=supply[1], nzd_per_m3=rate[1])], meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=plain)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["tasman"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
        if final != url:
            raise ValueError("Unexpected redirect")
        page = raw.decode("utf-8")
        require(page.count("</html>") == 1 and not NEXT_LINK.search(page))
        today = datetime.now(NZ).date()
        year = today.year - int(today.month < 7)
        rows, dates = tasman(page, year, today) if args.council == "tasman" else whangarei(page, year)
        meta = provenance(url, owner, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(dates, skipped=len(dates["skipped_items"]), currency="NZD", timezone="Pacific/Auckland",
                    total=len(rows), returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify water rates: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["rates_year"], "(NZ)")
        print(m["latest_data"], m["date_basis"], m["conditions"])
        print(m["total"], "supplies | NZD per m³ | Service charge NZD")
        for row in data["results"]:
            print(row["supply"], row["nzd_per_m3"], row["service_charge_nzd"], sep=" | ")
        if "special_meter_reading" in m:
            reading = m["special_meter_reading"]
            print(reading["item"], "NZD", reading["amount_nzd"])
        if m["skipped"]:
            print("Skipped", m["skipped"], *m["skipped_items"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
