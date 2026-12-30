#!/usr/bin/env python3
"""Read Nelson CBD car park tables and meter rules."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def park_name(value):
    return re.sub(r"\bcarpark\b", "car park", plain(value))


url = "https://www.nelson.govt.nz/4infrastructure/3transport/parking/carparks-and-pay-by-plate-meters"
owner = "Nelson City Council"
LICENCE = "© Nelson City Council. Personal, non-commercial use only."
WARNING = ("Current tariff and vacancies unknown. "
           "Keep dated offers separate. Check signs and market exceptions. "
           "The FAQ and daily free hour may conflict on split periods. Do not infer extra time. "
           "Space counts are in source order. No allocation to entrances is inferred.")


def single(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1 or not hits[0].strip():
        raise ValueError(f"Missing or repeated {pattern[:36]}")
    return hits[0].strip()


def counts(value):
    numbers = value.split()
    if not numbers or not all(n.isdecimal() for n in numbers):
        raise ValueError("Invalid space count")
    return [int(n) for n in numbers]


def carpark(name, segment):
    details, sep, body = segment.partition("<table>")
    if not sep or body.count("</table>") != 1 or "<table" in body or clean(body.split("</table>")[1]):
        raise ValueError("Incomplete car park section")
    heading, values = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if len(re.findall(r"<tr\b", body, re.I)) != 2 or any(
            len(re.findall(r"<t[dh]\b", row, re.I)) != 5 for row in (heading, values)):
        raise ValueError("Unexpected car park rows or columns")
    labels = [clean(x) for x in re.findall(r"<td>(.*?)</td>", heading, re.S)]
    if labels != ["Charging hours", "Max. Parking", "Entrance", "Spaces", "Mobility Parks"]:
        raise ValueError("Car park headings changed")
    hours, limit, entrance, spaces, mobility = re.findall(r"<td>(.*?)</td>", values, re.S)
    lines = lambda x: [clean(s) for s in re.split(r"<br\s*/?>|<p>", x) if clean(s)]
    if not all(clean(x) for x in (hours, limit, entrance, details)) or "Pay-by-Plate" not in clean(details):
        raise ValueError("Incomplete charging hours, time limit, entrance or notes")
    return dict(name=name, charging_hours=clean(hours), maximum_parking=lines(limit),
                entrances=lines(entrance), spaces=counts(clean(spaces)),
                mobility_parks=counts(clean(mobility)), notes=clean(details))


def parse(page, query):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "�" in page
            or re.search(r"""\bhref\s*=\s*['"]?(?:[^<>"'\s]*/)?page/\d+\b|"""
                         r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=\d""", page, re.I)):
        raise ValueError("Incomplete or paginated page")
    # The site-wide alert has its own data-last-modified, unrelated to parking.
    modified = None
    stamps = re.findall(r'<html\b[^>]*\sdata-last-modified="([^"]+)"', page, re.I)
    if stamps:
        stamp, = stamps
        date = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", stamp))
        if date.tzinfo is None or date > nztime.now():
            raise ValueError("Invalid page timestamp")
        modified = date.astimezone(nztime.NZ).isoformat()
    content = single(r"<h1>Carparks and Pay-by-Plate Meters\s*</h1>(.*?)<h2>No parking in these locations", page)
    offers, standard = content.split("<h2>Free parking for the first hour")
    charges, rest = standard.split("<h2>Pay-by-plate parking meters FAQ")
    faq, rest = rest.split("<h2>Parking meter hours and time limits")
    limits, public = rest.split("<h2>Public Carparks</h2>")
    main, other = public.split("<p><strong>Other locations to park")
    dated = clean(offers[offers.index("<h2>"):]).strip(" -") if "<h2>" in offers else None
    basic = clean(charges.split("Resources to help")[0])
    fee = single(r"Parking fees [^.]*?\$[0-9.]+ per hour\.", basic)
    rules = clean(limits)
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", faq, re.S)]
    faq_notes = [p for p in paragraphs if re.search(r"PayWave|split into|mobility cards", p)]
    app_fees = [p[m.start():] for p in paragraphs if (m := re.search(r"PayMyPark charges?\s", p))]
    areas = single(r"Alternate parking areas all day at no charge\s*</p>(.*?)</ul>", other)
    alternate = [clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", areas, re.S)]
    reserved = []
    if "Reserved areas for licence to occupy" in other:
        section = single(r"Reserved areas for licence to occupy long-term car parking\s*</strong></p>\s*<ul>(.*?)</ul>", other)
        reserved = [clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)]
        if not reserved or not all(reserved) or len(reserved) != len(re.findall(r"<li\b", section)):
            raise ValueError("Incomplete reserved parking list")
    if (fee not in clean(faq) or "PayMyPark" not in basic or "once per day" not in rules
            or "holidays" not in rules or "Saturday" not in rules or not alternate
            or not all(any(k in note for note in faq_notes) for k in ("PayWave", "split into", "mobility cards"))):
        raise ValueError("Incomplete or changed parking rules")
    parts = re.split(r"<p><strong>([^<>]+ car ?park\b[^<>]*)</strong></p>", main, flags=re.I)
    if clean(parts[0]) or (len(parts) == 1 and main.strip()) or len(parts)//2 < public.count("<table"):
        raise ValueError("Unrecognised car park layout")
    rows, skipped = [], []
    for label, block in zip(parts[1::2], parts[2::2]):
        name = clean(label)
        try:
            rows.append(carpark(name, block))
        except ValueError as exc:
            skipped.append(dict(name=name, reason=str(exc)))
    if skipped and not rows:
        raise ValueError("No verifiable car parks")
    query = park_name(query)
    selected = [r for r in rows if query in park_name(r["name"])]
    if rows and not selected:
        if skipped:
            raise ValueError(f"No verified match. Skipped {len(skipped)}: {skipped}")
        raise InputError("No matching council car park")
    meta = provenance(url, owner, licence=LICENCE)
    meta.update(latest_data=modified, app_fees=app_fees, reserved_monthly_parking=reserved)
    meta.update(total=len(rows)+len(skipped), returned=len(selected), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=WARNING, currency="NZD",
                timezone="Pacific/Auckland", dated_notice=dated, standard_terms=basic, meter_rules=rules,
                faq_notes=faq_notes, alternative_free_areas=alternate)
    if not rows:
        meta["warning"] += " No public car parks listed. Availability unknown."
    return result_envelope(selected, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", help="Text in the car park name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.park is not None and not plain(args.park):
            raise InputError("Supply a car park name")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nelson.govt.nz"}, timeout=14)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        data = parse(page, args.park)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify Nelson car parks: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Page modified", meta["latest_data"] or "unknown", "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        for row in data["results"]:
            print(row["name"], row["charging_hours"], *row["maximum_parking"], sep=" | ")
            print("Entrances", *row["entrances"], "Spaces", row["spaces"], "Mobility", row["mobility_parks"])
            print(row["notes"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        if meta["dated_notice"]:
            print("Separate notice", meta["dated_notice"])
        print("NZD", meta["standard_terms"], meta["meter_rules"], *meta["faq_notes"], *meta["app_fees"], sep="\n")
        print("Alternate free areas", meta["alternative_free_areas"])
        if meta["reserved_monthly_parking"]:
            print("Reserved licence to occupy", *meta["reserved_monthly_parking"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
