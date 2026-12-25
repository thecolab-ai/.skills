#!/usr/bin/env python3
"""Read the WA Dental Health Services clinic shortlist."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.dental.wa.gov.au"
ROOT = "https://www.dental.wa.gov.au/"
URL = ROOT + "Find-a-Clinic/"
OWNER = "Dental Health Services, Government of Western Australia"
SERVICES = {"general": "gds", "school": "sds"}
NOTE = ("Undated nearest listings only. Total and currency unknown. Mobile visit areas do not "
        "establish current locations. Eligibility and availability unknown.")
CARD = re.compile(
    r"""<h2 class="title-clin"><a href='\.\./Clinic-Information\?service=([a-z]+)&id=(\d+)'>([^<]+)</a></h2>"""
    r'\s*<div class="content">\s*<p>(.*?)</p>\s*<p>(.*?)</p>\s*'
    r"""<p><a href='\.\./Clinic-Information\?service=\1&id=\2'>More\.\.\.</a></p>\s*</div>\s*</div>""", re.S)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", text)).split())


def parse(page, service, place, count):
    if ("<title>Find a Clinic | " + OWNER + "</title>" not in page or "</html>" not in page
            or "\ufffd" in page or re.search("[?&]page=", page)):
        raise ValueError("Incomplete or unexpected clinic page")
    empty_page.whole_list(page)
    code = SERVICES[service]
    (selected,) = re.findall(r'<input [^>]*name="service"[^>]*value="(\w+)"[^>]* checked>', page)
    (echo,) = re.findall(r'name="suburb" value="([^"]*)"', page)
    (size,) = re.findall(r'<option selected>(\d+)</option>', page)
    if selected != code or html.unescape(echo).casefold() != place.casefold() or int(size) != count:
        raise ValueError("Finder returned different filters")
    form = empty_page.read(page)
    for name, wanted in (("service", code), ("suburb", " ".join(place.split())), ("n", str(count))):
        if not any(shown and value.casefold() == wanted.casefold() for value, shown in form.field(name)):
            raise ValueError("Finder does not display the filters asked for")
    cards = CARD.findall(page)
    if not cards and "Unknown suburb or postcode" in empty_page.visible(page):
        empty_page.whole(page)
        empty_page.no_failure(page)
        raise Invalid("Unknown WA suburb or postcode. Use the full suburb name or four digits.")
    if (len(cards) != count or page.count('class="title-clin"') != count
            or page.count("Clinic-Information?") != 2 * count or len({c[1] for c in cards}) != count):
        raise ValueError("Missing or repeated clinic cards")
    rows = []
    for kind, number, name, location, phone in cards:
        name, location, phone = map(clean, [name, location, phone])
        if (kind != code or not name or not location or "<" in location
                or not re.fullmatch(r"\(08\) \d{4} \d{4}|04\d{2} \d{3} \d{3}|(?:13|18)00 \d{3} \d{3}", phone)):
            raise ValueError("Unexpected clinic fields")
        rows.append(dict(name=name, address_or_visit_note=location, phone=phone,
                         detail_url=ROOT + f"Clinic-Information/?service={code}&id={number}"))
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=SERVICES)
    parser.add_argument("place", type=str.strip, help="Full WA suburb name or four-digit WA postcode")
    parser.add_argument("--count", type=int, default=5, choices=(5, 10, 20))
    parser.add_argument("--json", action="store_true")
    url = URL

    def meta():
        return provenance(url, OWNER, licence="© " + OWNER)

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"6[0-9]{3}|[A-Za-z][A-Za-z .'-]{0,69}", args.place):
            raise Invalid("Expected a WA suburb name or a postcode starting with 6")
        url += "?" + urlencode(dict(service=SERVICES[args.service], suburb=args.place, n=args.count))
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=200_000, same_page=True)
        rows = parse(page, args.service, args.place, args.count)
        info = meta()
        info.update(latest_data=None, place=args.place, service=args.service, returned=len(rows),
                    total=None, partial=True, paging_complete=False, warning=NOTE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify the requested clinic list. Locations unknown.", meta())


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], m["service"], "listings near", m["place"], "|", NOTE)
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
