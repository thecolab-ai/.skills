#!/usr/bin/env python3
"""Read WA recreational fishing licence cards and accompanying conditions."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Western Australian Department of Primary Industries and Regional Development"
HOST = "www.dpird.wa.gov.au"
SITE = "https://" + HOST
URL = SITE + "/individuals/recreational-fishing/get-a-recreational-fishing-licence/"
LICENCE = "State of Western Australia. Commercial reuse requires prior written permission."
NOTE = ("Page modification time only. Fee effective date and currency of these terms unknown. "
        "Check the linked form with DPIRD before relying on amounts. No permission to fish inferred.")
HEADINGS = ["Licence fee discounts", "Concessions", "Customary fishing",
            "Recreational fishing by commercial fishing licence holders"]
ACTIVITIES = {"Recreational fishing from a boat (statewide)", "Net fishing (haul, set and throw)",
              "South-west freshwater angling", "Rock lobster", "Abalone", "Marron"}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete or changed WA licence schedule")


def text(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def one(pattern, body):
    value, = re.findall(pattern, body, re.S)
    return value


def link(path):
    require(re.fullmatch(r"/(?:individuals/recreational-fishing|siteassets/documents/fisheries)/[a-zA-Z0-9_/-]+(?:\.pdf)?", path))
    return SITE + path


def fees(section):
    listing = one(r'<ul class="card__list card-icons__list">(.*?)</ul>', section)
    cards = re.findall(r'<li class="card__item\s+card-icons__item">(.*?)</li>', listing, re.S)
    require(len(cards) == section.count("<li") == section.count("</li>") == len(ACTIVITIES))
    rows = []
    for card in cards:
        name = text(one(r'<div class="card__title">(.*?)</div>', card))
        amount = text(one(r'<div class="card__desc">(.*?)</div>', card))
        require(re.fullmatch(r"\$[1-9][0-9]*(?:\.00)?", amount))
        guide = link(one(r'<a href="([^"]+)"', card))
        rows.append(dict(activity=name, listed_fee_aud=int(amount[1:].split(".")[0]), guide_url=guide))
    require({r["activity"] for r in rows} == ACTIVITIES)
    return rows


def concessions(panel):
    intro, age_note = [text(p) for p in re.findall(r"<p>(.*?)</p>", panel, re.S)]
    require("half the fee" in intro and "under the age of 16" in age_note
            and "south-west freshwater angling licence" in age_note)
    # Keep the four numbered items in order. Item 4 explicitly refers back to 3.
    numbered = one(r"<ol>(.*)</ol>", panel)
    nested = one(r"<ol>(.*?)</ol>", numbered)
    options = [text(li) for li in re.findall(r"<li>(.*?)</li>", nested, re.S)]
    require(len(options) == 3 and all(options))
    numbered = numbered.replace("<ol>" + nested + "</ol>", " " + " / ".join(map(html.escape, options)))
    items = [text(li) for li in re.findall(r"<li>(.*?)</li>", numbered, re.S)]
    require(len(items) == 4 and panel.count("<li") == panel.count("</li>") == 7)
    for expected, item in zip(("16", "Seniors Card", "pension", "referred to in 3"), items):
        require(expected in item)
    return [intro, *(f"{i}. {item}" for i, item in enumerate(items, 1)), age_note]


def parse(doc):
    require("</html>" in doc and "\ufffd" not in doc and 'rel="next"' not in doc)
    stamp = one(r'<meta name="article:modified_time" property="article:modified_time" content="([^"]+)"', doc)
    modified = datetime.fromisoformat(stamp)
    require(modified.tzinfo and modified <= datetime.now(timezone.utc))
    main = one(r"<main\b[^>]*>(.*?)</main>", doc)
    require(text(one(r"<h1\b[^>]*>(.*?)</h1>", main)) == "Get a recreational fishing licence")
    form = link(one(r'<a href="([^"]+)"[^>]*>Download form</a>', main))
    section = one(r"<h2>What you need a licence for in Western Australia</h2>(.*?)<h2>Amend your licence</h2>", main)
    rows = fees(section)
    blocks = main.split('<span class="accordion__title">')
    require([b.split("<")[0] for b in blocks[1:]] == HEADINGS)
    discount = text(one(r"<p>(.*?)</p>", blocks[1]))
    require("single transaction" in discount and "%" in discount)
    reduced = concessions(blocks[2])
    customary = [text(p) for p in re.findall(r"<p>(.*?)</p>", blocks[3], re.S)]
    require(len(customary) == 4 and "customary law" in customary[0] and "personal use" in customary[1]
            and "identify gear" in customary[2] and "normal fees" in customary[3])
    paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", main, re.S)]
    def paragraph(contains):
        result, = [p for p in paragraphs if contains in p]
        return result
    terms = dict(receipt=paragraph("receipt for your licence"), validity=paragraph("Licences are valid"),
                 carry=paragraph("must be carried"), discount=discount, concessions=reduced,
                 customary_licence=[customary[0], customary[1], customary[3]],
                 commercial_holder=paragraph("Commercial fishing licence (CFL) holders"))
    return stamp, form, terms, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--activity", help="part of an activity name")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = args.activity.strip().casefold() if args.activity is not None else None
        if term == "":
            raise Invalid("Supply a nonblank activity name")
        doc = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700000)
        stamp, form, terms, rows = parse(doc)
        matches = [r for r in rows if not term or term in r["activity"].casefold()]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows), returned=len(matches), paging_finished=True, note=NOTE,
                    currency="AUD", application_form=form, conditions=terms)
        if not matches:
            raise Invalid("No matching activity on this licence page. Licence requirements unknown.")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        code, message = 6, f"Could not verify WA fishing licence page ({exc})"
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL)
        print(f"{m['returned']}/{m['total']} activities, page modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(NOTE, m["application_form"])
        for row in data["results"]:
            print(row["activity"], "AUD", row["listed_fee_aud"], row["guide_url"])
        for key, value in m["conditions"].items():
            print(key.replace("_", " ").title())
            print("\n".join(value) if isinstance(value, list) else value)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
