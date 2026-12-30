#!/usr/bin/env python3
"""Read the NZ AA WoF price table, qualifications and optional location matches."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.aa.co.nz/cars/maintenance/wof/"
OWNER = "New Zealand Automobile Association"
TERMS = "Personal non-commercial use only without prior written consent from AA"
NOTICE = ("Standard undated prices only. No branch quote, vehicle acceptance, appointment or queue "
          "availability confirmed.")


class Invalid(Exception):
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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def fold(s):
    return re.sub(r"\b(?:mount|mt)\.?(?=\s|$)", "mt", plain(s))


def suppressed(markup):
    return re.search(r"<(?:del|strike|s)\b|<[^>]*\shidden(?=[\s=>])|display\s*:\s*none"
                     r"|visibility\s*:\s*hidden|text-decoration[^;>]*line-through", markup, re.I)


def fee(kind, row):
    cells = [text(x) for x in re.findall(r"<td>(.*?)</td>", row, re.S)]
    require(len(cells) == row.count("<td") == 3 and "\ufffd" not in text(row) and not suppressed(row)
            and text(row) == " ".join(cells), "Incomplete fee row")
    label, member, nonmember = cells
    if kind == "Light vehicles":
        require(label.startswith(kind + " includes ") and label.endswith("*"), "Missing premium marker")
    else:
        require(label == kind, "Unexpected vehicle")
    for value in (member, nonmember):
        if kind == "Light trailers":
            require(value.startswith("Prices vary by location."), "Changed trailer qualification")
        else:
            require(re.fullmatch(r"\$[1-9]\d*(?:\.\d{2})?", value), "Missing or unclear fee")
    return dict(vehicle=label, aa_member=member, non_member=nonmember)


def pricing(page, skipped=None):
    if skipped is None:
        skipped = []
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    require("</html>" in page and page.count("<table") == 1
            and not re.search(r"[?&]page=\d", page, re.I)
            and not any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations),
            "Incomplete or paged fee page")
    section, = re.findall(r'>WoF inspection prices\s*</h2>(.*?)<div id="howto"', page, re.S)
    intro, table, after = re.split(r"<table\b[^>]*>|</table>", section)
    scope = text(intro)
    require("standard across most AA Auto Centres" in scope and "unless otherwise stated" in scope,
            "Missing standard fee scope")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    require(len(rows) == table.count("<tr") == 4, "Missing or unexpected WoF fee rows")
    require(not any(map(suppressed, (intro, rows[0], after))), "Hidden or withdrawn pricing conditions")
    headers = [text(x) for x in re.findall(r"<th>(.*?)</th>", rows[0], re.S)]
    require(headers == ["", "AA Member", "Non-Member"], "Changed membership columns")
    require(text(table) == " ".join(filter(None, ["AA Member Non-Member", *map(text, rows[1:])])),
            "Extra table conditions")
    notes = [text(p) for p in re.findall(r"<p>(.*?)</p>", after, re.S)]
    require(len(notes) == 3 and text(after) == " ".join(notes) and "\ufffd" not in scope + text(after),
            "Changed fee notes")
    premium, vehicles, repairers = notes
    require(re.fullmatch(r"\*An? \$[1-9]\d*(?:\.\d{2})? premium applies at AA Auto Centre .+\.", premium),
            "Missing branch premium")
    require("only available at selected" in vehicles and all(word in vehicles for word in
            ("motorcycles", "trailers", "campervans", "electric vehicles")), "Missing service restrictions")
    require("AA Approved Repairers" in repairers and "Prices may vary" in repairers
            and "discounts may not apply" in repairers, "Missing repairer exception")
    results = []
    for kind, row in zip(("Light vehicles", "Light trailers", "Motorcycles"), rows[1:]):
        try:
            rate = fee(kind, row)
        except ValueError:
            skipped.append(kind)
            continue
        if kind == "Light vehicles":
            rate["premium_note"] = premium
        results.append(rate)
    require(results, "No readable WoF fees")
    return results, [scope, vehicles, repairers]


def reinspection(page):
    # Keep both the free recheck conditions and the renewed fee together.
    faq = page.partition('<div id="faqs"')[2]
    answer = re.search(r'>What happens if my vehicle fails its WoF\?\s*</span>(.*?)(?=<h4\b|</html>)',
                       faq, re.S)
    if answer:
        paragraphs = re.findall(r"<p>(.*?)</p>", answer[1], re.S)
        if len(paragraphs) >= 2 and not any(map(suppressed, paragraphs[-2:])):
            terms, charge = map(text, paragraphs[-2:])
            if (re.search(r"\breinspected\b.*\bsame\b.*\bwithin \d+ days?\b", terms, re.I)
                    and re.search(r"\bfee\b", charge, re.I) and "\ufffd" not in terms + charge):
                return terms + " " + charge
    return None


def locations(page, skipped=None):
    if skipped is None:
        skipped = []
    drive, = re.findall(r'<div id="drive-in" class="cmp-title">\s*<h2[^>]*>\s*Drive-in WoF inspection locations'
                        r'\s*</h2>(.*?)<div id="book"', page, re.S)
    book, = re.findall(r'<div id="book" class="cmp-title">\s*<h2[^>]*>\s*Locations where you can book a WoF'
                       r'\s*</h2>(.*?)<div id="faqs"', page, re.S)
    results = []
    for mode, content in [("drive-in", drive), ("bookable", book)]:
        parts = re.split(r'<span class="cmp-accordion__title h4-style">([^<]+)</span>', content)
        require(not text(parts[0]) and len(parts) > 1, "Missing branch groups")
        for raw, group in zip(parts[1::2], parts[2::2]):
            area = text(raw)
            items = re.findall(r"<li>(.*?)</li>", group, re.S)
            require(area and "\ufffd" not in area and items and len(items) == group.count("<li")
                    and not text(re.sub(r"<li>.*?</li>", "", group, flags=re.S)), "Incomplete branch list")
            for index, item in enumerate(items, 1):
                anchor = re.fullmatch(r'<a(?: href="([^"]*)")?>([^<]+)</a>', item.strip())
                label = text(item)
                if not anchor or not label or "\ufffd" in label:
                    skipped.append(f"{mode} {area} #{index} {label or 'unnamed branch'}")
                    continue
                href = anchor[1] or ""
                try:
                    url = urljoin(URL, html.unescape(href))
                except ValueError:
                    url = ""
                if not re.fullmatch(r"https://www\.aa\.co\.nz/(?:maps/\?location=[a-z0-9-]+"
                                    r"|cars/maintenance/auto-centre/locations/[a-z0-9-]+/)", url):
                    url = None
                results.append(dict(mode=mode, area=area, branch=label, url=url))
    linked = Counter((r["mode"], r["url"]) for r in results)
    for row in results:
        if linked[row["mode"], row["url"]] > 1:
            row["url"] = None
    return results


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="include matching AA branch and area labels")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.location is not None and not fold(args.location):
            raise Invalid("Enter a branch or area")
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False, allowed_hosts={"www.aa.co.nz"},
                                             timeout=12, max_bytes=2_000_000)
        if final != URL:
            raise ValueError("Unexpected destination for the requested AA page")
        page = body.decode("utf-8", "replace")
        skipped, warnings = [], []
        rates, notes = pricing(page, skipped)
        meta = provenance(URL, OWNER, licence=TERMS)
        meta.update(currency="NZD", time_zone="Pacific/Auckland", effective_date=None, note=NOTICE,
                    conditions=notes, returned=len(rates), total=len(rates) + len(skipped), paging_complete=True,
                    reinspection_note=reinspection(page))
        if args.location:
            unreadable = []
            branches = locations(page, unreadable)
            skipped.extend(unreadable)
            missing = [r["branch"] for r in branches if not r["url"]]
            if missing:
                warnings.append(f"Unverified branch links ({len(missing)}): " + ", ".join(missing))
            matches = [r for r in branches if any(fold(args.location) in fold(r[k]) for k in ("area", "branch"))]
            if not matches and unreadable:
                raise ValueError(f"No verified location. Skipped {len(unreadable)}: " + ", ".join(unreadable))
            if not matches:
                raise Invalid("No matching WoF location listed. Availability unknown.")
            meta.update(locations=matches, locations_returned=len(matches), locations_total=len(branches) + len(unreadable))
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
            warnings.append(f"Skipped {len(skipped)}: " + ", ".join(skipped))
        if warnings:
            meta.update(partial=True, warning=". ".join(warnings))
        return result_envelope(rates, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify AA WoF schedule: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"AA NZ | {m['returned']}/{m['total']} WoF categories | NZD | {NOTICE}")
        if m.get("warning"):
            print(m["warning"])
        for row in data["results"]:
            print(row["vehicle"], "AA Member", row["aa_member"], "Non-Member", row["non_member"], sep=" | ")
            if "premium_note" in row:
                print(row["premium_note"])
        print(*m["conditions"], sep="\n")
        if m["reinspection_note"]:
            print(m["reinspection_note"])
        if "locations" in m:
            print(f"{m['locations_returned']}/{m['locations_total']} directory entries")
            for r in m["locations"]:
                print(r["area"], r["mode"], r["branch"], r["url"] or "Link unknown", sep=" | ")
        print(f"© {OWNER} | {URL} | retrieved {m['retrieved_at']} | {TERMS}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
