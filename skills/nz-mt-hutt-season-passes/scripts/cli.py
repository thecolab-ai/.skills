#!/usr/bin/env python3
"""Read published NZSki visitor information."""
import argparse
from datetime import datetime, timezone
import html
import re
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.mthutt.co.nz/shop-all/"
OWNER = "NZSki"
LICENCE = "Copyright NZSki. No open licence identified."
PAGES = {"mt-hutt": "mt-hutt-season-pass", "3-peak": "3-peak-pass"}
NAMES = {"mt-hutt": "Mt Hutt Season Pass", "3-peak": "3 Peak Season Pass"}
GROUPS = {"adult", "child", "student", "senior"}
SCOPE = ("Advertised dollar amounts per pass, NZD assumed. First Tracks is separate. "
         "Table includes expired and future prices. Junior rows hidden and blank. "
         "Dates local to Pacific/Auckland assumed. Some years omitted and tooltip periods may overlap. "
         "Site publication is not a price update. Current offer and eligibility unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def topic_name(value):
    return plain(value).replace(" ", "-")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).replace("\u200d", "").split())


def price(item, group, topic, tier):
    hint, = re.findall(r'data-tooltip-content="([^"]+)"', item)
    label, = re.findall(r'<div class="(?:u-text-dark u-d-inline|u-d-inline u-text-dark)">([^<]+)</div>', item)
    addon = "Mt Hutt First Tracks" if topic == "mt-hutt" else "First Tracks Add On"
    # The hidden crossed-out duplicate must agree. Reject active sale markup.
    pattern = (re.escape(clean(tier + " " + label)) + r" \$ ([1-9]\d*) \$ \1 \$ "
               + re.escape(addon) + r" \$ ([1-9]\d*)")
    amounts = re.fullmatch(pattern, clean(item))
    if (not amounts or item.count('class="u-d-flex cc-gap-sm w-condition-invisible"') != 1
            or item.count('class="text-strike u-text-medium') != 1 or not clean(hint) or not clean(label)):
        raise ValueError(f"Unverified {group} prices or conditions")
    return dict(group=group, tier=clean(tier), sale_label=clean(label), tooltip=clean(hint),
                pass_dollars=int(amounts[1]), first_tracks_add_on_dollars=int(amounts[2]))


def pass_notes(markup):
    """Keep the product's own wording, outside the pricing and related-product cards."""
    patterns = {
        "season": r"<h6>What(?:&#x27;|')s Included In (\d{4}) Season Passes</h6>",
        "ages": r'Ages:</div>\s*<p\b[^>]*>(.*?)</p>',
        "age_group_definition": r'Age Group Definitions</strong></p>\s*<p>(.*?)</p>',
        "first_tracks_access": r'<li><strong>(First Tracks Season Pass</strong>.*?)</li>',
        "blackouts": r'<li><strong>(No holiday blackouts</strong>.*?)</li>',
        "night_ski": r'<li><strong>(Free Night Ski\s*</strong>.*?)</ul>\s*</li>',
    }
    notes = {}
    for key, pattern in patterns.items():
        matches = re.findall(pattern, markup, re.S)
        if len(matches) == 1 and clean(matches[0]):
            notes[key] = clean(matches[0])
    return notes


def parse(page, topic):
    title = NAMES[topic]
    if (page.count("</html>") != 1 or "\ufffd" in page
            or re.search(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'/>])""", page, re.I)
            or re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S) != [title]
            or re.findall(r'<link href="([^"]+)" rel="canonical"', page) != [URL + PAGES[topic]]):
        raise ValueError("Wrong or incomplete NZSki product page")
    stamp, = re.findall(r"<!-- Last Published: (.*?) \(Coordinated Universal Time\) -->", page)
    published = datetime.strptime(stamp, "%a %b %d %Y %H:%M:%S GMT%z")
    if published > datetime.now(timezone.utc):
        raise ValueError("Future website publication date")
    before, block = page.split('<div id="pricing-table" data-scroll="mid" class="pricing-tabs">')
    table, _ = block.split('<div id="pricing-by-day"')
    markup = before.split("</h1>")[-1]
    intro = clean(markup)
    student, = re.findall(r"Student Passes Eligibility Requirements (To be eligible .*?prior to use\.)", intro)
    access, = re.findall(r"Unlimited skiing - (.+?) No holiday blackouts", intro)
    if "Mt Hutt" not in access or (topic == "3-peak" and not all(
            name in access for name in ("Coronet Peak", "The Remarkables"))):
        raise ValueError("Unknown pass coverage")
    parts = re.split(r'<div data-panel="([^"]+)" class="promo-accordion-wrap pricing[^"]*">', table)
    if ("pagination" in table or set(parts[1::2]) != GROUPS | {"junior"} or len(parts[1::2]) != len(GROUPS) + 1
            or table.count("data-panel=") != len(parts[1::2])):
        raise ValueError("Changed age groups")
    rows, skipped = [], []
    required = ("Super Earlybird", "Earlybird", "In Season", "Pass Renewal" if topic == "3-peak" else "Renewal")
    tier_lists = []
    for group, panel in zip(parts[1::2], parts[2::2]):
        heading, *items = panel.split('<div class="pricing-tab__item-wrap')
        if not items or clean(heading).lower() != group:
            raise ValueError("Missing or mislabeled price group")
        if group == "junior":
            if any(not item.startswith(' w-condition-invisible">') for item in items):
                raise ValueError("Junior pricing changed")
            continue
        if any(not item.startswith('">') for item in items):
            raise ValueError("Unexpected hidden pass tier")
        tiers = []
        for number, item in enumerate(items, 1):
            labels = re.findall(r'<div class="_w-semibold u-d-inline capitalize">([^<]+)</div>', item)
            tier = clean(labels[0]) if len(labels) == 1 else None
            # Extra sale tiers are valid if all panels agree and still include every required tier.
            recognised = tier and (len(items) > len(required)
                                   or any(plain(tier).startswith(plain(prefix)) for prefix in required))
            tiers.append(tier if recognised else None)
            try:
                if not recognised:
                    raise ValueError("Unrecognised tier")
                rows.append(price(item[2:], group, topic, labels[0]))
            except ValueError:
                skipped.append(dict(group=group, tier=tier, row=number,
                                    reason="Unverified tier, price, add-on or sale conditions"))
        tier_lists.append(tiers)
    # A missing label may be skipped. Never infer its price or tier from another panel.
    baseline = next((tiers for tiers in tier_lists if None not in tiers), None)
    if (not baseline or not all(any(plain(t).startswith(plain(prefix)) for t in baseline) for prefix in required)
            or len(set(baseline)) != len(baseline)):
        raise ValueError("Missing or duplicate price tiers")
    for tiers in tier_lists:
        if len(tiers) != len(baseline) or any(t and t != b for t, b in zip(tiers, baseline)):
            raise ValueError("Inconsistent price tiers")
    if {r["group"] for r in rows} != GROUPS:
        raise ValueError("No verifiable prices for a published age group")
    return rows, dict(product=title, access=access, student_requirements=student,
                      site_published=published.isoformat(), skipped_count=len(skipped),
                      skipped=skipped, **pass_notes(markup))


def fetch_text(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **opts)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() not in {expected.netloc, expected.netloc + ":443"}
            or actual.path.rstrip("/") != expected.path.rstrip("/") or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", type=topic_name, choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url += PAGES[args.topic]
        page = fetch_text(url, timeout=20, allowed_hosts={"www.mthutt.co.nz"})
        rows, details = parse(page, args.topic)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Source format error: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=details["site_published"])
        meta.update(topic=args.topic, total=len(rows), paging_complete=True, partial=True, scope=SCOPE, **details)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(details["product"], details["access"], SCOPE, sep=" | ")
            if "season" in details:
                print("Season", details["season"])
            for key in ("ages", "age_group_definition", "blackouts", "night_ski", "first_tracks_access"):
                if key in details:
                    print(details[key])
            print(details["student_requirements"])
            if details["skipped_count"]:
                print("Skipped offers", details["skipped_count"])
                for item in details["skipped"]:
                    print(item["group"], item["row"], item["tier"] or "unknown tier", item["reason"], sep=" | ")
            print(f"{len(rows)} offers | group | tier | sale label | tooltip | pass $ | First Tracks add-on $")
            for row in rows:
                print(*row.values(), sep=" | ")
            print(f"{url} | Site published {details['site_published']} | Retrieved {meta['retrieved_at']}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
