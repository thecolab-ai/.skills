#!/usr/bin/env python3
"""Read the public Australian Ultimate Gift Cards merchant directory."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.ultimategiftcards.com.au"
ROOT = "https://" + HOST
URL = ROOT + "/all-retailers/"
OWNER = "Blackhawk Network (Australia) Pty Ltd"
NOTE = ("Page modification date only. Card lists and shopping methods are separate retailer labels. "
        "Exchange means exchange for an eGift. Participating merchants and methods can change. "
        "Individual card, branch and transaction acceptance unknown.")
METHODS = {"online": "online", "in-store": "in-store", "exchange-card": "exchange"}
MIN_RETAILERS = 110
MIN_CARDS = 15


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    value = " ".join(unescape(text).split())
    if not value:
        raise ValueError("Missing directory label")
    return value


def retailer(block, cards):
    flags, title = block.split('">', 1)[0].split('" data-title="')
    name, = re.findall(r'<span class="name">([^<]+)</span>', block)
    flags = flags.split()
    if clean(name) != clean(title) or len(flags) != len(set(flags)) or "has-overlay" not in flags:
        raise ValueError("Changed retailer heading or tags")
    labels = [tag.replace("-", " ") if tag == "exchange-card" else tag for tag in METHODS if tag in flags]
    if not labels:
        raise ValueError("No shopping methods")
    wording = ", ".join(labels[:-1]) + " and " + labels[-1] if len(labels) > 1 else labels[0]
    body, = re.findall(r'</h3>(.*?)<div class="available-list">', block, re.S)
    warning, message = clean(re.sub("<[^>]+>", " ", body)).split("You can use me for ")
    expected = wording + " shopping. Learn more"
    if message != expected and not (labels == ["online", "in-store"] and message == "Online or In-store."):
        raise ValueError("Shopping methods disagree with merchant filters")
    links = re.findall(r'<li [^>]+data-title="([^"]+)">\s*<a href="' + re.escape(ROOT) + r'/card/([a-z0-9-]+)/"', block)
    handles = {key for name, key in links}
    if (not links or len(links) != len(handles) or len(links) + 1 != block.count('data-title="')
            or handles != set(flags) - METHODS.keys() - {"has-overlay"}
            or any(cards[key] != clean(label) for label, key in links)):
        raise ValueError("Card links disagree with the directory filters")
    return dict(retailer=clean(name), restriction=warning.strip() or None,
                methods=[METHODS[tag] for tag in METHODS if tag in flags],
                cards=[cards[key] for label, key in links])


def directory(html, now):
    if "</html>" not in html or "\ufffd" in html or re.search(r'load-more|pagination', html, re.I):
        raise ValueError("Incomplete or paged directory")
    empty_page.no_next_page(html)
    modified, = re.findall(r'property="article:modified_time" content="([^"]+)"', html)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp > now:
        raise ValueError("Missing zone or future date")
    buttons = re.findall(r'<button [^>]+data-filter="\.([a-z0-9-]+)"[^>]*>([^<]+)</button>', html)
    cards = {key: clean(name) for key, name in buttons}
    if len(cards) < MIN_CARDS or len(cards) != len(buttons) or len({v.casefold() for v in cards.values()}) != len(cards):
        raise ValueError("Incomplete or duplicate card choices")
    blocks = html.split('<div class="col-12 blockContent_brands--item ')[1:]
    if (len(blocks) < MIN_RETAILERS or len(blocks) != html.count('class="name"')
            or len(blocks) != html.count('class="available-wrap"') or len(blocks) != html.count("blockContent_brands--item")):
        raise ValueError("Incomplete merchant list")
    rows = [retailer(b, cards) for b in blocks]
    if len({r["retailer"].casefold() for r in rows}) != len(rows):
        raise ValueError("Duplicate retailer")
    if set(cards.values()) != {c for row in rows for c in row["cards"]}:
        raise ValueError("Unrepresented card")
    return rows, list(cards.values()), modified


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--retailer", help="part of a merchant name")
    parser.add_argument("--card", help="exact public card name, e.g. Kids. Never enter card numbers")
    parser.add_argument("--method", choices=METHODS.values())
    parser.add_argument("--json", action="store_true")
    info = provenance(URL, OWNER, licence="Copyright Blackhawk Network. All rights reserved.")
    try:
        args = parser.parse_args(argv)
        for arg in (args.card, args.retailer):
            if arg is not None and not any(c.isalpha() for c in arg):
                raise Invalid("Provide a public brand or card name")
        if not (args.card or args.retailer or args.method):
            raise Invalid("Provide a retailer, card name or method")
        html = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=4_000_000, same_page=True)
        info = provenance(URL, OWNER, licence=info["licence"])
        now = datetime.now(timezone.utc)
        rows, choices, modified = directory(html, now)
        card = plain(args.card)
        term = plain(args.retailer)
        info.update(latest_data=modified, total=len(rows), paging_complete=True, card_names=choices, warning=NOTE)
        if (now - datetime.fromisoformat(modified.replace("Z", "+00:00"))).days > 365:
            info["warning"] += " Page last modified over 365 days ago."
        if card and card not in [plain(c) for c in choices]:
            raise Invalid("Use an exact card name from " + ", ".join(choices))
        matches = [r for r in rows if term in plain(r["retailer"])
                   and (not card or card in [plain(c) for c in r["cards"]])
                   and (not args.method or args.method in r["methods"])]
        if not matches:
            raise Invalid("No matching retailer listing. Acceptance unknown.")
        info["returned"] = len(matches)
        return result_envelope(matches, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), info,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify merchant directory: {exc}", info)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{returned} of {total} retailers | {warning}".format(**info))
        for row in data["results"]:
            print(row["retailer"], ", ".join(row["methods"]), ", ".join(row["cards"]), sep=" | ")
            if row["restriction"]:
                print(row["restriction"])
        print("{source_url} modified {latest_data} retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
