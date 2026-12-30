#!/usr/bin/env python3
"""Read one make from NZ Autocar's all-brands price guide."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://nzautocar.co.nz/new-car-prices/?range=all"
OWNER = "NZ Autocar"
WARNING = ("NZD RRP includes GST. Offers are advertised only. Conditions, stock, on-road costs, "
           "exact revision date and current validity unknown. Keep end dates as printed. "
           "WLTP combined consumption and claimed EV range may differ from actual use.")
HEAD = "MODEL PRICE ENGINE kW Nm TRANS KG 0–100 EV RANGE CONS WLTP CO₂ DRIVE"
MONTHS = "January February March April May June July August September October November December".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def model_key(text):
    # Model codes such as CX-5 and RAV4 are often typed with different spacing.
    return re.sub(r"(?<=[a-z]) (?=\d)", "", plain(text))


def require(ok):
    if not ok:
        raise ValueError("Unexpected price guide")


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def price(cell):
    amount = r"\$[1-9]\d{0,2}(?:,\d{3})+"
    raw = text(cell)
    if raw == "POA":
        return None, None, None
    if re.fullmatch(amount, raw):
        require("<" not in cell)
        return int(raw[1:].replace(",", "")), None, None
    offer = re.fullmatch(rf"({amount}) ({amount}) (OFFER(?: · ends \d{{1,2}} [A-Z][a-z]{{2}}(?: \d{{4}})?)?)", raw)
    require(offer and '<s class="nz-price__was">' + offer[1] + '</s>' in cell
            and 'class="nz-price__now">' + offer[2] + '</span>' in cell)
    original = int(offer[1][1:].replace(",", ""))
    current = int(offer[2][1:].replace(",", ""))
    require(0 < current < original)
    return original, current, offer[3]


def filter_value(attrs, field, pattern):
    values = re.findall(rf'\sdata-{field}="([^"]*)"', attrs)
    if len(values) == 1 and re.fullmatch(pattern, values[0]):
        return values[0]
    return None


def variant(make, attrs, body):
    vid = re.search(r'data-vid="(NZA-\d+)"', attrs)
    tag = re.search(r'data-fuel="(ev|phev|hybrid|diesel|petrol|)"', attrs)
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", body, re.S)
    require(vid and tag and len(cells) == body.count("<td") == body.count("</td>") == 12
            and "colspan" not in body and "rowspan" not in body and text(body) == text(" ".join(cells)))
    link = re.match(r'<a href="(https://nzautocar.co.nz/vehicles/[-a-z0-9]+/)">([^<>]+)</a>', cells[0])
    fuel = tag[1] or None
    badge = {"ev": " EV", "phev": " PHEV", "hybrid": " HEV"}.get(fuel, "")
    require(link and text(link[2]) and text(cells[0]) == text(link[2]) + badge)
    rrp, offer, label = price(cells[1])
    require(('data-offer="1"' in attrs) == bool(label))
    engine, kw, torque, trans, kg, sprint, distance, cons, co2, drive = [
        None if text(c) == "—" else text(c) for c in cells[2:]]
    require(all(x is None or re.fullmatch(r"\d+(?:\.\d+)?", x) for x in (kg, sprint, distance, cons, co2)))
    require(all(x is None or x for x in (engine, kw, torque, trans, drive)) and (fuel or cons is None))
    return dict(make=make, variant=text(link[2]), id=vid[1], url=link[1], fuel=fuel,
                rrp_nzd=rrp, price_as_shown=text(cells[1]), offer_nzd=offer, offer_label=label,
                engine=engine, power_kw=kw, torque_nm=torque, transmission=trans, kerb_kg=kg,
                seconds_0_100_kmh=sprint, ev_range_km=distance, wltp_combined=cons,
                consumption_unit=("kWh/100km" if fuel == "ev" else "L/100km") if fuel else None,
                co2_g_km=co2, drive=drive, body_style=filter_value(attrs, "body", "[a-z]+(?:-[a-z]+)*"),
                seats=filter_value(attrs, "seats", r"[1-9]\d?"),
                braked_towing_kg=filter_value(attrs, "tow", r"\d+"),
                spare_tyre=filter_value(attrs, "spare", "[a-z]+(?:-[a-z]+)*"))


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    (month, year), = re.findall(r"Every New Car on Sale \(([A-Za-z]+) (\d{4})\) \| NZ Autocar</title>", page)
    period = f"{year}-{MONTHS.index(month) + 1:02d}"
    require("0001-01" <= period <= today.strftime("%Y-%m")
            and 'nz-range-tab--active">ALL BRANDS</span>' in page
            and "</html>" in page and "\ufffd" not in page
            and not re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", page, re.I))
    count = re.search(r'id="nz-prices-count"[^>]*>(\d+) models</span>', page)
    table, = re.findall(r'<table class="nz-prices-table"[^>]*>(.*?)</table>', page, re.S)
    require(count and page.count('id="nz-prices-count"') == 1
            and page.count("<table") == 1 and text(table.split("</thead>")[0]) == HEAD)
    legend = text(page.split("</table>")[-1])
    require("NZ$ RRP including GST" in legend and "L/100km" in legend and "kWh/100km" in legend)
    groups = re.findall(r'<tbody class="nz-brand"[^>]*>(.*?)</tbody>', table, re.S)
    if count[1] == "0" and "</thead>" in table and not table.split("</thead>", 1)[1].strip():
        require("nz-model-row" not in page
                and not re.search("unavailable|unable to load|maintenance|temporarily offline|server error",
                                  text(page), re.I))
        return [], period, []
    require(groups and len(groups) == table.count("<tbody") == table.count("</tbody>"))
    cars, skipped = [], []
    makes, ids = set(), set()
    for block in groups:
        header, *rows = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", block, re.S)
        title = re.fullmatch(r"(.+) (\d+) MODELS?", text(header[1]))
        require(title and 'class="nz-brand-row"' in header[0] and rows and len(rows) == int(title[2])
                and len(rows) + 1 == block.count("<tr") == block.count("</tr>"))
        make = title[1]
        require(make.casefold() not in makes)
        makes.add(make.casefold())
        for position, (attrs, body) in enumerate(rows, 1):
            require('class="nz-model-row"' in attrs)
            identifiers = re.findall(r'data-vid="(NZA-\d+)"', attrs)
            if len(identifiers) == 1:
                require(identifiers[0] not in ids)
                ids.add(identifiers[0])
            try:
                require(len(identifiers) == 1)
                cars.append(variant(make, attrs, body))
            except ValueError:
                cell = re.search(r"<td\b[^>]*>(.*?)</td>", body, re.S)
                name = text(cell[1]) if cell else ""
                ref = identifiers[0] if len(identifiers) == 1 else f"row {position}"
                skipped.append(f"{make} {name or 'variant'} ({ref})")
    require(cars and len(cars) + len(skipped) == int(count[1]) == page.count('class="nz-model-row"'))
    return cars, period, skipped


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("make", help="exact brand, e.g. Toyota")
    parser.add_argument("--model", help="substring of the variant name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="© Autocar Limited. All rights reserved.")
    try:
        args = parser.parse_args(argv)
        if not plain(args.make) or (args.model is not None and not plain(args.model)):
            raise Invalid("Supply non-blank make and model names")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"nzautocar.co.nz"}, timeout=15, max_bytes=3000000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")
                or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
            raise ValueError("Redirect changed the requested resource or parameters")
        page = raw.decode("utf-8")
        today = datetime.now(NZ).date()
        cars, period, skipped = parse(page, today)
        meta.update(provenance(URL, OWNER, latest_data=period), warning=WARNING)
        if period < today.strftime("%Y-%m"):
            meta["warning"] += " Older edition. Prices may have changed."
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unreadable variants: {', '.join(skipped)}."
        model = model_key(args.model)
        results = [c for c in cars if plain(args.make) == plain(c["make"])
                   and model in model_key(c["variant"])]
        if not cars:
            meta["warning"] += " No models listed. Availability and prices unknown."
        elif not results and skipped:
            raise ValueError("Unreadable variants may match")
        elif not results:
            raise Invalid("No matching make or variant in the guide. Check spelling and punctuation.")
        meta.update(total=len(results), guide_total=len(cars) + len(skipped), paging_complete=True,
                    timezone="Pacific/Auckland")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"NZ Autocar unavailable. Try a home connection. {exc}", meta,
                              retry_after=exc.retry_after)
    except (ValueError, IndexError):
        meta.pop("latest_data", None)
        return error_envelope(6, "Changed, incomplete or future NZ Autocar guide. Prices unknown.", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["latest_data"], "(NZ)", URL, "retrieved", meta["retrieved_at"])
        print(f'{meta["total"]} matches of {meta["guide_total"]} variants')
        print(meta["warning"])
        for car in data["results"]:
            print(car["make"], car["variant"], car["price_as_shown"], car["fuel"] or "fuel unknown")
            print("  Body", car["body_style"] or "unknown", "| seats", car["seats"] or "unknown",
                  "| braked towing (kg)", car["braked_towing_kg"] or "unknown",
                  "| spare tyre", car["spare_tyre"] or "unknown")
            print("  WLTP", car["wltp_combined"] or "unknown", car["consumption_unit"] or "",
                  "| CO₂", car["co2_g_km"] or "unknown", "g/km | EV range", car["ev_range_km"] or "unknown", "km")
            print(" ", car["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
