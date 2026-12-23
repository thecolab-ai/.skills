#!/usr/bin/env python3
"""Read Health NZ's published Bee Healthy dental hub listings."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.healthnz.govt.nz"
URL = "https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/bee-healthy-regional-dental-service/clinics-open-this-week"
OWNER = "Health New Zealand | Te Whatu Ora"
NOTICE = ("Published hours may be outdated. Local NZST/NZDT. Current opening and appointment availability unknown. "
          "See the source for urgent care arrangements.")
AREAS = {"Wellington City", "Lower Hutt", "Upper Hutt", "Porirua", "Kāpiti"}


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def parse(page):
    if "</html>" not in page or re.search(r'rel="next"|>Load more<', page, re.I):
        raise ValueError("Incomplete hub listing")
    stamp, = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"', page)
    if date.fromisoformat(stamp) > datetime.now(NZ).date():
        raise ValueError("Future page update")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    section, = [b for h, b in zip(parts[1::2], parts[2::2])
                if clean(h) == "Locations of Bee Healthy dental hub clinics in the Wellington region"]
    intro, = re.findall(r'<div class="text-break intro">(.*?)</div>', page, re.S)
    headings = re.split(r'<h3 class="accordion-header">(.*?)</h3>', section, flags=re.S)
    hours, = re.findall(r'<p>(Appointments are available .*?)</p>', headings[0], re.S)
    if not re.search(r'\d(?:am|pm)\b', clean(hours)):
        raise ValueError("Unrecognised appointment hours")
    notices = [clean(p) for p in re.findall(r"<p>(.*?)</p>", intro, re.S)
               if re.search(r"clinic|call centre|hub|holiday", clean(p), re.I)]
    notices.extend(clean(t) for t in re.findall(r"<h3\b[^>]*>(.*?)</h3>", headings[0], re.S))
    rows = []
    areas = [clean(h) for h in headings[1::2]]
    if set(areas) != AREAS or len(areas) != len(AREAS) or section.count("<table") != len(areas):
        raise ValueError("Area list changed")
    for area, body in zip(areas, headings[2::2]):
        table, = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
        entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if not entries or len(entries) != table.count("<tr") or table.count("<td") != len(entries) * 4:
            raise ValueError("Incomplete hub table")
        for entry in entries:
            name, opening, address, phone = [
                clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", entry, re.S)]
            if not name or not address or not re.fullmatch(r"0[\d ]{7,15}", phone):
                raise ValueError("Unverified hub contact")
            rows.append(dict(area=area, clinic=name, opening=opening or None, address=address, phone=phone))
    if len({r["clinic"] for r in rows}) != len(rows) or section.count("<tr") != len(rows):
        raise ValueError("Duplicate or incomplete hub listing")
    return stamp, clean(hours), notices, rows



def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="area, clinic or address")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Supply non-empty search text")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
        stamp, hours, notices, rows = parse(page)
        selected = [r for r in rows if any(term in fold(x) for x in [r["area"], r["clinic"], r["address"]])]
        if not selected:
            raise Invalid("No matching hubs. Omit --search to see all areas.")
        meta = provenance(URL, OWNER, latest_data=stamp, licence="© Health NZ or Crown. CC BY 4.0 with exclusions. Reformatted.")
        meta.update(page_updated=stamp, appointment_hours=hours, notices=notices, hubs=len(rows), returned=len(selected), total=len(selected),
                    paging_complete=True, notice=NOTICE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify hub listings ({exc}). Check Health NZ.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| updated", meta["page_updated"], "|", meta["total"], "of", meta["hubs"], "hubs")
        print(NOTICE, *meta["notices"], meta["appointment_hours"], sep="\n")
        for row in data["results"]:
            print(row["area"], row["clinic"], row["opening"] or "Opening unknown",
                  row["address"], row["phone"], sep=" | ")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
