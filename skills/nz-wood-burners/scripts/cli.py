#!/usr/bin/env python3
"""Read the Ministry for the Environment's national authorised wood burner list."""
import argparse
import unicodedata
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://environment.govt.nz/guides/authorised-wood-burners/"
OWNER = "Ministry for the Environment"
RIGHTS = "CC BY 4.0 unless otherwise stated. Filtered and reformatted from the Ministry list."
WARNING = ("National list at publication. Current status and local requirements unknown. "
           "Stricter regional rules may apply. Preserve variants and testing notes. "
           "Missing council numbers are unlisted. No installation or compliance determination.")
HEADERS = ["Manufacturers", "Appliance", "Type", "Fuel", "Water heater", "Emission (g/kg)",
           "Efficiency (%)", "ECan authorisation number", "Nelson authorisation number"]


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())



def cells(row, tag):
    entries = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
    if (len(entries) != len(HEADERS) or row.count("<" + tag) != len(entries)
            or row.count("</" + tag + ">") != len(entries)
            or clean(row) != clean(" ".join(entries))):
        raise ValueError("Missing or shifted burner fields")
    return entries


def number(value):
    if not re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)", value) or not 0 <= float(value) <= 100:
        raise ValueError("Invalid emission or efficiency")
    return float(value)


def appliance(row):
    fields = cells(row, "td")
    maker, label, style, fuel, water, emission, efficiency, ecan, nelson = map(clean, fields)
    if (not all((maker, label, style, fuel)) or water not in ("Yes", "No") or not (ecan or nelson)
            or any(v and not re.fullmatch(r"[A-Za-z0-9]+", v) for v in (ecan, nelson))):
        raise ValueError("Missing appliance or changed authorisation fields")
    # Two entries include qualifications below the model name in the same cell.
    name, divider, rest = fields[1].partition("<p>")
    note = None
    if divider and clean(name) and clean(rest):
        label, note = clean(name), clean(rest)
    links = [urljoin(URL, html.unescape(v)) for v in re.findall(r'<a\b[^>]*?href="([^"]+)"', fields[1])]
    if (len(links) != row.count("<a ") or any(not v.startswith("https://environment.govt.nz/") for v in links)
            or row.count("<li>") != row.count("</li>") or row.count("<p>") != row.count("</p>")):
        raise ValueError("Incomplete qualification or report link")
    grams, percent = number(emission), number(efficiency)
    discrepancy = None
    if grams >= 1.5 or percent < 65:
        discrepancy = "Table differs from the list summary (less than 1.5 g/kg and at least 65%). Values as listed."
    return dict(manufacturer=maker, appliance=label, type=style, fuel=fuel, water_heater=water,
                emission_g_per_kg=grams, efficiency_percent=percent, ecan_number=ecan or None,
                nelson_number=nelson or None, note=note, links=links, discrepancy=discrepancy)


def parse(page, today):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r'class="[^"]*pagin', page)):
        raise ValueError("Unexpected or incomplete list page")
    empty_page.no_next_page(page)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if clean(heading) != "Authorised wood burners list":
        raise ValueError("Unexpected page title")
    table, = re.finditer(r"<table\s[^>]*>(.*?)</table>", page, re.S)
    intro = page[page.index("<h1"):table.start()]
    dates = re.findall(r'Published:</span>\s*<time datetime="([^"]+)">\s*([^<]+)</time>', intro)
    stamp, = {d for d, _ in dates}
    published = date.fromisoformat(stamp)
    if (published > today or any(datetime.strptime(label.strip(), "%d %B %Y").date() != published for _, label in dates)
            or "less than 1.5 grams" not in clean(intro) or "at least 65 per cent" not in clean(intro)
            or "more stringent regional rules" not in clean(intro)):
        raise ValueError("Check publication date and list qualifications")
    footer = clean(page[table.end():].split("<script", 1)[0])
    footnote = re.match(r"\* Not fully tested .*?testing agency\.", footer)
    if (not footnote or page.count("</table>") != 1 or table[1].count("</tbody>") != 1
            or re.search(r"(?:row|col)span=", table[1])):
        raise ValueError("Missing footnote or changed table layout")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table[1], re.S)
    if (len(rows) < 2 or len(rows) != table[1].count("<tr") or len(rows) != table[1].count("</tr>")
            or list(map(clean, cells(rows[0], "th"))) != HEADERS
            or clean(table[1]) != clean(" ".join(rows))):
        raise ValueError("Incomplete table or changed units")
    return published, footnote[0], [appliance(row) for row in rows[1:]]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="manufacturer or appliance substring")
    parser.add_argument("--number", help="exact ECan or Nelson number, including leading zeroes")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.find.strip()) if args.find is not None else ""
        code = args.number.strip().upper() if args.number is not None else ""
        if ((args.find is not None and not term) or
                (args.number is not None and not re.fullmatch("[A-Z0-9]+", code))):
            raise InputError("Supply a nonblank phrase or an alphanumeric authorisation number")
        page = nzfetch.fetch_text(URL, allowed_hosts={"environment.govt.nz"}, timeout=20, max_bytes=3_000_000, same_page=True)
        published, footnote, rows = parse(page, datetime.now(NZ).date())
        selected = [r for r in rows if (term in plain(r["manufacturer"]) or term in plain(r["appliance"]))
                    and (not code or code in ((r["ecan_number"] or "").upper(), (r["nelson_number"] or "").upper()))]
        if not selected:
            raise InputError("No matching listing. Authorisation unknown.")
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=published.isoformat())
        meta.update(total=len(rows), matched=len(selected), paging_complete=True, warning=WARNING,
                    date_basis="List publication (Pacific/Auckland), individual test dates unknown",
                    testing_footnote=footnote)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify wood burner list: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, RIGHTS)
        print(f"{meta['matched']} of {meta['total']} rows on one page · {meta['date_basis']} · {meta['latest_data']}")
        print(WARNING, meta["testing_footnote"])
        for r in data["results"]:
            print(r["manufacturer"], r["appliance"], r["type"], r["fuel"], "Water heater " + r["water_heater"], sep=" | ")
            print(f"{r['emission_g_per_kg']} g/kg · {r['efficiency_percent']:g}% · "
                  f"ECan {r['ecan_number'] or 'unlisted'} · Nelson {r['nelson_number'] or 'unlisted'}")
            for msg in (r["note"], *r["links"], r["discrepancy"]):
                if msg:
                    print(msg)
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
