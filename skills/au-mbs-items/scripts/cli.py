#!/usr/bin/env python3
"""Read one fixed-fee Medicare Benefits Schedule item for personal reference."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www9.health.gov.au/mbs/"
OWNER = "Department of Health, Disability and Ageing"
TERMS = "© Commonwealth of Australia. Personal non-commercial use only. Retain copyright and disclaimer notices."
NOTE = ("Published MBS amounts in AUD. Actual charges, eligibility, applicable benefit and currency of "
        "the listing are unknown. Check the linked item and associated notes. No note text or gap calculation included.")
MONEY = r"\$[0-9]+(?:,[0-9]{3})*\.[0-9]{2}"
DATE_LABELS = {"Item Start Date:": "item_start", "Description Updated:": "description_updated",
               "Schedule Fee Updated:": "fee_updated"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    value = re.sub(r"<(?:br\b[^>]*|/p|/div|/li)>", " ", value, flags=re.I)
    return " ".join(unescape(re.sub(r"<[^>]*>", "", value)).split())


def item_number(value):
    # Normalise the label only. Never join separate runs of digits.
    match = re.fullmatch(r"""([^0-9]*?)([1-9][0-9]{0,4})[\s"'’”]*""", value)
    if match:
        prefix, number = match.groups()
        label = prefix.rstrip().removesuffix("#").rstrip()
        if (re.fullmatch(r"""[\s"'‘“]*#?\s*""", prefix)
                or (not re.search(r"[-\u2010-\u2015\u2212]$", label)
                    and plain(label) in {"mbs", "item", "mbs item"})):
            return number
    raise Invalid("Supply a one to five digit MBS item without leading zeros")


def classification(header):
    labels = dict(group=None, subgroup=None, subheading=None)
    header = re.sub(r"<(strong|em|b|i|span)\b[^>]*>([^<]*)</\1>", r"\2", header, flags=re.I)
    pairs = re.findall(r'<div class="span3 result-text">(.*?)</div>\s*'
                       r'<div class="span9 result-text">([^<]*)</div>', header, re.S)
    if header.count(' result-text"') != 2 * len(pairs):
        raise ValueError("Incomplete item classification")
    for label, value in pairs:
        key = plain(text(label))
        if key not in labels or labels[key] or not text(value):
            raise ValueError("Ambiguous item classification")
        labels[key] = text(value)
    return labels


def note_ids(body, skipped):
    """Read item links only, including named links such as Multiple Operation Rule."""
    ids = []
    for href, label in re.findall(r"""<a\b[^>]*\bhref=["']([^"']+)["'][^>]*>(.*?)</a>""", body, re.I | re.S):
        query = parse_qsl(unescape(href).partition("?")[2], keep_blank_values=True)
        if ("type", "note") not in query:
            continue
        codes = [v for k, v in query if k == "q"]
        pattern = r"[A-Z]+\.\d+\.\d+[A-Z]?"
        if (len(codes) != 1 or not re.fullmatch(pattern, codes[0])
                or (re.fullmatch(pattern, text(label)) and text(label) != codes[0])):
            skipped.append("Note link " + (text(label) or str(len(ids) + 1)))
        elif codes[0] not in ids:
            ids.append(codes[0])
    return ids


def benefit_rows(amounts, skipped):
    parts = re.split(r" (?=[0-9]+%)", amounts)
    matches = [re.fullmatch(r"([0-9]+%)(.*)", part) for part in parts]
    if not all(matches):
        raise ValueError("Unrecognised benefit layout")
    rates = Counter(match[1] for match in matches)
    rows = []
    for match in matches:
        rate, rest = match.groups()
        amount = re.fullmatch(rf"\s*=\s*({MONEY})", rest)
        if rates[rate] > 1 or rate not in {"75%", "85%", "100%"} or not amount:
            skipped.append("Benefit " + rate)
        else:
            rows.append(dict(rate=rate, amount_aud=amount[1]))
    if not rows:
        raise ValueError("No verifiable benefit amounts")
    return rows


def parse(page, number, today):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<!--(?! End of popover-content -->).*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    heading, = re.findall("<h1>(.*?)</h1>", page, re.S)
    title = text(heading)
    if not title.endswith(" " + number) or plain(title.rsplit(" ", 1)[0]) != "medicare benefits schedule item":
        raise ValueError("Different item returned")
    for label in re.findall(r'<p class="strapline">(.*?)</p>', page, re.S):
        if text(label) != "Search Results for Item " + number:
            raise ValueError("Different search result returned")
    if re.search(r"""<meta\b[^>]*http-equiv\s*=\s*['"]?refresh\b|"""
                 r"""<(?:title|h[12])\b[^>]*>[^<]*(?:unavailable|maintenance|outage)""", page, re.I):
        raise ValueError("Redirect or outage page")
    message = f"No records found for Item {number}."
    if re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", unescape(page), re.I):
        raise ValueError("Paged MBS item response")
    if "No records found" in page:
        section = page.split("</h1>", 1)[1].split('<div class="legend">', 1)
        if (len(section) != 2 or page.count("No records found") != 1
                or not re.fullmatch(
                    r'\s*<p class="strapline">Search Results for Item ' + number
                    + r'</p>\s*</div>\s*</div>\s*<p>\s*</p>\s*<p>' + re.escape(message)
                    + r' If you reached this page using a bookmark, the bookmark may now be out of date\.\s*<br>\s*'
                      r'Use the Search facility to search MBS Online again\.\s*</p>\s*<hr />\s*', section[0])
                or re.search(r"""popover-content|<h3>Category|Schedule Fee|"""
                             r"""maintenance|unavailable|unable to load|Fee:|Benefit:|class="pager"|<template\b|"""
                             r"""display\s*:\s*none|visibility\s*:\s*hidden|<[a-z][^>]*\shidden(?=[\s=/>])""", page, re.I)):
            raise ValueError("Conflicting MBS item response")
        return None
    item, separator, _ = page.partition('<ul class="pager">')
    if re.search(r"<(?:del|s|strike|template)\b|line-through|display\s*:\s*none|"
                 r"visibility\s*:\s*hidden|<[a-z][^>]*\shidden(?=[\s=/>])", item, re.I):
        raise ValueError("Withdrawn item text or amount")
    if not separator or item.count('class="popover-content"') != 1 or f'id="pop{number}_content"' not in item:
        raise ValueError("Item boundary or number changed")
    category, = re.findall("<h3>(Category [^<]+)</h3>", item)
    popover, body = item.split("<!-- End of popover-content -->")
    if any(n != number for n in re.findall(r"<h4>(\d+) - Additional Information</h4>", popover)):
        raise ValueError("Different item details returned")
    fields = re.findall(r'<div class="span8">([^<]+)</div>\s*<div class="span4">([^<]*)</div>', popover)
    if [k for k, _ in fields] != list(DATE_LABELS):
        raise ValueError("Unexpected item dates")
    dates = {}
    for key, stamp in fields:
        day = datetime.strptime(stamp.strip(), "%d-%b-%Y").date()
        if day > today:
            raise ValueError("Future item or update date")
        dates[DATE_LABELS[key]] = day.isoformat()
    before, price = body.split("<p><b>Fee:</b>")
    header, description = before.rsplit('<div class="row-fluid">', 1)
    if not text(description) or "<p" not in description or "result-text" in description:
        raise ValueError("Missing item description")
    line, tail = price.split("</p>", 1)
    if line.count("<b>Benefit:</b>") != 1 or "Benefit:" in tail or "Fee:" in tail:
        raise ValueError("Unsupported or ambiguous benefits")
    fee, amounts = [text(s) for s in line.split("<b>Benefit:</b>")]
    if not re.fullmatch(MONEY, fee):
        raise ValueError("Not a recognised fixed schedule fee")
    skipped = []
    benefits = benefit_rows(amounts, skipped)
    cap = None
    if "Extended Medicare Safety Net Cap" in tail:
        cap, = re.findall(rf"Extended Medicare Safety Net Cap:\s*({MONEY})$", text(tail))
    return dict(item=number, category=text(category), description=text(description), **dates,
                **classification(header), note_ids=note_ids(body, skipped), skipped=skipped,
                fee_aud=fee, benefits=benefits,
                extended_medicare_safety_net_cap_aud=cap)


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                       allowed_hosts=["www9.health.gov.au"], timeout=15, max_bytes=4_000_000)
    actual, expected = urlsplit(final), urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(actual.query, keep_blank_values=True) if not k.startswith("utm_")]
    if (actual.scheme != expected.scheme or actual.netloc != expected.netloc
            or actual.path.removesuffix("/") != expected.path or query != parse_qsl(expected.query)):
        raise ValueError("Redirect changed the requested MBS item")
    return raw.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("item", type=item_number, help='MBS number, e.g. 23 or "MBS item 23"')
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, OWNER, licence=TERMS)

    try:
        args = parser.parse_args(argv)
        url = ROOT + "fullDisplay.cfm?q=" + args.item
        page = fetch_page(url)
        row = parse(page, args.item, datetime.now(ZoneInfo("Australia/Sydney")).date())
        info = meta()
        if row is None:
            info.update(total=0, paging_complete=True, warning="No MBS item listed. Amounts unknown.")
            return result_envelope([], info)
        skipped = row.pop("skipped")
        info.update(latest_data=max(row[k] for k in DATE_LABELS.values()), currency="AUD",
                    total=1, paging_complete=True, warning=NOTE, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope([row], info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Could not verify fixed MBS amounts: {exc}", meta())


def main(argv):
    result = run(argv)
    info = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(TERMS, OWNER, info["source_url"], "retrieved", info["retrieved_at"])
        print(info["warning"])
        if not result["results"]:
            return 0
        row, = result["results"]
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], ", ".join(info["skipped"]))
        print(row["item"], row["category"], row["description"], sep=" | ")
        for key in ("group", "subgroup", "subheading"):
            if row[key]:
                print(key.title(), row[key])
        if row["note_ids"]:
            print("Linked notes", ", ".join(row["note_ids"]))
        for label, field in DATE_LABELS.items():
            print(label, row[field])
        print("Schedule fee", row["fee_aud"])
        for benefit in row["benefits"]:
            print("Benefit", benefit["rate"], benefit["amount_aud"])
        print("Extended Medicare Safety Net cap", row["extended_medicare_safety_net_cap_aud"] or "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
