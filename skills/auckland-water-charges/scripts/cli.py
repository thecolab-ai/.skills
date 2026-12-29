#!/usr/bin/env python3
"""Read the residential tariff block from Watercare's current price sheet."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

PAGE = "https://www.watercare.co.nz/residents/accounts/how-residential-charges-work"
OWNER = "Watercare Services Limited"
LICENCE = "© Watercare Services Limited. Commercial use requires permission."
COVERAGE = ("Residential service charges only. Excludes account, business and growth charges. "
            "Exceptions apply to the wastewater percentages.")
MONEY = r"\$([1-9]\d{0,2}(?:,\d{3})*\.\d{2})"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def current_link(page):
    if re.search(r"""\srel\s*=\s*(?:next\b|["']\s*(?:[^"'\s]+\s+)*next(?=["'\s]))""", page, re.I):
        raise ValueError("Unexpected second page of charge links")
    links = re.findall(r'<a\b[^>]*href="(https://assets\.watercare\.co\.nz/media/[\w.-]+\.pdf)"[^>]*>'
                       r'\s*<span[^>]*>Current residential charges</span>\s*</a>', page)
    if "</html>" not in page or "�" in page or len(links) != 1:
        raise ValueError("Missing or ambiguous current residential charges link")
    return links[0]


def stream(pdf, number):
    pattern = rb"\b" + number + rb" 0 obj\s*<</Filter/FlateDecode/Length (\d+)>>stream\r?\n"
    obj, = re.finditer(pattern, pdf)
    end = obj.end() + int(obj[1])
    inflater = zlib.decompressobj()
    raw = inflater.decompress(pdf[obj.end():end], 256_000)
    if not inflater.eof or inflater.unused_data or not pdf[end:].lstrip().startswith(b"endstream"):
        raise ValueError("Incomplete or oversized price sheet stream")
    return raw


def effective_line(pdf, content):
    # The effective date is set in the only Identity-H font on this page.
    # Its codes are not ASCII. Resolve the embedded ToUnicode bfchar pairs.
    font, = re.findall(rb"/C2_0 (\d+) 0 R", content)
    refs = []
    for obj in re.finditer(rb"<</Filter/FlateDecode/First (\d+)/Length (\d+)/N \d+/Type/ObjStm>>stream\r?\n", pdf):
        raw = zlib.decompressobj().decompress(pdf[obj.end():obj.end()+int(obj[2])], 256_000)
        start = int(obj[1])
        fields = raw[:start].split()
        for key, off in zip(fields[::2], fields[1::2], strict=True):
            if key == font:
                desc = raw[start + int(off):].split(b">>", 1)[0]
                refs.extend(re.findall(rb"/Encoding/Identity-H/Subtype/Type0/ToUnicode (\d+) 0 R", desc))
    ref, = refs
    mapping, = re.findall(rb"beginbfchar(.*?)endbfchar", stream(pdf, ref), re.S)
    codes = {k: bytes.fromhex(v.decode()).decode("utf-16-be")
             for k, v in re.findall(rb"<([A-F0-9]{4})>\s*<([A-F0-9]+)>", mapping)}
    encoded, = re.findall(rb"/C2_0 1 Tf\s+[^\n]*Tm\s*\[([^]]+)\]TJ", content)
    glyphs = b"".join(re.findall(rb"<([0-9A-F]+)>", encoded))
    return "".join(codes[glyphs[i:i+4]] for i in range(0, len(glyphs), 4))


def extract(pdf):
    # Only the linearised export used by Watercare. Use its first page's
    # ordered content references, never detached streams or later fee tables.
    length, first = re.findall(rb"/Linearized 1/L (\d+)/O (\d+)/", pdf[:256])[0]
    if (not pdf.startswith(b"%PDF-") or len(pdf) != int(length) or not pdf.rstrip().endswith(b"%%EOF")
            or b"/Encrypt" in pdf):
        raise ValueError("Unexpected or truncated price sheet")
    page, = re.findall(rb"\b" + first + rb" 0 obj\s*(.*?)endobj", pdf, re.S)
    refs, = re.findall(rb"/Contents\[([\d R]+)\]", page)
    numbers = re.findall(rb"(\d+) 0 R", refs)
    if not 1 <= len(numbers) <= 24 or b"/Type/Page" not in page:
        raise ValueError("Changed price sheet page structure")
    content = b"".join(stream(pdf, number) for number in numbers)
    effective = effective_line(pdf, page + content)
    # The charge block is WinAnsi text broken up by kerning adjustments.
    content = re.sub(rb"\\\r?\n|\\\r", b"", content)
    # Reject a switch to hex-encoded prices or invisible text in the tariff block.
    tariff, = re.findall(rb"BT\s+([^B]*?\(Customers who have water meters:\).*?)ET", content, re.S)
    if b"<" in tariff or b" Tr" in tariff or b"%" in tariff:
        raise ValueError("Unexpected tariff text encoding")
    parts = re.findall(rb"\(([^()]*)\)", content)
    flat = b"".join(parts).decode("cp1252")
    years, = re.findall(r"(\d{4})\\226(\d{4})ResidentialWater services and wastewater charges and IGC", flat)
    block, = re.findall(r"WastewaterCustomers who have water meters:(.*?)Water services and wastewater charges", flat, re.S)
    return years, effective, " ".join(block.split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    # Keep numeric signs intact when normalising punctuation in year-round.
    return " ".join(re.sub(r"(?<=[a-zA-Z])[-\u2010-\u2015\u2212](?=[a-zA-Z])", " ", text).casefold().split())


def billing_rules(page, standard):
    # Only use the directory's residential paragraphs when their conditions are explicit.
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)
    text = plain(re.sub(r"<[^>]*>", " ", " ".join(paragraphs)))
    fixed = allowance = None
    if re.search(r"fixed wastewater charge if your property has a water meter and wastewater connection, "
                 r"you will pay a fixed charge(?: for maintaining the public wastewater network)?\. "
                 r"this applies whether or not your property is occupied\. "
                 r"we spread the annual fixed charge across the year\.", text):
        fixed = "Applies to properties with a water meter and wastewater connection even when vacant. Spread across the year."
    rates = re.findall(r"volumetric wastewater charge we calculate your wastewater volume at "
                       r"(\d+(?:\.\d+)?) per cent of your water use\.", text)
    outdoor = re.findall(r"allowance for outdoor activities we do not apply wastewater charges for "
                         r"(\d+(?:\.\d+)?) per cent of the water entering your property\. this applies year round,", text)
    if (rates == [standard] and len(outdoor) == 1 and Decimal(outdoor[0]) > 0
            and Decimal(standard) + Decimal(outdoor[0]) == 100):
        allowance = f"The standard outdoor allowance excludes {outdoor[0]}% of incoming water year-round."
    return fixed, allowance


def charges(pdf, today, page):
    (start_year, end_year), effective, block = extract(pdf)
    date, = re.findall(r"^Prices are effective from (\d+ [A-Za-z]+ \d{4})\.", effective)
    start = datetime.strptime(date, "%d %B %Y").date()
    if (start.isoformat() != start_year + "-07-01" or int(end_year) != start.year + 1
            or not start <= today < start.replace(year=int(end_year))):
        raise ValueError("Stale, future or inconsistent residential price period")
    # Keep the four printed headings in order. Never shift a price into
    # another service when one line or the wastewater footnote is damaged.
    headings = ("Fixed charge per meter: ", "Volumetric charge: ",
                "Customers who do not have a metered water supply but are connected to the wastewater network:"
                "Fixed charge: ", "Water servicesVolumetric charges, ")
    if (not block.startswith(headings[0]) or block.count("Fixed charge:") != 1
            or any(block.count(h) != 1 for h in headings)):
        raise ValueError("Changed residential service layout")
    fixed, rest = block.removeprefix(headings[0]).split(headings[1])
    volume, rest = rest.split(headings[2])
    unmetered, water = rest.split(headings[3])
    volume_pattern = (
        MONEY + " per 1000 litres, including GST"
        r"Residential wastewater volume is calculated at (\d+(?:\.\d+)?) per cent\* of the incoming water volume, "
        r"as measured by the water meter\. [^$*0-9]+\2 per cent [^$*0-9]+\."
        r"\* Apartments, charged at (\d+(?:\.\d+)?) per cent, are among the exceptions\."
    )
    usage = re.fullmatch(volume_pattern, volume)
    if usage and not all(0 < float(p) <= 100 for p in usage.groups()[1:]):
        usage = None
    occupancy, allowance = billing_rules(page, usage[2] if usage else None)
    rows, skipped = [], []

    def add(service, basis, match, rule=None, volume_rule=None):
        if not match:
            skipped.append(f"{service} ({basis})")
            return
        row = dict(service=service, charge=match[1], basis=basis)
        if volume_rule:
            row["volume_rule"] = volume_rule
        if rule:
            row["billing_rule"] = rule
        rows.append(row)

    add("Water services", "per 1000 litres", re.fullmatch("per 1000 litres: " + MONEY + ", including GST", water))
    add("Wastewater with water meter", "per meter per year",
        re.fullmatch(MONEY + " per year, including GST", fixed), occupancy)
    volume_rule = (f"{usage[2]}% of incoming water volume. Apartments at {usage[3]}% are among the exceptions."
                   if usage else None)
    add("Wastewater with water meter", "per 1000 litres of wastewater", usage, allowance, volume_rule)
    add("Wastewater connection without metered water supply", "per dwelling per year",
        re.fullmatch(MONEY + " per dwelling each year, including GST", unmetered))
    if len(skipped) > 1:
        raise ValueError("Multiple residential rates changed format")
    return start.isoformat(), rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(
            PAGE, allowed_hosts={"www.watercare.co.nz"}, timeout=12, max_bytes=1_500_000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != PAGE.removesuffix("/"):
            raise ValueError("Unexpected redirect to a different page")
        page = body.decode("utf-8", "replace")
        url = current_link(page)
        pdf, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={"assets.watercare.co.nz"}, timeout=15, max_bytes=2_000_000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Redirect changed the current price sheet")
        start, rows, skipped = charges(pdf, datetime.now(NZ).date(), page)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=start)
        meta.update(effective_from=start, directory_url=PAGE, currency="NZD", gst="included",
                    total=len(rows)+len(skipped), paging_complete=True, coverage=COVERAGE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, zlib.error, OverflowError):
        return error_envelope(6, "Cannot verify current residential charges, PDF layout or dates. Prices unknown.",
                              provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(LICENCE, m["source_url"], "retrieved", m["retrieved_at"])
        print(f'{m["total"]} charges on page 1 | NZD including GST | effective {m["effective_from"]}')
        print(COVERAGE, m["directory_url"])
        if m["partial"]:
            print(f"Skipped {m['skipped_count']}:", ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["service"], row["charge"], row["basis"], row.get("volume_rule", ""), row.get("billing_rule", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
