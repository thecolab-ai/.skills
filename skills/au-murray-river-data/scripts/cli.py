#!/usr/bin/env python3
"""Read the River Murray system site list with individual observation times."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "riverdata.mdba.gov.au"
URL = f"https://{HOST}/list-view"
OWNER = "Murray–Darling Basin Authority"
LICENCE = "© Murray–Darling Basin Authority, River Murray Data. CC BY 4.0 unless otherwise stated."
NOTE = ("Provisional uncorrected field data, unsuitable for flood information. Times in UTC. "
        "Water levels may have different gauge datums. No forecasts or alert details. Check site links.")
HEADERS = ("nothing", "field-site-name", "field-river-name", "field-riverlevel-value", "field-discharge-value",
           "field-reservoir-volume-value", "field-water-temperature-value", "field-conductivity-at-25-deg-val",
           "field-gates-open-value")
COLUMNS = [f"view-{key}-table-column" for key in HEADERS]
UNITS = {"water_level": "m", "flow": "ML/d", "volume": "GL", "temperature": "°C", "salinity": "μS/cm"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape("".join(cell.itertext())).split())


def withdrawn(element):
    return element.tag in ("s", "del", "strike") or "line-through" in element.get("style", "").lower()


def reading(cell, unit, now, zone):
    times = cell.findall(".//time")
    values = [e for e in cell.iter("div") if "data-value" in e.get("class", "").split()]
    if len(values) != 1 or any(withdrawn(e) for e in cell.iter()):
        raise ValueError("Missing or withdrawn value")
    label = clean(values[0])
    if not times and label == "N/M":
        return dict(value=None, unit=unit, updated_utc=None, recency="not measured")
    if len(times) != 1:
        raise ValueError("Unverified timestamp")
    stamp = times[0].get("datetime", "")
    when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if when.astimezone(zone).strftime("%d/%m/%Y %H:%M") != clean(times[0]):
        raise ValueError("Conflicting timestamps")
    match = re.fullmatch(r"(-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?)\s*" + re.escape(unit), label)
    if not match:
        raise ValueError("Unknown format or unit")
    age = now - when
    if age < timedelta():
        return dict(value=None, unit=unit, updated_utc=stamp, recency="future timestamp, value withheld")
    recency = "72h or older" if age >= timedelta(hours=72) else "over 24h" if age > timedelta(hours=24) else "within 24h"
    value = float(match[1].replace(",", ""))
    if not math.isfinite(value):
        raise ValueError("Non-finite measurement")
    return dict(value=value, unit=unit, updated_utc=stamp, recency=recency)


def site(line, now, zone):
    if len(line) < 4 or any(c.tag != "td" or c.get("rowspan", "1") != "1" for c in line):
        raise ValueError("Unverified site cells")
    if withdrawn(line) or any(withdrawn(e) for cell in line[:3] for e in cell.iter()):
        raise ValueError("Withdrawn site information")
    name, river = clean(line[1]), clean(line[2])
    links = line[1].findall(".//a")
    path = links[0].get("href", "") if len(links) == 1 else ""
    if not name or not river or not re.fullmatch(r"/list-view/[a-z0-9-]+", path):
        raise ValueError("Missing site information")
    icons = [e.get("src", "").split("/")[-1] for e in line[0].iter("img")]
    types = set(icons) - {"forecast.svg", "alert.svg"}
    if len(types) != 1 or not types <= {"storage.svg", "weir.svg", "gauge.svg", "barrage-gates.svg"}:
        raise ValueError("Unverified site flags")
    kind = types.pop().removesuffix(".svg")
    row = dict(site=name, river=river, url=f"https://{HOST}{path}", kind=kind,
               alert_flag="alert.svg" in icons, forecast_flag="forecast.svg" in icons, readings={})
    if kind == "barrage-gates":
        if len(line) != 5 or line[3].get("colspan") != "5" or clean(line[4]):
            raise ValueError("Unknown barrage layout")
        if any(withdrawn(e) for e in line[3].iter()):
            raise ValueError("Withdrawn gate count")
        gates = re.fullmatch(r"(\d+) Gates / (\d+) Gates", clean(line[3]))
        if not gates or int(gates[1]) > int(gates[2]) or line[3].find(".//time") is not None:
            raise ValueError("Unknown gate count")
        row["gates"] = dict(open=int(gates[1]), total=int(gates[2]), updated_utc=None, recency="unknown")
        return row
    if ([c.get("headers") for c in line] != COLUMNS or any(c.get("colspan", "1") != "1" for c in line)
            or clean(line[8]) != "Not measured"):
        raise ValueError("Unverified column positions")
    if kind in ("storage", "weir") or name in {"Echuca Wharf", "Peechelba", "Swan Hill", "Murray Bridge"}:
        row["level_datum"] = "Australian Height Datum"
    else:
        row["level_datum"] = "Not specified per site, generally local gauge"
    for key, cell in zip(UNITS, line[3:8]):
        try:
            row["readings"][key] = reading(cell, UNITS[key], now, zone)
        except ValueError:
            row["readings"][key] = dict(value=None, unit=UNITS[key], updated_utc=None, recency="unverified")
    return row


def parse(page, now, zone):
    page = visible_html(page)
    if ("</html>" not in page or re.search(r"""\brel\s*=\s*(?:['"][^'"]*?\b)?next\b""", page, re.I)
            or re.search(r"""<a\b[^>]*\shref\s*=\s*['"]?\?page=\d+|class=['"][^'"]*\bpager\b""", page, re.I)):
        raise ValueError("Truncated or paginated site list")
    table, = re.findall(r"<table\b.*?</table>", page, re.S)
    if re.findall(r'<th\b[^>]*\bid="([^"]+)"', table) != COLUMNS:
        raise ValueError("Changed site table columns")
    body, = re.findall(r"<tbody>.*?</tbody>", table, re.S)
    rows, skipped, seen = [], [], set()
    body = re.sub(r"<img ([^>]*?)/?>", r"<img \1/>", body.replace("&", "&amp;"))
    tbody = ET.fromstring(body)
    if (tbody.text or "").strip() or any((line.tail or "").strip() for line in tbody):
        raise ValueError("Unexpected content between site rows")
    for pos, line in enumerate(tbody, 1):
        try:
            if line.tag != "tr" or "\ufffd" in clean(line):
                raise ValueError("Damaged row")
            row = site(line, now, zone)
            if row["url"] in seen:
                raise ValueError("Duplicate site")
            rows.append(row)
            seen.add(row["url"])
        except ValueError as exc:
            skipped.append(dict(position=pos, site=clean(line[1]) if len(line) > 1 else None, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable sites")
    return rows, skipped


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return raw.decode("utf-8-sig")


def matches(row, term):
    river = plain(row["river"])
    if term in river or term in (f"river {river}", f"{river} river"):
        return True
    # Keep substring searches, but distinguish Lock 1 from Lock 10.
    site_name = plain(row["site"])
    if re.fullmatch(r"lock \d+", term):
        return re.search(r"\b" + re.escape(term) + r"\b", site_name) is not None
    return term in site_name


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Case-insensitive text in a site or river name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.search or "")
        if args.search is not None and not term:
            raise InputError("Supply a nonempty site or river name")
        zone = ZoneInfo("Australia/Sydney")
        page = fetch(URL)
        if not page.strip():
            raise nzfetch.FetchError("MDBA returned an empty page. Try again later from a home connection.")
        now = datetime.now(timezone.utc)
        rows, skipped = parse(page, now, zone)
        selected = [r for r in rows if matches(r, term)]
        missing = [dict(site=r["site"], field=k, reason=v["recency"]) for r in rows
                   for k, v in r["readings"].items() if v["value"] is None and v["recency"] != "not measured"]
        times = [v["updated_utc"] for r in selected for v in r["readings"].values() if v["value"] is not None]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=max(times, default=None))
        meta.update(total=len(rows) + len(skipped), matched=len(selected), paging_complete=True,
                    partial=bool(skipped or missing), skipped_count=len(skipped), skipped=skipped,
                    withheld=missing, notice=NOTE)
        if not times and selected and not any("gates" in r for r in selected):
            raise ValueError("No verifiable measurements for matched sites")
        if not selected and skipped:
            raise ValueError("No verified match in incomplete site table")
        elif not selected:
            raise InputError("No matching verified site." + (" Partial list." if meta["partial"] else ""))
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify MDBA list: {exc}", meta)


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"])
        print(meta["matched"], "of", meta["total"], "sites on one page")
        if meta["partial"]:
            print("Partial. Skipped:", meta["skipped"], "Withheld:", meta["withheld"])
        for r in data["results"]:
            print(r["site"], r["river"], r["kind"], r["url"], "ALERT FLAG" if r["alert_flag"] else "",
                  "FORECAST FLAG" if r["forecast_flag"] else "")
            if "gates" in r:
                print(" Gates open", r["gates"]["open"], "of", r["gates"]["total"], "update time unknown")
            else:
                print(" Level datum:", r["level_datum"])
            for key, v in r["readings"].items():
                print(" ", key, v["value"] if v["value"] is not None else "—", v["unit"],
                      v["updated_utc"] or "", v["recency"])
        print(OWNER, URL, "retrieved", meta["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
