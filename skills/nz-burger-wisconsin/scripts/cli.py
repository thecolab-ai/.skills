#!/usr/bin/env python3
"""Read Burger Wisconsin New Zealand branch cards and trading notes."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.burgerwisconsin.co.nz"
SOURCE = "https://" + HOST + "/locations"
AREAS = {"auckland", "poverty bay", "hawke's bay", "christchurch", "wellington"}
WARNING = ("Undated listings in Pacific/Auckland time. Holiday dates can be unclear or missing. "
           "Confirm with the branch. Do not infer today's hours or fill in missing days.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def key(text):
    text = re.sub(r"\bmt\b\.?", "mount", plain(text))
    return re.sub(r"\brd\b\.?", "road", text)


def card(section):
    body, end, _ = section.partition("</div>")
    link, = re.findall(r'<a href="tel:([^"]+)"[^>]*>(.*?)</a>', body, re.S)
    phone, visible = link
    if not end or clean(visible) != phone or not re.fullmatch(r"0\d{8}", phone.replace(" ", "")):
        raise ValueError("Missing or inconsistent branch phone")
    info, after = body.split('<a href="tel:')
    if clean(after.split("</a>", 1)[1]):
        raise ValueError("Extra branch details after phone")
    blocks = re.findall(r"<strong>(.*?)</strong>", info, re.S)
    hours = [clean(line) for block in blocks for line in re.split(r"<br\s*/?>", block) if clean(line)]
    # Rolleston has an extra empty bold span between the address and phone.
    address = clean(re.sub(r"<strong>.*?</strong>", "", info, flags=re.S))
    # Dates and holiday names can continue on separate lines in the same card.
    if (not re.match(r"(?:Shop )?\d", address) or "," not in address
            or re.search(r"day\b|\d(?:am|pm)\b|closed", address, re.I)
            or info.count("<strong>") != info.count("</strong>")
            or not re.search(r"\d\s*(?:am|pm)\b|\bclosed\b", " ".join(hours), re.I)):
        raise ValueError("Missing or changed trading notes or address")
    return dict(address=address, phone=phone, hours_text=hours)


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    if ('</html>' not in page or re.search(r'rel=["\x27]next|>Load more<', page, re.I)):
        raise ValueError("Incomplete directory or unexpected pagination")
    parts = re.split(r'<(h[1-6])\b[^>]*>(.*?)</\1>', page, flags=re.S)
    if len(parts) < 4 or clean(parts[2]).lower() != "best burgers near you":
        raise ValueError("Unknown locations page")
    rows, skipped, area, areas = [], [], None, []
    introductions = {}
    for tag, heading, section in zip(parts[4::3], parts[5::3], parts[6::3]):
        name = clean(heading)
        if tag == "h1":
            if not name:
                raise ValueError("Missing area heading")
            area = name
            areas.append(area)
            introductions[area] = clean(section)
        elif tag == "h3" and area:
            try:
                if (not name or "\ufffd" in name + section or section.lower().count("order from ") != 1
                        or section.count('href="tel:') != 1):
                    raise ValueError("Incomplete branch card")
                rows.append(dict(branch=name, area=area, **card(section)))
            except ValueError:
                label = name or f"{area} card {len(rows) + len(skipped) + 1}"
                skipped.append(dict(branch=label, area=area))
        else:
            raise ValueError("Unknown location grouping")
    cards = rows + skipped
    populated = {r["area"] for r in cards}
    empty = [name for name in areas if name not in populated]
    if ({key(a) for a in areas} != {key(a) for a in AREAS} or len(set(areas)) != len(areas)
            or any(introductions[name] for name in empty)
            or not cards
            or len(cards) < page.count('href="tel:') or len(cards) < page.lower().count("order from ")):
        raise ValueError("Incomplete location cards")
    counts = Counter(r["branch"].casefold() for r in rows)
    verified = []
    for row in rows:
        if counts[row["branch"].casefold()] > 1:
            skipped.append(row)
        else:
            verified.append(row)
    return verified, [r["branch"] for r in skipped], empty


def fetch():
    return parse(fetch_reply(SOURCE))


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="part of branch, area or address")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, "Burger Wisconsin")

    try:
        args = parser.parse_args(argv)
        term = plain(args.place.strip())
        if not term:
            raise InputError("Supply a branch, area or address")
        expanded = key(args.place.strip())
        directory, skipped, empty = fetch()
        rows = [r for r in directory if any(term in plain(r[k]) or expanded in key(r[k])
                                           for k in ("branch", "address", "area"))]
        info = dict(meta(), total=len(rows), listed=len(directory) + len(skipped), paging_complete=True,
                    latest_data=None, timezone="Pacific/Auckland", warning=WARNING,
                    partial=bool(skipped), skipped=len(skipped), skipped_branches=skipped)
        if skipped:
            issue = f"Partial directory. Skipped {len(skipped)} unreadable branches: {', '.join(skipped)}."
            info["warning"] = issue + " " + WARNING
            if not rows:
                return error_envelope(6, issue + " No verified match.", info)
        if empty:
            info["partial"] = True
            info["warning"] += " Could not verify branches in " + ", ".join(empty) + "."
            if not rows:
                return error_envelope(6, "No verified match in incomplete directory", info)
        if not rows:
            raise InputError("No matching Burger Wisconsin location")
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify locations: {exc}", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = result["meta"]
        print("Burger Wisconsin", info["total"], "of", info["listed"], "locations")
        print(info["warning"])
        for row in result["results"]:
            print(row["branch"], row["area"], row["address"], row["phone"], sep=" | ")
            for line in row["hours_text"]:
                print(" ", line)
        print(SOURCE, "retrieved", info["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
