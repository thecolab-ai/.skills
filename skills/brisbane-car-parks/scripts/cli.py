#!/usr/bin/env python3
"""Read one Brisbane City Council car park's casual rate tables."""
import argparse
import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.brisbane.qld.gov.au"
SOURCE = f"https://{HOST}/transport-and-parking/parking/council-car-parks"
OWNER = "Brisbane City Council"
LICENCE = "© Brisbane City Council 2016, CC BY 4.0, extracted and reformatted"
PARKS = {"king-george": "King George Square Car Park", "wickham": "Wickham Terrace Car Park"}
TITLES = ["Weekday (cars)", "Motorcycles", "Weekday evening discount (cars)",
          "Weekend discount", "Public holiday discount", "Special offers"]
COUNTS = {"king-george": [15, 2, 3, 5, 2, 4], "wickham": [15, 2, 2, 3, 2, 4]}
NOTE = ("Casual rates per entry. Effective date and freshness unknown. "
        "Check posted conditions. Special offers may overlap other tables.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def park_key(value):
    name = plain(value)
    for key, title in PARKS.items():
        if name in (plain(key), plain(title), plain(title.removesuffix(" Car Park"))):
            return key
    raise Invalid("Choose King George Square or Wickham Terrace")


WITHDRAWN = re.compile(r"<(?:del|s|strike|template)\b|\shidden\b|display\s*:\s*none|"
                       r"<(?!svg\b)[^>]*\saria-hidden\s*=\s*['\"]?true\b|"
                       r"visibility\s*:\s*hidden|line-through", re.I)
MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?"


class PageCheck(HTMLParser):
    """Check page links and ancestors outside the extracted rate blocks."""
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "link") and "next" in (dict(attrs).get("rel") or "").lower().split():
            raise ValueError("unexpected additional page")
        hidden = (self.stack and self.stack[-1][1]) or bool(WITHDRAWN.search(self.get_starttag_text()))
        if hidden and tag in ("h2", "h3", "h4", "table"):
            raise ValueError("hidden heading or rate table")
        if tag not in self.VOID:
            self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def schedule(title, block, count, skipped):
    before, opening, table, _, after = re.split(r"(<table\b[^>]*>|</table>)", block)
    if WITHDRAWN.search(before + opening + after):
        raise ValueError("hidden table or withdrawn conditions")
    if clean(before):
        raise ValueError("unexpected rate preamble")
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    surrounding = re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)
    if (len(records) != count or clean(surrounding) or WITHDRAWN.search(surrounding)
            or len(re.findall(r"<tr\b", table)) != count):
        raise ValueError("missing or extra price rows")
    headers = None
    offers = title == "Special offers"
    rows = []
    for pos, row in enumerate(records, 1):
        cells = [clean(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        valid = (len(cells) == 2 and all(cells) and clean(row) == " ".join(cells)
                 and not WITHDRAWN.search(row) and "\ufffd" not in row)
        if pos == 1 and not offers:
            if not valid or cells[1] not in ("Rate", "Flat rate"):
                raise ValueError("changed table header")
            headers = cells
            continue
        if valid:
            label, value = cells
            if offers:
                amounts = re.findall(MONEY + r"(?=\s|$)", value)
                valid = (label == f"Special offer {pos}" and len(amounts) == value.count("$")
                         and (amounts or re.search(r"\bfree\b", value, re.I)))
            else:
                valid = re.fullmatch(r"Free|\$\d+(?:\.\d{2})?(?: entry| per day)?", value)
        if valid:
            rows.append(cells)
        else:
            label = cells[0] if cells and cells[0] else "unknown label"
            skipped.append(f"{title} row {pos} ({label}): unverified cells or withdrawn rate")
    if not rows and count > 2:
        raise ValueError(f"No readable prices in {title}")
    return dict(title=title, headers=headers, rows=rows, conditions=clean(after))


def parse(page, park):
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.S | re.I)
    check = PageCheck()
    check.feed(page)
    check.close()
    if "</html>" not in page or "A parking fee is payable each time a vehicle enters here." not in clean(page):
        raise ValueError("missing conditions of entry")
    sections = re.findall(r"<h2\b[^>]*>(.*?)</h2>(.*?)(?=<h2\b)", page, re.S)
    section, = [body for title, body in sections if clean(title) == PARKS[park]]
    opening, features, rates, payment, *_ = re.split(r"<h3\b[^>]*>", section)
    hours, sep, notice = clean(opening).removeprefix("Opening hours and location ").partition(" EV charging")
    amenities = clean(features).removeprefix("Car park features ")
    payment = payment.split("<nav")[0]
    if any(WITHDRAWN.search(part) for part in (opening, features, payment)):
        raise ValueError("hidden or withdrawn park details")
    methods = clean(payment).removeprefix("How to pay for parking").split("Sign up to eCom")[0].strip()
    if methods and ("Cash payment" not in methods or "Card payment" not in methods):
        raise ValueError("unexpected payment details")
    height, = re.findall(r"vehicle height limit of (\d+\.\d+ metres)", clean(features))
    square = park == "king-george"
    if (not clean(payment).startswith("How to pay for parking") or "Qld 4000" not in hours
            or ("Christmas Day and Good Friday" if square else "24 hours a day") not in hours):
        raise ValueError("unexpected hours or payment section")
    info, *groups = re.split(r"<h4\b[^>]*>", rates)
    starts = clean(info).removeprefix("Parking rates and payments ")
    if not re.fullmatch(r"Parking rates start daily from [\d.]+[ap]m\.", starts):
        raise ValueError("missing daily rate start")
    tables, skipped = [], []
    monthly = None
    seen = set()
    for group in groups:
        label, block = group.split("</h4>")
        title = clean(label)
        if title in seen:
            raise ValueError("duplicate rate section")
        seen.add(title)
        if title == "Reserved monthly parking":
            monthly = clean(block).split("To apply for reserved parking")[0].strip()
            if (WITHDRAWN.search(block) or monthly.count("$") != 1
                    or not re.search(MONEY + r" per month\b", monthly)):
                skipped.append(f"{title}: unverified monthly rate")
                monthly = None
            continue
        if title == "Overnight parking" and not square and len(tables) == 3 and clean(block):
            if WITHDRAWN.search(block):
                raise ValueError("withdrawn overnight conditions")
            tables[-1]["conditions"] += " Overnight parking. " + clean(block)
            continue
        if len(tables) == len(TITLES) or title != TITLES[len(tables)]:
            raise ValueError("changed rate sections")
        tables.append(schedule(title, block, COUNTS[park][len(tables)], skipped))
    if (len(tables) != len(TITLES) or "designated spaces" not in tables[1]["conditions"]
            or ("after-hours release fee" if square else "Overnight parking") not in tables[2]["conditions"]
            or (square and "Good Friday" not in tables[4]["conditions"])):
        raise ValueError("missing tables or conditions")
    meta = provenance(SOURCE, OWNER, licence=LICENCE)
    warning = NOTE
    if square:
        warning += " Evening entry wording differs between the rate table and offer. Check the 4pm boundary."
    if skipped:
        warning += f" Partial rates. Skipped {len(skipped)} unverified rows."
    meta.update(features=amenities, payment=methods or None, reserved_monthly=monthly,
                charging_notice=(sep + notice).strip() or None,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                park=PARKS[park], hours_and_access=hours, height_limit=height, daily_start=starts,
                currency="AUD", timezone="Australia/Brisbane", total=len(tables), paging_complete=True,
                effective_date=None, warning=warning)
    return result_envelope(tables, meta)


def lookup(park):
    body, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={HOST}, timeout=18, max_bytes=800_000)
    if final.rstrip("/") != SOURCE.rstrip("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return parse(body.decode("utf-8", "replace"), park)


def display(result):
    meta = result["meta"]
    print(meta["park"], "| AUD | Australia/Brisbane (AEST) | all", meta["total"], "tables")
    print(meta["hours_and_access"])
    print("Height limit", meta["height_limit"], "|", meta["daily_start"])
    for key, label in (("features", "Features"), ("charging_notice", "Charging notice"),
                       ("payment", "Payment"), ("reserved_monthly", "Reserved monthly parking")):
        if meta[key]:
            print(label, "|", meta[key])
    print(meta["warning"])
    for item in meta["skipped"]:
        print("Skipped", item)
    for table in result["results"]:
        print("\n" + table["title"])
        if table["headers"]:
            print(" | ".join(table["headers"]))
        for row in table["rows"]:
            print(" | ".join(row))
        if table["conditions"]:
            print(table["conditions"].strip())
    print(LICENCE, "| retrieved", meta["retrieved_at"], SOURCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", type=park_key, choices=PARKS, help="Short key or quoted full car park name")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv).park)
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"cannot verify car park rates: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
