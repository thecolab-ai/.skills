#!/usr/bin/env python3
"""Return one Northland BusLink fare table and its published conditions."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.buslink.co.nz"
BASE = "https://www.buslink.co.nz"
FARES = BASE + "/fare-information"
NRC = "https://www.nrc.govt.nz/"
OWNER = "Northland Regional Council"
LICENCE = "© Northland Regional Council. Commercial reproduction requires permission. " + BASE + "/copyright"
# Page path, title and expected number of fare rows. The site gives no row totals.
ROUTES = {
    "citylink": ("", "Ngā pārongo utu Fare information", 3),
    "hikurangi": ("hikurangi-link/hikurangi-to-whangarei-via-te-kamo",
                  "Hikurangi to Whangārei via Te Kamo", 1),
    "bream-bay": ("bream-bay-link/kaiwaka-to-whangarei-via-mangawhai-waipu-and-ruakaka-and-back",
                  "Kaiwaka to Whangārei via Mangawhai, Waipū and Ruakākā and back", 7),
    "hokianga": ("hokianga-link/omapereopononi-to-kaikohe-and-back",
                 "Omapere/Opononi to Kaikohe and back", 2),
    "mid-north-2": ("mid-north-link/kaikohe-to-kerikeriwaipapa", "Kaikohe to Kerikeri/Waipapa", 4),
    "mid-north-3": ("mid-north-link/kaikohe-to-waipapa-via-waitangi", "Kaikohe to Waipapa via Waitangi", 7),
    "mangonui": ("far-north-link/mangonui-to-kaitaia-and-back", "Mangonui to Kaitaia and back", 4),
    "ahipara": ("far-north-link/ahipara-to-kaitaia-and-back", "Ahipara to Kaitaia and back", 3),
    "pukenui": ("far-north-link/pukenui-to-kaiataia-and-back", "Pukenui to Kaiataia and back", 3),
}
COLUMNS = {
    "hikurangi": ["ONE WAY"],
    "bream-bay": ["One Way", "Return"],
    "hokianga": ["One Way", "Return"],
    "mangonui": ["SINGLE", "STUDENT", "10 TRIP"],
    "pukenui": ["SINGLE", "STUDENT", "10 TRIP"],
    "ahipara": ["SINGLE", "STUDENT"],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


WITHDRAWN = re.compile(
    r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
    r"""|<[^>]*\s(?:hidden\b|aria-hidden\s*=\s*['"]?true\b)""", re.I)


def concession_text(markup):
    # Decorative images on the CityLink page carry aria-hidden.
    if WITHDRAWN.search(re.sub(r"<img\b[^>]*>", "", markup, flags=re.I)):
        raise ValueError("Hidden or withdrawn concession terms")
    return text(markup)


def city(page):
    section, = re.findall(r"CityLink and SchoolLink fares\s*</h2>(.*?)</ul>(.*?)</div>", page, re.S)
    items = re.findall(r"<li\b[^>]*>.*?</li>", section[0], re.S)
    labels = ["Adults", "Children 5-18", "Infants 0-4"]
    wrapper = re.sub(r"<li\b[^>]*>.*?</li>", "", section[0], flags=re.S)
    if len(items) != len(labels) or section[0].count("<li") != len(items) or WITHDRAWN.search(wrapper):
        raise ValueError("Incomplete city list")
    rows = []
    for item, expected in zip(items, labels):
        words = text(item).split()
        n = len(expected.split())
        label, value = " ".join(words[:n]), " ".join(words[n:])
        if plain(label) != plain(expected):
            raise ValueError("Unexpected age bands")
        rows.append(dict(label=label, fares={} if WITHDRAWN.search(item) else {"Fare": value}))
    payment = text(section[1])
    if "Bee Card" not in payment or "cash" not in payment or WITHDRAWN.search(section[1]):
        raise ValueError("Check payment options")
    notes, = re.findall(r"Concession options\s*</h2>(.*?Infants 0-4 travel FREE on ALL SERVICES\s*</h2>)", page, re.S)
    return rows, payment, concession_text(notes)


def regional(page, service):
    table, = re.findall(r"<h[34]\b[^>]*>\s*Fares(?: - [^<]+)?\s*</h[34]>.*?(<table\b[^>]*>.*?</table>)",
                        page, re.S)
    if re.search(r"""\s(?:col|row)span\s*=(?!\s*(?:"1"|'1'|1(?=[\s>])))""", table, re.I):
        raise ValueError("Merged fare cells")
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    cells = [[text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)] for tr in lines]
    if (len(cells) < 2 or len(cells) != table.count("<tr")
            or sum(map(len, cells)) != table.count("<td") or "<th" in table):
        raise ValueError("Incomplete fare table")
    if service == "ahipara" and len(cells[0]) == 4 and not cells[0][-1]:
        # Drop only the unused fourth cell. A populated extra cell invalidates its row.
        cells = [row[:-1] if len(row) == 4 and not row[-1] else row for row in cells]
    wrapper = re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)
    if not cells[0] or WITHDRAWN.search(wrapper + lines[0]):
        raise ValueError("Misaligned columns")
    payment, *columns = cells[0]
    if service.startswith("mid-north"):
        if (payment or not all(columns) or len(set(columns)) != len(columns)
                or columns != [r[0] if r else "" for r in cells[1:]]):
            raise ValueError("Unrecognised location matrix")
    elif not payment.startswith("CASH ONLY") or columns != COLUMNS[service]:
        raise ValueError("Check payment and column labels")
    rows = []
    for line, row in zip(lines[1:], cells[1:]):
        valid = len(row) == len(cells[0]) and not WITHDRAWN.search(line)
        rows.append(dict(label=row[0] if row else "", fares=dict(zip(columns, row[1:])) if valid else {}))
    notes, = re.findall(r"<h3\b[^>]*>\s*Concessions\s*</h3>(.*?)</div>", page, re.S)
    return rows, payment or None, concession_text(notes)


def parse(page, service, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if page.count("</html>") != 1 or "\ufffd" in page or "<!--" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(
            r"""pagination|\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|load[- ]more|next page|(?:\?|&(?:amp;)?)page=""", page, re.I):
        raise ValueError("Unexpected pagination")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if plain(text(title)) != plain(ROUTES[service][1]):
        raise ValueError("Wrong service page")
    rows, payment, notes = city(page) if service == "citylink" else regional(page, service)
    if len(rows) != ROUTES[service][2] or len({r["label"] for r in rows}) != len(rows):
        raise ValueError("Missing or repeated fare row")
    if not all(term in plain(notes) for term in ("supergold", "community service", "off peak")):
        raise ValueError("Missing concession notes")
    good = []
    for pos, row in enumerate(rows, 1):
        for label, amount in row["fares"].items():
            if amount in ("", "-", "–", "—"):
                row["fares"][label] = None
            elif not re.fullmatch(r"\$\d+\.\d\d|FREE", amount):
                break
        else:
            if row["label"] and any(row["fares"].values()):
                good.append(row)
                continue
        skipped.append(row["label"] or f"row {pos}")
    if not good:
        raise ValueError("No verifiable fares")
    return good, payment, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=ROUTES)
    parser.add_argument("--row", help="part of a fare row label")
    parser.add_argument("--json", action="store_true")
    url = FARES

    def meta():
        return dict(provenance(url, OWNER, licence=LICENCE), publisher_url=NRC)

    try:
        args = parser.parse_args(argv)
        query = plain(args.row or "")
        if args.row is not None and not query:
            raise InputError("Supply a fare row label")
        slug, route, _ = ROUTES[args.service]
        if slug:
            url = BASE + "/bus-services/" + slug
        page = fetch_text(url)
        skipped = []
        rows, payment, notes = parse(page, args.service, skipped)
        selected = [r for r in rows if query in plain(r["label"])]
        if not selected and skipped:
            return error_envelope(6, "Incomplete fare table. Skipped " + ", ".join(skipped),
                                  dict(meta(), partial=True, skipped_count=len(skipped), skipped=skipped))
        if not selected:
            raise InputError("No matching fare row on this service. Check the unfiltered table.")
        warnings = ["Fare date unknown. Blank and dash cells mean unknown. See the published concession conditions."]
        if skipped:
            warnings.append(f"Partial table. Skipped {len(skipped)} fare rows: " + ", ".join(skipped))
        if args.service in ("pukenui", "ahipara"):
            warnings.append("The SuperGold table entry does not specify hours. The concession text limits free travel to off-peak.")
        if args.service == "pukenui":
            warnings.append("The page heading spells Kaitaia as Kaiataia.")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows) + len(skipped),
                                              partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                                              latest_data=None, timezone="Pacific/Auckland", currency="NZD",
                                              service=args.service, route=route if slug else "CityLink and SchoolLink",
                                              payment=payment, concessions=notes, paging_complete=True,
                                              warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify the service, fare table or concession notes.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("© {publisher} {publisher_url} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{route} | {total} of {listed} rows | NZD | Pacific/Auckland".format(**info))
        print("Payment:", info["payment"] or "unknown")
        for row in result["results"]:
            print(row["label"], *(k + " " + (v or "unknown") for k, v in row["fares"].items()), sep=" | ")
        print(info["concessions"])
        for warning in info["warnings"]:
            print(warning)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
