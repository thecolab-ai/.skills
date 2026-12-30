#!/usr/bin/env python3
"""Read one area's published Community Emergency Hub directory."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

WREMO = "https://www.wremo.nz"
INDEX = WREMO + "/get-ready/community-ready/community-emergency-hubs/find-your-hub"
TCC = "https://www.tauranga.govt.nz"
TAURANGA = TCC + "/culture-and-community/civil-defence-emergency-management/community-emergency-hubs"
AREAS = {
    "wellington": "Wellington City", "lower-hutt": "Lower Hutt", "upper-hutt": "Upper Hutt",
    "kapiti": "Kāpiti", "porirua": "Porirua", "wairarapa": "Wairarapa", "tauranga": "Tauranga",
}
OFFICE = "Wellington Region Emergency Management Office"
RIGHTS = "CC BY 4.0 unless otherwise stated. Directory text extracted and formatted."
COUNCIL = "Tauranga City Council"
TCC_RIGHTS = "Copyright © Tauranga City Council 2011. Personal, informational and non-commercial use only."
NOTE = ("Undated directory only. Current locations, activation, access and availability unknown. "
        "These listings do not confirm shelter or evacuation arrangements. Linked documents unverified.")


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


def require(ok):
    if not ok:
        raise ValueError("Invalid directory")


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def fold(value):
    return plain(value)


def listing(base, label, details, href, link):
    require(label and details and link and ".." not in href)
    return dict(heading=label, location_or_notice=details, document_label=link, document_url=base + href)


def wremo_card(card):
    raw = card.split("</div>", 1)[0]
    label, = re.findall(r"^([^<]*)</h3>", raw)
    label = text(label)
    details, = re.findall(r"<p>(.*?)</p>", raw, re.S)
    details = text(details)
    (href, link), = re.findall(r'<a class="button" href="(/assets/Hub-Guide[-a-zA-Z0-9_./]+\.pdf)"[^>]*>(.*?)</a>',
                              raw, re.S)
    link = text(link)
    require(text(raw) == " ".join([label, details, link]))
    if label != "Regional Hub Guide" or link != label:
        require(re.search(r"res?ponse plan$", link, re.I))
    return listing(WREMO, label, details, href, link)


def tauranga_card(card):
    (label, address), = re.findall(r"^([^<]+)</h4>\s*<p>(.*?)</p>", card, re.S)
    (href, link), = re.findall(r'<a href="(/Portals/0/data/community/civil_defence/files/[-a-z0-9]+\.pdf)"[^>]*>'
                              r'(Hub guide booklet:[^<]+)</a>', card)
    label, address, link = map(text, (label, address, link))
    require(text(card) == " ".join([label, address, link]))
    return listing(TCC, label, address, href, link)


def read_cards(cards, parse_card, info):
    rows, skipped = [], []
    counts = Counter()
    for position, card in enumerate(cards, 1):
        try:
            row = parse_card(card)
        except ValueError:
            heading = re.match(r"(.*?)</h[34]>", card, re.S)
            label = text(heading[1]) if heading else ""
            skipped.append(label or f"Listing {position}")
        else:
            if row["heading"] == "Regional Hub Guide":
                require("regional_guide_url" not in info and row["document_label"] == row["heading"])
                info["regional_guide_url"] = row["document_url"]
                continue
            rows.append(row)
        # Count distinct listings, including skipped cards with a readable link.
        counts.update(set(re.findall(r'href="(/[^"]+\.pdf)"', card)))
    for row in rows:
        row["shared_document_link"] = counts[urlsplit(row["document_url"]).path] > 1
    if skipped:
        info.update(skipped=skipped, skipped_count=len(skipped), partial=True)
        info["note"] += f" Skipped {len(skipped)} unverifiable listings ({', '.join(skipped)})."
    return rows


def tauranga_rows(section, info):
    start = "Our current Community Emergency Hubs are located at:"
    end = "Community Emergency Hubs do not automatically open during an emergency."
    require(section.count(start) == section.count(end) == 1)
    block = section.split(start)[1].split(end)[0]
    cards = block.split("<h4>")[1:]
    require(len(cards) == section.count("<h4") and section.count(".pdf") <= len(cards))
    require(section.count("Hub guide booklet") <= len(cards))
    return read_cards(cards, tauranga_card, info)


def parse(page, area, info):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    require("</html>" in page and "\ufffd" not in page)
    require(not re.search(r"""rel\s*=\s*['"]?next|[?&]page=|load more|next page""", page, re.I))
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    section = page.split("</h1>", 1)[1]
    if area == "tauranga":
        require(text(heading) == "Community Emergency Hubs" and "Tauranga City Council" in page)
        rows = tauranga_rows(section, info)
    else:
        require(text(heading) == AREAS[area] + " Hubs" and section.count("</main>") == 1)
        block = section.split("</main>")[0]
        cards = block.split('<h3 class="col-heading">')[1:]
        require(len(cards) == block.count("<h3") == block.count("column--icon-image"))
        require(block.count(".pdf") <= len(cards))
        rows = read_cards(cards, wremo_card, info)
        require("regional_guide_url" in info)
    require(rows and len({row["heading"] for row in rows}) == len(rows))
    return rows


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                       allowed_hosts={urlsplit(url).hostname}, timeout=18, max_bytes=600_000)
    actual, expected = urlsplit(final), urlsplit(url)
    if (actual.hostname != expected.hostname or actual.path.rstrip("/") != expected.path.rstrip("/")
            or any(not k.startswith("utm_") for k, _ in parse_qsl(actual.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested hub directory")
    return raw.decode("utf-8", "replace")


def area_name(value):
    for key, name in AREAS.items():
        if plain(value) in (plain(key), plain(name)):
            return key
    return value


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", type=area_name, choices=AREAS)
    parser.add_argument("--find", help="Part of the listing heading, location or notice")
    parser.add_argument("--json", action="store_true")
    url, owner, rights = INDEX, OFFICE, RIGHTS

    def meta():
        return provenance(url, owner, licence=rights)

    try:
        args = parser.parse_args(argv)
        if args.area == "tauranga":
            url, owner, rights = TAURANGA, COUNCIL, TCC_RIGHTS
        else:
            url += "/wellington-hubs" if args.area == "wellington" else "/" + args.area
        term = fold(args.find.strip()) if args.find is not None else ""
        if args.find is not None and not term:
            raise InputError("Supply a nonblank search term")
        page = fetch_page(url)
        info = dict(meta(), area=AREAS[args.area], paging_complete=True, latest_data=None, note=NOTE)
        rows = parse(page, args.area, info)
        found = [row for row in rows if any(term in fold(row[key]) for key in ("heading", "location_or_notice"))]
        if not found and info.get("skipped"):
            return error_envelope(6, "Cannot verify a match in the incomplete directory. " + info["note"], info)
        if not found:
            raise InputError("No matching directory entry for this area. Other locations unknown.")
        info.update(total=len(rows) + info.get("skipped_count", 0), returned=len(found))
        return result_envelope(found, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Incomplete or changed hub directory. Locations unknown.", meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["area"], meta["returned"], "of", meta["total"], "listings")
        print(meta["note"])
        if "regional_guide_url" in meta:
            print("Regional Hub Guide", meta["regional_guide_url"])
        for row in data["results"]:
            print(row["heading"], "|", row["location_or_notice"])
            print(row["document_label"], row["document_url"], "(shared link)" if row["shared_document_link"] else "")
        print(meta["publisher"], meta["licence"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
