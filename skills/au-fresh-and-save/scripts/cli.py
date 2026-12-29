#!/usr/bin/env python3
"""Read one Fresh & Save Food Warehouse price comparison in Australia."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.freshandsave.com.au"
BASE = f"https://{HOST}/price-comparison/"
OWNER = "Fresh & Save Food Warehouse"
TERMS = f"https://{HOST}/terms-of-use/"
RIVALS = {"coles": ("main", "Coles"), "aldi": ("aldi", "ALDI")}
STATES = {"armidale": "NSW", "grafton": "NSW", "beerwah": "QLD", "deagon": "QLD", "eagleby": "QLD",
          "hervey-bay": "QLD", "maryborough": "QLD", "morayfield": "QLD", "richlands": "QLD"}
NOTICE = ("Fresh & Save comparison only. Its own prices update daily and competitor checks weekly. "
          "Comparable products can differ. Multi-buys excluded. Missing lines and stock unknown. "
          "Meat and produce basis stated as 1 kg, but some labels specify each or packs. "
          "Keep labels as printed. Totals cover the whole displayed basket before filtering.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=12, allowed_hosts={HOST}, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8", "replace")


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, source, field):
    source = visible_html(source)
    values = re.findall(pattern, source, re.S)
    if len(values) != 1:
        raise ValueError(f"Missing or ambiguous {field}")
    return values[0]


def stores(doc):
    doc = visible_html(doc)
    block = single(r'<ul class="fnspc__picker-list">(.*?)</ul>', doc, "store picker")
    entries = re.findall(r"<li\b[^>]*>(.*?)</li>", block, re.S)
    if not entries or len(entries) != block.count("<li"):
        raise ValueError("Changed store directory")
    rows, skipped, seen = [], [], set()
    for index, entry in enumerate(entries, 1):
        links = re.findall(r'href="' + re.escape(BASE) + r'([a-z-]+)/"[^>]*>([^<]+)</a>', entry)
        if len(links) != 1:
            skipped.append(text(entry) or f"store {index}")
            continue
        key, name = links[0]
        if key not in STATES or key in seen or plain(name).replace(" ", "-") != key:
            skipped.append(key)
            continue
        seen.add(key)
        rows.append(dict(store=text(name), state=STATES[key], url=BASE + key + "/"))
    if not rows:
        raise ValueError("No verifiable store links")
    return rows, skipped, sorted(STATES.keys() - seen)


def report_skips(info, skipped):
    info.update(skipped=skipped, skipped_count=len(skipped))
    if skipped:
        info["partial"] = True
        info["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."


def pair(source, rival, *, empty=False):
    labels = [text(s) for s in re.findall(r'<span class="fnspc__cell-label">(.*?)</span>', source)]
    amounts = re.findall(r'<span class="fnspc__amount">\$(\d{1,5}\.\d{2})</span>', source)
    if (labels != ["Fresh & Save", rival] or len(amounts) != 2 or source.count('class="fnspc__amount"') != 2
            or any((Decimal(a) == 0) != empty for a in amounts)):
        raise ValueError("Unexpected retailer, currency or amount")
    return amounts


def prices(doc, store, vs, today):
    doc = visible_html(doc, prices=True)
    panel_id, rival = RIVALS[vs]
    heading = single(r'<h2 class="fnspc__store">(.*?)</h2>', doc, "store")
    if text(heading).casefold() != store.replace("-", " ") or f'data-store="{store}"' not in doc:
        raise ValueError("Returned store differs from request")
    # A missing date must never fall through to the next competitor's panel.
    panels = re.split(r'<div class="fnspc__panel [^"]*"', doc)[1:]
    matching = [p for p in panels if p.lstrip().startswith(f'id="fnspc-panel-{panel_id}"')]
    if len(matching) != 1:
        raise ValueError(f"Missing or ambiguous {rival} panel")
    panel = matching[0]
    date_block = single(r'<p class="fnspc__updated">(.*?)</p>', panel, "date")
    stamp = single(r"^Prices last updated (\d{1,2} [A-Za-z]+ \d{4})$", text(date_block), "price date")
    as_of = datetime.strptime(stamp, "%d %B %Y").date()
    if as_of > today:
        raise ValueError(f"Price comparison future dated ({as_of})")
    total = int(single(r"Based on (\d+) comparable lines\.", panel, "line count"))
    totals = pair(single(r'<div class="fnspc__totals">(.*?)</div>', panel, "basket totals"), rival, empty=total == 0)
    table = single(r'<table class="fnspc__table">(.*?)</table>', panel, "price table")
    header = single(r"<thead>(.*?)</thead>", table, "headings")
    if text(header) != f"Product Fresh & Save {rival}":
        raise ValueError("Changed price columns")
    body = single(r"<tbody>(.*?)</tbody>", table, "body")
    entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if not total and (body.strip() or panel.count("fnspc__amount") != 2 or "fnspc__product-name" in panel
                      or re.search(r"""maintenance|unavailable|unable to load|rel\s*=\s*['"]?next\b""", doc, re.I)):
        raise ValueError("Inconsistent empty basket")
    if total > 50 or len(entries) != total or body.count("<tr") != total or body.count("</tr>") != total:
        raise ValueError("Missing or incomplete price rows")
    names = [re.findall(r'<span class="fnspc__product-name">(.*?)</span>', entry, re.S) for entry in entries]
    labels = [text(parts[0]) if len(parts) == 1 else None for parts in names]
    counts = Counter(labels)
    rows, skipped = [], []
    for index, (entry, name) in enumerate(zip(entries, labels), 1):
        try:
            if not name or counts[name] != 1 or entry.count("<td") != 2 or entry.count("</td>") != 2:
                raise ValueError("Blank, repeated or incomplete product")
            ours, theirs = pair(entry, rival)
        except ValueError:
            skipped.append(name or f"line {index}")
            continue
        rows.append(dict(product=name, fresh_and_save_aud=ours, competitor_aud=theirs))
    if total and not rows:
        raise ValueError("No verifiable prices. Skipped " + ", ".join(skipped))
    for field, amount in zip(("fresh_and_save_aud", "competitor_aud"), totals):
        subtotal = sum(Decimal(r[field]) for r in rows)
        if (not skipped and subtotal != Decimal(amount)) or subtotal > Decimal(amount):
            raise ValueError("Product prices do not reconcile to the published basket")
    info = dict(store=text(heading), state=STATES[store], competitor=rival, partial=total < 50, latest_data=as_of.isoformat(),
                basket_fresh_and_save_aud=totals[0], basket_competitor_aud=totals[1], warning=NOTICE)
    report_skips(info, skipped)
    if skipped:
        info["warning"] += " Published basket totals cannot be fully checked."
    # Only quote the store's own whole-basket figures from this rival's panel.
    savings = re.findall(r'<p class="fnspc__saving-label">vs ([^<]+)</p>\s*'
                         r'<p class="fnspc__saving-amount">\$(\d+\.\d{2})</p>\s*'
                         r'<p class="fnspc__saving-percent">(\d+(?:\.\d+)?%)</p>', panel)
    if total and len(savings) == 1 and savings[0][0] == rival:
        info.update(basket_saving_aud=savings[0][1], basket_saving_percent=savings[0][2])
    if not rows:
        info["warning"] += " No comparable products listed. Prices and stock unknown."
    if (today - as_of).days > 7:
        info["warning"] += " Prices are over a week old. Current prices unknown."
    return rows, info


def paginated(doc):
    for tag in re.findall(r"<(?:a|link)\b[^>]*>", doc, re.I):
        rel = re.search(r"""\srel\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag, re.I)
        if rel and "next" in "".join(rel.groups("")).lower().split():
            return True
        if re.search(r"""\shref\s*=\s*["']?[^\s"']*[?&]paged?=[0-9]+\b""", html.unescape(tag), re.I):
            return True
    return False


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("stores", allow_abbrev=False)
    compare = commands.add_parser("prices", allow_abbrev=False)
    compare.add_argument("store")
    compare.add_argument("--vs", type=str.lower, required=True, choices=list(RIVALS))
    compare.add_argument("--match", help="Substring of product label")
    for sub in (listing, compare):
        sub.add_argument("--json", action="store_true")
    url = BASE + "beerwah/"

    def meta():
        return provenance(url, OWNER, licence="Copyright Fresh & Save. " + TERMS)

    try:
        args = parser.parse_args(argv)
        if args.command == "prices":
            store = "-".join(plain(args.store).split())
            if store not in STATES or args.match is not None and not plain(args.match):
                raise InvalidInput("Use a store from stores and a nonempty product filter")
            url = BASE + store + "/" + ("?vs=aldi" if args.vs == "aldi" else "")
        doc = fetch_text(url)
        if not re.search(r"</html>\s*(?:<!--.*?-->\s*)?\Z", doc, re.S) or paginated(doc) or "\ufffd" in doc:
            raise ValueError("Incomplete or paginated store page")
        if args.command == "stores":
            rows, skipped, missing = stores(doc)
            info = {"data_date": None, "partial": False, "warning": "Undated store directory."}
            report_skips(info, skipped)
            if missing:
                info["partial"] = True
                info["warning"] += " Expected stores unverified: " + ", ".join(missing) + "."
            total = len(rows) + len(skipped)
        else:
            zone = "Australia/Sydney" if STATES[store] == "NSW" else "Australia/Brisbane"
            rows, info = prices(doc, store, args.vs, datetime.now(ZoneInfo(zone)).date())
            total = len(rows) + info["skipped_count"]
            if args.match and total:
                rows = [r for r in rows if plain(args.match) in plain(r["product"])]
                if not rows and info["skipped"]:
                    raise ValueError("No verified match. " + info["warning"])
                if not rows:
                    raise InvalidInput(f"No match among {total} displayed lines. Stock unknown.")
        return result_envelope(rows, {**meta(), **info, "total": total, "returned": len(rows), "paging_complete": True})
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Store time zone data required", meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify price comparison: {exc}", meta())


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['source_url']} • retrieved {info['retrieved_at']} • {info['returned']} of {info['total']}")
        if "competitor" in info:
            print(info["store"], info["state"], info["latest_data"], info["warning"])
            print("Product | Fresh & Save AUD |", info["competitor"], "AUD")
            for row in data["results"]:
                print(row["product"], row["fresh_and_save_aud"], row["competitor_aud"], sep=" | ")
            print("Full basket", info["basket_fresh_and_save_aud"], info["basket_competitor_aud"], sep=" | ")
            if "basket_saving_aud" in info:
                print("Published full basket saving", info["basket_saving_aud"], info["basket_saving_percent"], sep=" | ")
        else:
            print(info["warning"])
            for row in data["results"]:
                print(row["store"], row["state"], row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
