#!/usr/bin/env python3
"""Read Clycycles' workshop service packages or individual labour rates."""
import argparse
import unicodedata
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

HOST = "www.clycycles.co.nz"
URL = "https://" + HOST + "/servicing"
OWNER = "Clycycles Bicycle Services"
PACKAGES = {"Basic Service": 5, "Full Service": 8, "Deluxe Service": 6}
GROUPS = {"Adjustments": 5, "Fittings": 7}
NOTICE = ("Henderson. Undated base rates. NZD assumed, GST unknown. Extra labour may apply. "
          "Missing e-bike rates are unknown. No final quote or booking availability.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).replace("\u200b", "").split())


def packages(fields):
    sections = [i for i, (tag, _) in enumerate(fields) if tag == "h2"]
    if [fields[i][1] for i in sections] != list(PACKAGES):
        raise ValueError("unexpected service packages")
    rows = []
    for start, stop in zip(sections, sections[1:] + [len(fields)]):
        name = fields[start][1]
        block = fields[start+1:stop]
        prices = [v for tag, v in block if "$" in v]
        items = [v for tag, v in block if tag == "li"]
        if (len(items) != PACKAGES[name] or len(set(items)) != len(items)
                or len(prices) != (2 if rows else 1) or not re.fullmatch(r"\$[0-9]+", prices[0])
                or (rows and (not re.fullmatch(r"E-Bikes \$[0-9]+", prices[1])
                              or items[0] != "Everything in " + rows[-1]["service"]))):
            raise ValueError("changed package prices or inclusions")
        rows.append(dict(service=name, base=prices[0], e_bike=prices[1] if rows else None, includes=items))
    return rows


def labour(fields):
    groups, rows = [], []
    for tag, line in fields:
        if tag == "p" and line in GROUPS:
            groups.append(line)
            continue
        if not groups or tag != "li" or not re.fullmatch(r".+ - from \$[0-9]+(?: \(per brake\))?", line):
            raise ValueError("unrecognised individual labour rate")
        name = line.split(" - ")[0]
        if (name == "Brake Pad Replacement") != line.endswith("(per brake)"):
            raise ValueError("unexpected brake pricing unit")
        rows.append(dict(group=groups[-1], service=name, listing=line))
    if (groups != list(GROUPS) or len({r["service"] for r in rows}) != len(rows)
            or any(sum(r["group"] == g for r in rows) != n for g, n in GROUPS.items())):
        raise ValueError("changed labour groups")
    return rows


def parse(page):
    if (OWNER not in page or "Henderson" not in page or "</html>" not in page
            or "\ufffd" in page):
        raise ValueError("missing or changed schedule")
    empty_page.no_next_page(page)
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    fields = [(tag, clean(raw)) for tag, raw in re.findall(
        r"<(p|h[1-6]|li)\b[^>]*>(.*?)</\1>", page, re.S) if clean(raw)]
    start = fields.index(("h2", "Service Options"))
    middle = fields.index(("h3", "Individual Labour Pricing"), start)
    end, = [i for i, (_, v) in enumerate(fields) if "Price does not include parts." in v]
    if (fields.count(fields[start]) != 1 or fields.count(fields[middle]) != 1
            or fields[middle-1] != ("h2", "What if I need a one off fix?")
            or "Prices are base rates" not in fields[middle-2][1] or "extra labour" not in fields[middle-2][1]
            or "Labour is cheaper in conjunction with a service" not in fields[end][1]):
        raise ValueError("missing labour terms")
    mechanical, = [v for tag, v in fields if tag == "p" and "mechanical services" in v]
    electrical, = [v for tag, v in fields if tag == "p" and "only do Electrical work" in v]
    rates = dict(services=packages(fields[start+1:middle-2]), labour=labour(fields[middle+1:end]))
    return rates, dict(e_bike_scope=[mechanical, electrical], package_terms=fields[middle-2][1],
                       labour_terms=fields[end][1])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("menu", choices=["services", "labour"])
    parser.add_argument("--repair", help="individual labour name substring")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence="Copyright Clycycles Bicycle Services")

    try:
        args = parser.parse_args(argv)
        term = plain(args.repair)
        if args.repair is not None and (not term or args.menu != "labour"):
            raise InputError("Use --repair with labour and supply a nonempty repair name")
        rates, notes = parse(nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=3_000_000, same_page=True))
        rows = rates[args.menu]
        matches = [r for r in rows if term in plain(r["service"])]
        if not matches:
            raise InputError("No matching repair name. Omit --repair to see all labour rates.")
        return result_envelope(matches, dict(meta(), **notes, price_date=None, note=NOTICE, total=len(rows),
                                             returned=len(matches), paging_complete=True))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Clycycles service menu ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, info["returned"], "of", info["total"])
        print(NOTICE, info["package_terms"], info["labour_terms"], *info["e_bike_scope"], sep="\n")
        for r in data["results"]:
            if "listing" in r:
                print(r["group"], "•", r["listing"])
            else:
                print(r["service"], r["base"], "•", r["e_bike"] or "E-bike rate unknown")
                print(" ", " • ".join(r["includes"]))
        print(URL, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
