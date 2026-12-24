#!/usr/bin/env python3
"""Read urban Tasman or standard domestic Whangārei metered water prices."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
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


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(markup):
    markup = markup.replace("<sup>3</sup>", "³")
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or stale water rate schedule. Prices unknown.")


def tasman(page, year, today):
    period = f"{year}/{year + 1}"
    require("How rates are set" in page and f"Funding Impact Statement including rating maps {year}-{str(year+1)[2:]}" in clean(page))
    periods = re.findall(r"(\d{4}/\d{4}) rate \(GST inc\)", clean(page), re.I)
    require(periods and set(periods) == {period})
    stamp, = re.findall(r'Last modified: <time[^>]*>([^<]+)</time>', page)
    modified = datetime.strptime(stamp, "%d %b %Y, %H:%M").date()
    require(datetime(year, 6, 1).date() <= modified <= today)
    section, = re.findall(r"<h2>Urban water supply rates</h2>(.*?)<h3>Rural extensions to urban schemes</h3>", page, re.S)
    prices = re.fullmatch(
        r"All urban metered water connections \(except Motueka\) within the Tasman District pay a service charge rate of "
        + PRICE + r" per meter which is included on the rates invoice\. Motueka's service charge rate is "
        + PRICE + r" per meter which is included on the rates invoice\. "
        r"All urban metered water connections \(except Motueka\) within Tasman District are charged water at a rate of "
        + PRICE + r"/m³\. Motueka metered connections are charged at " + PRICE + r"/m³\.?", clean(section))
    require(prices and page.count("<h2>Urban water supply rates</h2>") == 1)
    rows = [dict(supply=area, service_charge_nzd=prices[i], nzd_per_m3=prices[i + 2])
            for i, area in enumerate(("Urban metered except Motueka", "Motueka metered"), 1)]
    return rows, dict(latest_data=modified.isoformat(), rates_year=period,
                      date_basis="Rates page last modified. Rating year from page context.",
                      conditions="Service charge per meter on rates invoice. Billing interval and GST treatment "
                                 "unspecified in the urban water section. Excludes rural extensions.")


def whangarei(page, year):
    period = f"{year}-{str(year+1)[2:]}"
    require(f"Water fees and charges Our fees and charges for the {period} financial year are provided below. "
            "All fees are stated as GST inclusive (unless otherwise stated)." in clean(page))
    table, = re.findall(r"Water consumption rates</h2>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
    require(page.count("Water consumption rates</h2>") == 1 and table.count("<tr") == table.count("</tr>") == 3
            and table.count("<td") == table.count("</td>") == 4 and table.count("<th ") == 2)
    rows = [[clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
            for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)]
    require([len(r) for r in rows] == [2, 2, 2] and rows[0] == ["", "Amount"]
            and rows[1][0] == "Water supply charge"
            and rows[2][0] == "Volumetric consumption charge – per m³ (standard domestic charge)")
    supply = re.fullmatch(PRICE, rows[1][1])
    rate = re.fullmatch(PRICE + " per m³", rows[2][1])
    require(supply and rate)
    return [dict(supply="Standard domestic", service_charge_nzd=supply[1], nzd_per_m3=rate[1])], dict(
        latest_data=period, rates_year=period, date_basis="Financial year. Last revision unknown.",
        conditions="GST inclusive unless otherwise stated. Water supply charge basis and frequency unspecified.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=lambda s: s.strip().casefold().replace("ā", "a"))
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["tasman"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
        require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
        today = datetime.now(NZ).date()
        year = today.year - int(today.month < 7)
        rows, dates = tasman(page, year, today) if args.council == "tasman" else whangarei(page, year)
        meta = provenance(url, owner, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(dates, currency="NZD", timezone="Pacific/Auckland", total=len(rows), returned=len(rows),
                    paging_complete=True)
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
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
