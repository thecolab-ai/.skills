#!/usr/bin/env python3
"""Find New Zealand SPCA op shops by shop name or address."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.spca.nz"
URL = BASE + "/opshops/nearest-op-shop"
RIGHTS = "© RNZSPCA and its licensors. Personal, informational and non-commercial use with prominent acknowledgement."
SERVICES = {"pickup": "Pick-up available", "drop-off": "Accepts drop-offs"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def single(pattern, text):
    hits = re.findall(pattern, text)
    if len(hits) != 1 or not clean(hits[0]):
        raise ValueError("missing or ambiguous directory field")
    return clean(hits[0])


def normal(text):
    folded = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in folded if not unicodedata.combining(c))


def parse(page):
    count = int(single(r"Show all\s*<strong>([0-9]+)</strong>\s*Op Shops", page))
    cards = page.split('<li class="js-op-shop-card ')[1:]
    if "</html>" not in page or count < 1 or len(cards) != count:
        raise ValueError("shop count disagrees with page or page is incomplete")
    rows = []
    for fragment in cards:
        card, closing, _ = fragment.partition("</a>")
        if not closing:
            raise ValueError("truncated shop card")
        path = single(r'href="(/opshops/[a-z0-9-]+)"', card)
        name = single(r'<h3 class="card-title">([^<]+)</h3>', card)
        address = single(r'<h4 class="card-subtitle card-subtitle--distance">([^<]+)</h4>', card)
        badges = [clean(v) for v in re.findall(r'<span class="visuallyhidden">([^<]+)</span>', card)]
        labels = [clean(v) for v in re.findall(r'<span class="text">([^<]+)</span>', card)]
        if (len(badges) != card.count('class="card-tag ') or len(labels) != card.count("<li ")
                or any(not v for v in badges + labels)):
            raise ValueError("changed shop notices or service labels")
        rows.append(dict(name=name, address=address, url=BASE + path, notices=badges, labels=labels,
                         pickup=True if SERVICES["pickup"] in labels else None,
                         drop_off=True if SERVICES["drop-off"] in labels else None))
    if len({r["url"] for r in rows}) != count:
        raise ValueError("duplicate shop link")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", nargs="?", help="substring of shop name or address")
    parser.add_argument("--service", choices=SERVICES, help="require the published label")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "RNZSPCA", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        place = normal(args.place.strip()) if args.place is not None else ""
        if args.place is not None and not place:
            raise InputError("enter a shop name, suburb, town or postcode")
        page = nzfetch.fetch_text(URL, allowed_hosts=["www.spca.nz"], timeout=10, max_bytes=2_000_000)
        rows = parse(page)
        matches = [r for r in rows if (place in normal(r["name"]) or place in normal(r["address"]))
                   and (not args.service or SERVICES[args.service] in r["labels"])]
        if not matches:
            raise InputError("No matching cards. Try another spelling or omit the service filter.")
        info = dict(meta(), total=len(rows), returned=len(matches), paging_complete=True,
                    updated_at=None, note="Directory undated. Missing labels mean unknown. No item or pickup guarantee.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify SPCA directory ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(RIGHTS)
        print(f"{info['returned']} matching shops of {info['total']}. {info['note']}")
        for row in data["results"]:
            print(row["name"], "•", row["address"])
            print("  " + " • ".join(row["notices"] + row["labels"]) if row["notices"] or row["labels"]
                  else "  No labels")
            print("  " + row["url"])
        print(f"{URL} retrieved {info['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
