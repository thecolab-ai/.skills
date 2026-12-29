#!/usr/bin/env python3
"""Read Transport Canberra fare sections with caps, transfer rules and exceptions."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import page_generated_comment, unstruck_prices, visible_html

OWNER = "Transport Canberra"
HOST = "www.transport.act.gov.au"
URL = "https://www.transport.act.gov.au/tickets-and-myway/fares"
RIGHTS = "ACT Government. Personal or internal non-commercial use subject to permission and terms."
TITLES = {"adult": "MyWay+ adult fares", "concession": "MyWay+ concession fares",
          "school": "MyWay+ student fares", "tertiary": "MyWay+ tertiary student fares",
          "ticket": "Single use ticket (previously 'cash ticket')", "card": "MyWay+ new card fee"}
POLICIES = ("Default fares for MyWay+", "Auto top up discounts on MyWay+")
ZONE = "Australia/Sydney"
MONEY = r"\$[0-9]+\.[0-9]{2}(?![\d.])"
PAUSE = "default fares are not being applied"
NOTE = ("AUD. Canberra local time. Preserve the transition notice with default fares, "
        "the free travel exceptions and the financial year for tertiary caps. "
        "The concession weekend cap asterisk has no clear explanation here. Eligibility unknown.")

# Also reject query-only page links on this resource when rel is omitted.
NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
    r"""|<a\b[^>]*\shref\s*=\s*["']?\?(?:[^"'<>\s#]*&(?:amp;)?)?page=\d+(?=[&\s"'#>])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Missing or unexpected fare terms")


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def category_name(value):
    name = plain(value)
    if name in TITLES:
        return name
    for key, title in TITLES.items():
        if name == plain(title):
            return key
    return {"school student": "school", "tertiary student": "tertiary",
            "single use ticket": "ticket", "cash ticket": "ticket",
            "new card": "card", "new card fee": "card"}.get(name, name)


def paragraph_values(raw):
    tags = re.findall(r"<(p|li|h[34])\b[^>]*>(.*?)</\1>", raw, re.S)
    return [clean(body) for _, body in tags]


def lines(raw):
    values = paragraph_values(raw)
    require(values and all(values) and len(values) == len(re.findall(r"<(?:p|li|h[34])\b", raw))
            == len(re.findall(r"</(?:p|li|h[34])>", raw)))
    require(clean(raw).replace(" ", "") == "".join(values).replace(" ", ""))
    return values


def sections(raw, expected, skipped=None, tertiary_change=None):
    chunks = re.split(r'<a [^>]*class="uikit-accordion__title [^"]*"[^>]*>(.*?)</a>', raw, flags=re.S)
    require(not clean(chunks[0]) and [clean(t) for t in chunks[1::2]] == list(expected))
    result = []
    for label, chunk in zip(expected, chunks[2::2], strict=True):
        # Shared policy must agree even if the fare lines cannot be returned.
        if label == TITLES["tertiary"] and tertiary_change is not None:
            require(clean(chunk).count("monthly tertiary student fare cap") == 1
                    and tertiary_change in paragraph_values(chunk))
        try:
            unstruck_prices(chunk)
            title, *body = lines(chunk)
            require(title == label and body)
        except ValueError:
            if skipped is None:
                raise
            skipped.append(label)
            body = None
        result.append(body)
    return result


def verify(key, body):
    text = " ".join(body)
    prices = re.findall(MONEY, text)
    require(len(prices) == text.count("$"))
    daily = rf"Daily: {MONEY} weekdays/{MONEY} weekends and public holidays"
    if key == "ticket":
        require(len(prices) == 6 and re.fullmatch(
            rf"Adult Single: {MONEY} {daily} Concession Single: {MONEY} {daily}", text))
    elif key == "card":
        require(len(prices) == 2 and re.fullmatch(rf"Adult: {MONEY} Concession: {MONEY} Holders of .+: Free", text))
    else:
        prefix, rest = text.split(" Daily cap ")
        cap, rest = rest.split(" Monthly cap ")
        month, default = rest.split(" Default fare ")
        require("calendar month" in month and "same payment method" in month and PAUSE in default
                and re.match("An additional charge of " + MONEY + " ", default))
        require(re.fullmatch(rf"Weekday: {MONEY} Weekend and public holiday: {MONEY}\*?", cap))
        require(len(prices) == (4 if key == "tertiary" else 5))
        if key == "tertiary":
            require("full time" in prefix and re.search("All days and times: " + MONEY + "$", prefix))
        elif key == "school":
            require("primary and secondary" in prefix and "gazetted" in default
                    and re.search(rf"School days\*: {MONEY} Non-school days: {MONEY}$", prefix))
        else:
            require(re.match(rf"Peak: {MONEY} Off-peak: {MONEY} ", prefix))
            if key == "concession":
                require("free for some" in prefix)


def parse(page, now):
    page = visible_html(page, keep_scripts=True, markers={"comment": page_generated_comment}, prices=True)
    require(page.count("</html>") == 1 and "\ufffd" not in page
            and not NEXT_LINK.search(page) and not re.search(r'class="[^"]*pagin', page, re.I))
    stamp, = re.findall(r"Page generated:\s*(\d+ \w+ \d{4} \d\d:\d\d:\d\d)", page)
    generated = datetime.strptime(stamp, "%d %B %Y %H:%M:%S").replace(tzinfo=ZoneInfo(ZONE))
    require(generated <= now + timedelta(minutes=5))
    updated, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    modified = datetime.strptime(updated, "%Y-%m-%d").date()
    require(modified <= generated.date())
    (intro, start, fares, rules), = re.findall(
        r'(<p>MyWay\+ calculates.*?)<h2 id="fares">Fares</h2><p id="fares">'
        r'The following fares came into effect on (.*?)\.</p>(.*?)'
        r'<h2 id="conditions">MyWay\+ conditions</h2>(.*?)<h2 id="infringements">Infringements</h2>', page, re.S)
    effective = datetime.strptime(start, "%A %d %B %Y").date()
    require(start.startswith(effective.strftime("%A ")) and effective <= generated.date())
    opening = lines(intro)
    require("90-minute transfer" in intro and "does not apply" in intro and PAUSE in intro)
    where = '<div class="uikit-accordion">'
    general, more = rules.split(where)
    conditions = lines(general)
    default, discount = sections(more, POLICIES)
    require(PAUSE in " ".join(default) and "does not apply to daily fare caps" in " ".join(discount))
    text = " ".join(conditions)
    require(all(x in text for x in ("Off-peak discounts", "no off-peak discount for pre-paid tickets",
                                     "paid trip cap", "same payment method", "proof of concession")))
    # The same temporary change appears under tertiary fares and general conditions.
    change, = [line for line in conditions if "monthly tertiary student fare cap" in line]
    rows, skipped = [], []
    for key, body in zip(TITLES, sections(fares, TITLES.values(), skipped, change), strict=True):
        if body is None:
            continue
        try:
            verify(key, body)
        except ValueError:
            skipped.append(TITLES[key])
            continue
        rows.append(dict(category=key, heading=TITLES[key], lines=body))
    require(rows)
    year, = re.findall(r"^From 1 July (\d{4}),", change)
    end = datetime(int(year) + 1, 6, 30).date()
    require("financial year" in change and f"{year}-{str(end.year)[2:]}" in change
            and f"{year}-07-01" <= now.astimezone(ZoneInfo(ZONE)).date().isoformat() <= end.isoformat())
    notes = dict(latest_data=updated, effective_from=effective.isoformat(), page_generated=generated.isoformat(),
                 overview=opening, conditions=conditions, default_fares=default, auto_top_up=discount)
    if skipped:
        notes.update(partial=True, skipped=len(skipped), skipped_rows=skipped)
    for key, url in (("concessions_url", f"https://{HOST}/tickets-and-myway/concessions"),
                     ("conditions_url", URL + "/conditions")):
        if f'href="{url}"' in intro + rules:
            notes[key] = url
    return rows, notes


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", type=category_name, choices=TITLES, help="school covers primary and secondary students")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    meta.update(timezone=ZONE, notice=NOTE)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
        require(final == URL)
        now = datetime.now(timezone.utc)
        rows, notes = parse(raw.decode(), now)
        if now - datetime.fromisoformat(notes["page_generated"]) > timedelta(days=1):
            meta["notice"] += " Page generated over 24 hours ago. Fares may have changed."
        selected = [r for r in rows if not args.category or args.category == r["category"]]
        meta.update(notes, total=len(TITLES), returned=len(selected), paging_complete=True,
                    retrieved_at=now.isoformat().replace("+00:00", "Z"))
        if notes.get("skipped"):
            meta["notice"] += f" Skipped {notes['skipped']} sections. " + ", ".join(notes["skipped_rows"])
        require(selected)
        result = result_envelope(selected, meta)
    except Invalid as exc:
        result = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        result = error_envelope(3, "Missing Canberra time zone data", meta)
    except nzfetch.FetchError as exc:
        result = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                f"Network failure: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError):
        result = error_envelope(6, "Cannot verify Transport Canberra fare sections, dates and conditions", meta)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, RIGHTS)
        print("{returned} of {total} sections · effective {effective_from} · page modified {latest_data} · "
              "retrieved {retrieved_at}".format(**meta))
        print(meta["notice"], *meta["overview"], sep="\n")
        for r in selected:
            print(r["heading"], *r["lines"], sep="\n")
        print("MyWay+ conditions", *meta["conditions"], POLICIES[0], *meta["default_fares"],
              POLICIES[1], *meta["auto_top_up"], sep="\n")
        for key in ("conditions_url", "concessions_url"):
            if key in meta:
                print(meta[key])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
