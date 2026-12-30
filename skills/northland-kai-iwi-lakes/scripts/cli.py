#!/usr/bin/env python3
"""Read nightly camping fees and notices from Kai Iwi Lakes."""
import argparse
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = "https://kaiiwicamp.nz/campground/"
CAMPS = {"pine-beach": "Pine Beach", "promenade-point": "Promenade Point"}
OWNER = "Kaipara District Council"
LICENCE = "© Kaipara District Council. All rights reserved."
WARNING = ("Undated published rates only. Fees may change without notice. "
           "Availability, current access and effective dates unknown.")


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


def camp_slug(value):
    return plain(value).replace(" ", "-")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def rates(block, powered, skipped):
    heading, *lines = map(clean, re.split(r"<br\s*/?>", block))
    columns = ["Powered sites", "Non-powered spaces"] if powered else ["Non-powered spaces"]
    if heading.rstrip(":") != " ".join(columns) or len(lines) != 3:
        raise ValueError("Unexpected fee columns or age groups")
    rows = [{"type": c, "rates": []} for c in columns]
    for group, line in zip(["Adults (15+)", "Child (5-14)", "Infants (0-4)"], lines):
        # Repeated labels delimit the columns even if one of the prices is missing.
        prefix, *prices = line.split(group)
        if prefix or len(prices) != len(columns):
            raise ValueError(f"Missing or changed age labels for {group}")
        for row, value in zip(rows, prices):
            match = re.fullmatch(r" - (\$[0-9]+\.[0-9]{2}|free)", value.rstrip())
            if not match:
                skipped.append({"type": row["type"], "age_group": group})
                continue
            row["rates"].append({"age_group": group, "price": match[1]})
    if not any(row["rates"] for row in rows):
        raise ValueError("No verifiable nightly rates")
    return rows


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def parse(page, slug):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    name = CAMPS[slug]
    if ("</html>" not in page or "�" in page or re.search(r"""[?&]page=\d""", page)
            or re.findall(r"<h1>(.*?)</h1>", page) != [name] or page.count("Campground fees") != 1):
        raise ValueError("Unexpected campground page")
    article, = [a for a in re.findall(r"<article>(.*?)</article>", page, re.S) if "Campground fees" in a]
    intro, fees = article.split("<strong>Campground fees (per night/per person)</strong>")
    block, rest = fees.split("<p><strong>Please note</strong> an administration fee of ")
    powered = slug == "pine-beach"
    if not clean(intro).startswith(name + " Campground"):
        raise ValueError("Missing campsite description")
    if powered:
        if not block.startswith("<br />"):
            raise ValueError("Missing powered fee heading")
        block = block[len("<br />"):]
    skipped = []
    options = rates(block, powered, skipped)
    amount, after = rest.split("</p>", 1)
    admin = clean(amount)
    if not re.fullmatch(r"\$\d+\.\d{2} will apply \(per booking and per change[^)]*cancellation\) "
                        r"on all .+This applies to all bookings made via email, phone or staff \(in person\)\.", admin):
        raise ValueError("Missing administration fee or conditions")
    gate, = re.findall(r"<strong>(Please note the campground gates are locked at \d{1,2}\.\d{2}pm\.)</strong>", after)
    if "$" in after:
        raise ValueError("Additional fee outside price block")
    paragraphs = [clean(p) for p in re.findall(r"<p>(.*?)</p>", page, re.S)]

    def notice(prefix):
        value, = [p for p in paragraphs if p.startswith(prefix)]
        return value

    info, = [a for a in re.findall(r"<article>(.*?)</article>", page, re.S) if "<h2>Drinking water</h2>" in a]
    headings = re.split(r"<h2>(.*?)</h2>", info, flags=re.S)
    sections = list(zip(headings[1::2], headings[2::2]))
    ice = next((clean(re.sub(r"</p>|<br\s*/?>", " ", body, flags=re.I))
                for title, body in sections if clean(title) == "Ice"), None)
    for option in options:
        prefix = "powered" if option["type"] == "Powered sites" else "non-powered"
        body, = [section for title, section in sections if clean(title) == option["type"]]
        notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)]
        conditions = [p for p in notes if p and not p.startswith("Kitchen facilities")]
        if (len(conditions) < 2 or not any(p.startswith(f"When booking {prefix} camping") for p in conditions)
                or clean(re.sub(r"<p>.*?</p>", "", body, flags=re.S))):
            raise ValueError(f"Incomplete conditions for {prefix} camping")
        option["conditions"] = " ".join(conditions)
        # The published base href is the origin. Only return same-site PDF map links.
        links = re.findall(r'<a href="([^"]+)"[^>]*>this map</a>', body)
        option["map_url"] = None
        if len(links) == 1:
            link = links[0]
            if link.startswith(("uploads/", "/uploads/")):
                link = urljoin(BASE, "/" + link.lstrip("/"))
            if re.fullmatch(r"https://kaiiwicamp\.nz/uploads/images/[A-Za-z0-9% _.-]+\.pdf", link):
                option["map_url"] = quote(link, safe=":/%")
    return dict(campground=name, source_url=BASE + slug, options=options,
                administration_fee="Please note an administration fee of " + admin, gate=gate,
                facilities=clean(intro), water=notice("The water at Taharoa Domain"),
                kitchen=notice("Kitchen facilities"), ice=ice, skipped_rates=skipped)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"kaiiwicamp.nz"}, max_bytes=500_000, timeout=15,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def run(argv):
    url = BASE + "pine-beach"
    meta = provenance(url, OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--camp", type=camp_slug, choices=CAMPS, help="Camp name or slug. Omit for both")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        rows = []
        for slug in [args.camp] if args.camp else CAMPS:
            url = BASE + slug
            meta = provenance(url, OWNER, licence=LICENCE)
            page = fetch_page(url)
            rows.append(parse(page, slug))
        meta = provenance(rows[0]["source_url"], OWNER, licence=LICENCE)
        skipped = [dict(rate, campground=r["campground"]) for r in rows for rate in r["skipped_rates"]]
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total=len(rows), source_urls=[r["source_url"] for r in rows], paging_complete=True,
                    timezone="Pacific/Auckland", currency="NZD", unit="per person per night", warning=WARNING)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check campground page format at {url}: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(LICENCE, "retrieved", m["retrieved_at"])
        print(m["total"], "campground page(s) | NZD per person per night | Pacific/Auckland")
        print(WARNING)
        if m["partial"]:
            print("Skipped", m["skipped_count"], "unverified rates", m["skipped"])
        for row in data["results"]:
            print(row["campground"], row["source_url"])
            for option in row["options"]:
                print(option["type"], *[p["age_group"] + " " + p["price"] for p in option["rates"]], sep=" | ")
                print(option["conditions"])
                if option["map_url"]:
                    print("Camp map", option["map_url"])
            print(row["administration_fee"], row["gate"], row["facilities"], row["water"], row["kitchen"], sep="\n")
            if row["ice"]:
                print(row["ice"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
