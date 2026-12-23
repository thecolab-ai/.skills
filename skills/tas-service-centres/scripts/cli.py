#!/usr/bin/env python3
"""Read regular hours and displayed local notices from Service Tasmania."""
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

SOURCE = "https://www.service.tas.gov.au/find-a-service-centre"
HOLIDAYS = "https://www.service.tas.gov.au/public-holidays"
OWNER = "Service Tasmania"
LICENCE = "Tasmanian Government. Non-commercial reproduction with attribution."
WARNING = ("Regular hours only. Read displayed local notices and check public holidays separately. "
           "Page modification does not verify each schedule. Open-now status unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def centre(card, rules):
    town = text(single(r'<h3 class="accordion-service-centers__town">(.*?)</h3>', card))
    address = text(single(r'<p class="accordion-service-centers__address">(.*?)</p>', card))
    description, summary = single(
        r'<p class="accordion-service-centers__description">(.*?)</p>\s*'
        r'<p class="accordion-service-centers__summary">(.*?)</p>', card)
    label, hours, phone = map(text, re.findall(r'<span class="d-block">(.*?)</span>', summary, re.S))
    if (not town or not address or label != "Opening hours:" or not hours
            or not re.fullmatch(r"Phone: [0-9 ]+", phone)):
        raise ValueError("Missing address, hours or phone")

    # Old notices remain in the HTML even after the centre hides them.
    notices = []
    element = r'<p id="([a-z]+_closure_[a-z]+)" style="color:#[a-fA-F0-9]+;">(.*?)</p>'
    elements = re.findall(element, description, re.S)
    remainder = re.sub(element, "", description, flags=re.S).strip()
    if remainder and not re.fullmatch(r"<p>(?:(?!</p>).)*</p>", remainder, re.S):
        raise ValueError("Unrecognised centre notes")
    prefix = town.casefold().replace(" ", "") + "_closure_"
    if [key for key, _ in elements] != [prefix + "short", prefix + "full"]:
        raise ValueError("Unexpected local notice layout")
    for key, body in elements:
        if rules.pop(key) == "block":
            if not text(body):
                raise ValueError("Empty displayed notice")
            notices.append(text(body))
    return dict(town=town, address=address, regular_hours=hours, phone=phone.removeprefix("Phone: "),
                service_note=text(remainder) or None, displayed_notices=notices)


def parse(page):
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S)
    if "</html>" not in page or HOLIDAYS not in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paginated service directory")
    modified = single(r'<meta name="dcterms.modified"\s+content="([^"]+)">', page)
    if datetime.fromisoformat(modified).tzinfo is None:
        raise ValueError("Missing update offset")
    count = int(single(r"We have (\d+) centres across the state", page))
    cards = page.split('<div class="accordion-service-centers__item">')[1:]
    styles = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", page, re.S))
    rules = dict(re.findall(r"#([a-z]+_closure_[a-z]+)\{display:(none|block);\}", styles))
    if (not count or len(cards) != count or len(rules) != 2 * count
            or styles.count("_closure_") != len(rules) or page.count('class="accordion-service-centers__town"') != count):
        raise ValueError("Incomplete directory or ambiguous local notice display rules")
    rows = [centre(card, rules) for card in cards]
    if rules or len({r["town"].casefold() for r in rows}) != count:
        raise ValueError("Duplicate or unmatched centre")
    return rows, modified


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--town", help="exact town name, case insensitive")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.town is not None and not args.town.strip():
            raise InputError("Supply a town name")
        page = nzfetch.fetch_text(SOURCE, allowed_hosts={"www.service.tas.gov.au"}, timeout=12, max_bytes=500_000)
        rows, stamp = parse(page)
        total = len(rows)
        if args.town:
            rows = [r for r in rows if r["town"].casefold() == args.town.strip().casefold()]
            if not rows:
                raise InputError("Unknown town. Omit --town to list centres.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(listed=total, returned=len(rows), paging_complete=True, public_holidays_url=HOLIDAYS,
                    timezone="Australia/Hobart", warning=WARNING)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except (ValueError, KeyError) as exc:
        code, message = 6, f"Unverified service directory: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} of {total} | Australia/Hobart | Page modified {stamp}\n{WARNING}")
            for row in rows:
                print(f"{row['town']} | {row['address']} | {row['phone']} | {row['regular_hours']}")
                if row["service_note"]:
                    print(row["service_note"])
                for notice in row["displayed_notices"]:
                    print(notice)
            print(HOLIDAYS)
            print(SOURCE, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
