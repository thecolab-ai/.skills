#!/usr/bin/env python3
"""Read NPDC public parking charges or the full SuperGold concession rules."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "New Plymouth District Council"
BASE = "https://www.npdc.govt.nz/services/transportation/parking/where-to-park-in-new-plymouth-cbd/"
GOLD = BASE + "supergold-card-holders-benefits/"
CREDIT = "© New Plymouth District Council. Personal, informational and non-commercial use only."
NOTICE = ("Page update only. Tariff validity, current signage and available spaces unknown. "
          "Charging hours and parking time limits are separate.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fold(value):
    return re.sub(r"\bcarpark(s?)\b", r"car park\1", plain(value))


def table_rows(kind, table, skipped):
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(blocks) < 2 or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or re.search(r"rowspan", table, re.I)):
        raise ValueError("Incomplete parking table")
    rows = []
    counts = Counter()
    for i, block in enumerate(blocks):
        tag = "td" if i else "th"
        cells = [text(c) for c in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.S)]
        columns_ok = (len(cells) == len(re.findall(r"<t[dh]\b", block)) == 2
                      and not re.search("colspan", block, re.I))
        if not i:
            if not columns_ok or cells != ["Area", "Fees apply"]:
                raise ValueError("Changed fee headings")
            continue
        label = f"{kind} row {i}"
        if cells and cells[0] and not cells[0].startswith("$"):
            label += " " + cells[0]
            # A damaged fee can still conflict with another row for this area.
            counts[cells[0]] += 1
        if not columns_ok:
            skipped.append(label)
            continue
        area, fees = cells
        paid = r"\$\d+(?:\.\d{2})?/hour,? \d+am *- *\d+pm Monday (?:-|to) Saturday(?:\..*)?"
        if not area or area.startswith("$") or not (fees == "Free (time restricted)" or re.fullmatch(paid, fees)):
            skipped.append(label)
            continue
        rows.append(dict(kind=kind, area=area, fees_apply=fees))
    skipped.extend(f"{kind} duplicate {r['area']}" for r in rows if counts[r["area"]] > 1)
    return [r for r in rows if counts[r["area"]] == 1]


def charges(page, meta, skipped):
    intro, = re.findall(r"<p>(The parking meters have .*?)</div>", page, re.S)
    rules = [text(p) for p in re.split(r"</p>\s*<p>", intro) if text(p)]
    if not all(s in text(intro) for s in ("no grace period", "Council-managed parking areas",
                                           "public holidays", "Time restrictions", "on the sign")):
        raise ValueError("Missing parking conditions")
    payment, = re.findall(r"<p>(You can pay for your parking using:.*?)</div>", page, re.S)
    methods = [text(item) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", payment, re.S)]
    card, = [method for method in methods if "credit card" in method]
    if "minimum" not in card or "$" not in card:
        raise ValueError("Missing meter charges")
    rules.append(card)
    details = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", payment, re.S)]
    if "coins" in methods and not any("coin payment option" in p for p in details):
        raise ValueError("Missing coin availability conditions")
    meta["payment_methods"] = methods
    meta["payment_notes"] = details
    if ">Mobility cardholders</button>" in page:
        mobility, = re.findall(r">Mobility cardholders</button>(.*?)</div>", page, re.S)
        if not all(term in text(mobility) for term in ("activate the meter", "doubled", "dashboard", "time restricted")):
            raise ValueError("Incomplete mobility conditions")
        meta["mobility"] = text(mobility)
    section, = re.findall(r">Parking charges</button>(.*?)>Ways to pay for parking\s*</button>", page, re.S)
    tables = re.findall(r"<h4>(.*?)</h4>\s*<table\b[^>]*>(.*?)</table>", section, re.S)
    if ([text(title) for title, _ in tables] != ["On street parking", "Off street parking"]
            or section.count("<table") != 2 or section.count("</table>") != 2):
        raise ValueError("Missing or changed on-street or off-street table")
    return [row for title, body in tables for row in table_rows(text(title), body, skipped)], rules


def supergold(page, skipped):
    section, = re.findall(r"<ul><li><p>(SuperGold card holders can park free of charge.*?)</div>", page, re.S)
    pieces = re.split(r"<h4\b[^>]*>(.*?)</h4>", "<ul><li><p>" + section, flags=re.S)
    headings = ["SuperGold"] + [text(s) for s in pieces[1::2]]
    rows = []
    for heading, body in zip(headings, pieces[::2], strict=True):
        lines = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S) if text(p)]
        if not heading or not lines or " ".join(lines) != text(body) or body.count("<li") != body.count("</li>"):
            skipped.append(heading or f"Section {len(rows) + len(skipped) + 1}")
            continue
        rows.append(dict(heading=heading, paragraphs=lines))
    verified = " ".join(line for row in rows for line in [row["heading"], *row["paragraphs"]])
    if not all(key in verified for key in ("one period", "two hours per day", "Monday to Saturday",
                                               "dashboard", "Devon Street", "paid for in advance",
                                               "does not apply", "Centre City", "restricted parking",
                                               "move between", "paid time is doubled")):
        raise ValueError("Missing SuperGold restrictions")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    prices = modes.add_parser("charges", allow_abbrev=False)
    prices.add_argument("--area", help="area substring, on-street or off-street")
    prices.add_argument("--json", action="store_true")
    modes.add_parser("supergold", allow_abbrev=False).add_argument("--json", action="store_true")
    url = GOLD if argv[:1] == ["supergold"] else BASE
    try:
        args = parser.parse_args(argv)
        term = fold(args.area) if args.mode == "charges" and args.area is not None else None
        if term == "":
            raise Invalid("Supply an area or omit --area")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.npdc.govt.nz"}, timeout=15, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
        if ("</html>" not in page or "\ufffd" in page
                or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=\d|"""
                             r"""\bhref\s*=\s*['"]?(?:[^'"<>\s]*/)?page/\d+\b""", page, re.I)):
            raise ValueError("Incomplete or paged content")
        raw, = re.findall(r"Page last updated:\s*([^<]+)", page)
        stamp = datetime.strptime(raw.strip(), "%I:%M%p %a %d %B %Y")
        age = (nztime.now().date() - stamp.date()).days
        if age < 0:
            raise ValueError("Future page date")
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=stamp.isoformat(timespec="minutes"))
        skipped = []
        if args.mode == "charges":
            rows, meta["conditions"] = charges(page, meta, skipped)
        else:
            rows = supergold(page, skipped)
        if term in ("on street", "off street", "on street parking", "off street parking"):
            matches = [r for r in rows if fold(r["kind"]).startswith(term)]
        else:
            matches = [r for r in rows if term is None or term in fold(r["area"])]
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
            if not matches:
                return error_envelope(6, "Cannot verify requested parking. Skipped " + ", ".join(skipped), meta)
        if not matches:
            raise Invalid("No matching council parking area. Charges unknown.")
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    currency="NZD", timezone="Pacific/Auckland", notice=("Page over 365 days old. " if age > 365 else "") + NOTICE)
        return result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        message = f"Cannot verify parking information. {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
            message = f"Network error. {exc}"
        return error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} | NZD | updated {latest_data} Pacific/Auckland".format(**meta))
        conditions = [c for c in meta.get("conditions", []) if c not in meta.get("payment_methods", [])]
        print(meta["notice"], *conditions, sep="\n")
        if meta.get("skipped"):
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if "payment_methods" in meta:
            print("Payment options", *meta["payment_methods"], *meta["payment_notes"], sep="\n")
        if "mobility" in meta:
            print("Mobility", meta["mobility"], sep=" | ")
        for r in data["results"]:
            if "area" in r:
                print(r["kind"], r["area"], r["fees_apply"], sep=" | ")
            else:
                print(r["heading"], *r["paragraphs"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
