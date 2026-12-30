#!/usr/bin/env python3
"""Read Whale Watch Kaikoura cabin fares and general tour times."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Whale Watch Kaikōura"
BASE = "https://whalewatch.co.nz"
FAQ = BASE + "/our-tours/faqs/"
CABINS = {
    "ocean": ("whale-watch-tour", "Ocean Cabin", ["Adult", "Child (3yrs-15yrs)"]),
    "vip": ("captains-cabin", "Captain's Cabin", ["Per Seat (Adult or Child)"]),
}
NOTE = ("General times in Pacific/Auckland only. Keep the FAQ's seasonal qualifier and unusual time "
        "format as written. Actual sailings, availability and page update date unknown. "
        "Tours depend on sea, weather, demand and minimum numbers.")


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


def cabin_name(value):
    name = plain(value)
    return {"ocean cabin": "ocean", "captains cabin": "vip", "vip captains cabin": "vip"}.get(name, name)


def text(raw):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", raw)).split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"whalewatch.co.nz"},
                                         timeout=15, max_bytes=500_000, expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    page = body.decode("utf-8")
    if ("</html>" not in page or "\ufffd" in page or
            re.search(r"""<a\b[^>]*\shref\s*=\s*["']?[^"'<>\s]*(?:(?:[?&]|&amp;)paged?=|/page/)\d+""", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|>Load more<""", page, re.I)):
        raise ValueError("Incomplete or unexpected page")
    return re.sub(r"<(script|style|svg|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)


def single(pattern, raw):
    found = re.findall(pattern, raw, re.S)
    if len(found) != 1:
        raise ValueError("Missing or repeated source field")
    return found[0]


def stamp(label):
    normal = re.sub(r"(?<=\d)(st|nd|rd|th) (?:of )?", " ", label)
    return datetime.strptime(normal, "%d %B %Y").date()


def prices(page, cabin):
    _, title, labels = CABINS[cabin]
    table, footer = single(r"<table\b[^>]*>(.*?)</table>\s*<ul>(.*?)</ul>", page)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) == 1 and not re.fullmatch(r"\s*<tbody>\s*<tr><th[^>]*>[^<]+</th></tr>\s*</tbody>\s*", table):
        raise ValueError("Unexpected empty price table")
    if (page.count("<table") != 1 or not rows or table.count("<tr") != len(rows)
            or table.count("</tr>") != len(rows)
            or table.count("<td") != sum(row.count("<td") for row in rows[1:])
            or plain(text(rows[0])) != plain(title + " Pricing:")):
        raise ValueError("Changed cabin fare table")
    fares, skipped = [], []
    cells = [[text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in rows[1:]]
    names = [plain(cols[0]) if cols else "" for cols in cells]
    expected = {plain(label) for label in labels}
    for number, (cols, key) in enumerate(zip(cells, names), 1):
        name = cols[0] if cols and cols[0] else f"Row {number}"
        if (key not in expected or names.count(key) != 1 or len(cols) != 2 or rows[number].count("<td") != 2
                or re.search(r"<(?:del|s|strike)\b|line-through", rows[number], re.I)
                or not re.fullmatch(r"(?:\$[1-9]\d{0,4} NZD|NZD\$[1-9]\d{0,4}\.00)", cols[1])):
            skipped.append(dict(row=number, passenger=name, reason="Unverified passenger or NZD amount"))
            continue
        fares.append(dict(passenger=name, fare_nzd=int(re.search(r"\d+", cols[1])[0])))
    if skipped and not fares:
        raise ValueError("No verifiable cabin fares")
    missing = [label for label in labels if cells and plain(label) not in names]
    notes = [text(x) for x in re.findall(r"<li>(.*?)</li>", footer, re.S)]
    if (len(notes) != 5 or any(not x for x in notes) or "Children under" not in notes[1]
            or "discount" not in notes[3].lower()):
        raise ValueError("Missing fare conditions")
    end = stamp(single(r"^Rates above valid to (?:the )?([^.]+)\.?$", notes[0]))
    return fares, notes[1:], end, skipped, missing


def details(page, cabin, fare, end, today):
    content = text(page).replace("’", "'")
    price_section = single(r"How much does a tour cost\? (.*?) VIP Captain's Cabin Food", content)
    target = "Ocean Cabin Adult" if cabin == "ocean" else "VIP Captain's Cabin Adult/Child"
    start, amount = single(r"From the ([^,]{8,30}), the " + target + r" rate is NZ\$(\d+)\.00", price_section)
    until = single(r"Rates above valid to the ([^.]+)\.", price_section)
    if stamp(until) != end or (fare is not None and int(amount) != fare) or stamp(start) > min(today, end):
        raise ValueError("Cabin and FAQ rates disagree or are not yet valid")
    times = single(r"What are the tour times\? (.*?) What is the duration of the tour\?", content)
    duration = single(r"What is the duration of the tour\? (.*?) What time should I meet for the tour\?", content)
    office = single(r"Where is your main office located\? Our office is located at (.*?) We are the only", content)
    days = single(r"Are you operating tours\? YES (Whale Watch tours are available [^.]+\.)", content)
    if ("check-in" not in times or "prior" not in times or "All year" not in times or
            "total" not in duration or "Minimum passenger numbers" not in content or "weather" not in content):
        raise ValueError("Changed tour information")
    # Quote only the published conditions. An absent or repeated note is unknown.
    patterns = {
        "fees": r"No charge applies to [^.]+\. No booking fee [^.]+\. No credit card [^.]+\.",
        "cancellation": r"No refunds will be given [^.]+cancellation (?:[^.]|\.(?=\d))+\.(?!\d)",
    }
    fare_notes = {}
    for key, pattern in patterns.items():
        matches = re.findall(pattern, content)
        if len(matches) == 1:
            fare_notes[key] = matches[0]
    # The FAQ gives the same guarantee twice, with slightly different wording.
    refunds = list(re.finditer(r"If your (?:Whale Watch )?tour does not see a whale\s*, "
                               r"[^.]+refund (\d+(?:\.\d+)?%) of (?:your|the) fare\.", content))
    if len({match[1] for match in refunds}) == 1:
        fare_notes["no_whale_refund"] = refunds[0][0]
    if cabin == "vip":
        food = re.findall(r"(Individual food packs [^.]+\.) ([^.]+\.) "
                          r"(Because the food packs [^.]+check-in [^.]+\.)", content)
        if len(food) == 1:
            first, middle, last = food[0]
            fare_notes["food"] = " ".join([first, middle, last] if "allerg" in middle.lower() else [first, last])
    return dict(fare_notes=fare_notes, operating_days=days, times_and_check_in=times, duration=duration, main_office=office,
                faq_price_from=stamp(start).isoformat(), faq_passenger=target, valid_to=end.isoformat())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("cabin", type=cabin_name, choices=CABINS)
    parser.add_argument("--json", action="store_true")
    url = FAQ
    try:
        args = parser.parse_args(argv)
        path, title, labels = CABINS[args.cabin]
        url = BASE + "/your-experience/our-tours/" + path + "/"
        fares, notes, end, skipped, missing = prices(fetch(url), args.cabin)
        today = nztime.now().date()
        primary = next((f["fare_nzd"] for f in fares if plain(f["passenger"]) == plain(labels[0])), None)
        fields = details(fetch(FAQ), args.cabin, primary, end, today)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Cannot verify Whale Watch data: {exc}", None
    else:
        meta = provenance(url, OWNER, licence="Copyright " + OWNER, latest_data=fields["faq_price_from"])
        notice = ("Expired fares. Current prices unknown. " if end < today else "") + NOTE
        meta.update(partial=bool(skipped or missing or not fares), skipped_count=len(skipped),
                    skipped=skipped, missing_passengers=missing)
        if skipped:
            notice += f" Skipped {len(skipped)} fares: " + ", ".join(r["passenger"] for r in skipped)
        if missing:
            notice += " Missing fare for " + ", ".join(missing)
        if not fares:
            notice = "No cabin fares listed. Current prices unknown. " + notice
        meta.update(**fields, cabin=title, conditions=notes, faq_url=FAQ, notice=notice,
                    currency="NZD", total=len(fares) + len(skipped), returned=len(fares), paging_complete=True)
        if args.json:
            print(json.dumps(result_envelope(fares, meta), ensure_ascii=False))
        else:
            print(f"{title} | {len(fares)} {'fare' if len(fares) == 1 else 'fares'} in NZD valid to {end}")
            print("{faq_passenger} rate from {faq_price_from}".format(**fields))
            print(notice)
            for row in fares:
                print(row["passenger"], row["fare_nzd"])
            print(*notes, *fields["fare_notes"].values(), fields["operating_days"], fields["main_office"],
                  fields["times_and_check_in"], fields["duration"], FAQ, sep="\n")
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
