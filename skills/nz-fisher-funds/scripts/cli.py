#!/usr/bin/env python3
"""Read Fisher Funds NZ performance by product."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://fisherfunds.co.nz/funds-and-performance"
PUBLISHER = "Fisher Funds Management Limited"
LICENCE = "© Fisher Funds Management Limited. Personal use subject to terms."
NOTICE = ("After fees, excluding entry, exit and brokerage fees. Before tax except as noted. "
          "Periods over one year are annualised. Dashes mean unavailable. "
          "Past performance cannot predict future returns.")
PRODUCTS = {
    "kiwisaver": ("Fisher Funds KiwiSaver Plan", 8),
    "managed-funds": ("Fisher Funds Managed Funds", 12),
    "premium-service": ("Fisher Funds Premium Service", 7),
    "investment-funds": ("Fisher Funds Investment Funds", 3),
    "lifesaver": ("Fisher Funds LifeSaver Plan", 7),
    "investment-series": ("Fisher Funds Investment Series", 5),
    "futureplan": ("FuturePlan", 5),
}
PERIODS = ["1 mth", "3 mths", "6 mths", "12 mths", "3 yrs*", "5 yrs*", "7 yrs*", "10 yrs*", "Since inception*"]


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


def clean_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def caveat(product, notes):
    if product in ("lifesaver", "investment-series", "futureplan"):
        cutoff = "31 March 2008" if product == "futureplan" else "30 September 2007"
        if ("net of tax and management fees" not in notes or cutoff not in notes
                or "gross of tax and net of management fees" not in notes):
            raise ValueError("Check historical tax treatment")
        return "After tax through " + cutoff + ". Check strategy and scheme changes."
    if "after fees and before tax" not in notes:
        raise ValueError("Check tax and fee treatment")
    if product == "kiwisaver":
        return "Some table inception dates differ from start dates in the notes."
    if product == "premium-service":
        if "reinvested" not in notes or "26 July 2012" not in notes:
            raise ValueError("Check distributions")
        return "+ assumes reinvestment. ** Quarterly distributions stopped 26 July 2012."
    return ""


def fund_text(name):
    text = re.sub(r"\band\b", "&", plain(name))
    return re.sub(r"\bcash plus\b", "cashplus", text)


def fund_note(product, name, notes, general):
    if product == "premium-service":
        return general if name.endswith("+**") else ""
    if product == "kiwisaver":
        # The source distinguishes the table date from the start in its notes.
        for fund in ("CashPlus", "Cash", "Default"):
            if name.startswith(fund + " Fund"):
                match = re.search(r"start date for the " + fund + r" fund,? was (\d+ [A-Za-z]+ \d{4})", notes)
                if match:
                    return f"Start date in scheme notes: {match[1]}. See separate table inception."
        if name == "Core Conservative Fund":
            history = re.search(r"The Core Conservative Fund was named [^.]+[.]", notes)
            if history:
                return history[0]
    if product == "futureplan" and name.startswith("Capital Protected Fund"):
        rate = re.search(r"declared interest rate for the Capital Protected Fund is ([0-9]+(?:[.][0-9]+)?%) p[.]a[.]", notes)
        if rate and "subject to review" in notes:
            return general + f" Separate declared interest rate: {rate[1]} p.a., subject to review."
    if product in ("lifesaver", "investment-series") and name.startswith("Trans Tasman Equity"):
        history = re.search(r"Prior to [^.]+ was named [^.]+[.]", notes)
        if history and "previous investment strategy" in notes:
            return general + " " + history[0] + " Earlier returns reflect the previous strategy."
    return general


def parse_fund(block, headers, as_of):
    cells = re.findall(r'<td data-label="([^"]*)"[^>]*>(.*?)</td>', block, re.S)
    if [clean_text(label) for label, _ in cells] != headers or block.count("<td") != len(headers):
        raise ValueError("Missing or shifted performance cell")
    values = [clean_text(value) for _, value in cells]
    name = values[0].removesuffix(" Performance chart")
    inception = datetime.strptime(values[-1], "%d/%m/%Y").date()
    if not name or inception > as_of:
        raise ValueError("Invalid fund name or inception date")
    returns = {}
    for label, value in zip(PERIODS, values[1:-1], strict=True):
        if value in ("—", "\x00\x00—"):
            returns[label] = None
        elif re.fullmatch(r"-?\d+(?:\.\d+)?%", value):
            returns[label] = value[:-1]
        else:
            raise ValueError(f"Bad percentage for {label}")
    return dict(name=name, table_inception=inception.isoformat(), returns_pct=returns,
                partial=None in returns.values())


def parse_table(table, as_of, product, count, skipped):
    headers = [clean_text(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if (headers[:1] not in (["Funds"], ["Funds & strategies"])
            or headers[1:] != PERIODS + ["Date of inception"]):
        raise ValueError("Unexpected performance columns")
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(blocks) < 2 or len(blocks) != table.count("<tr") or "<td" in blocks[0]:
        raise ValueError("Incomplete performance rows")
    if len(blocks) - 1 != count:
        raise ValueError(f"Check changed fund count for {product}")
    rows = []
    names = set()
    for position, block in enumerate(blocks[1:], 1):
        try:
            fund = parse_fund(block, headers, as_of)
        except ValueError as exc:
            label = re.search(r'<td data-label="Funds[^"]*"[^>]*>(.*?)</td>', block, re.S)
            name = clean_text(label[1]).removesuffix(" Performance chart") if label else ""
            skipped.append(dict(product=product, name=name or f"Row {position}", reason=str(exc)))
            continue
        if fund["name"] in names:
            raise ValueError(f"Repeated fund name in {product}")
        names.add(fund["name"])
        rows.append(fund)
    return rows


def parse(page, today, skipped):
    if page.count("</html>") != 1 or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Incomplete or paginated fund page")
    page = re.sub(r"<(script|svg|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S)
    stamp, = re.findall(r"After fees and before tax returns as at ([^<]+)\.</p>", page)
    as_of = datetime.strptime(stamp, "%d %b %Y").date()
    if as_of > today:
        raise ValueError(f"Future performance date {as_of}")
    sections = page.split('<h4 class="product-section__title__text">')[1:]
    if (len(sections) != len(PRODUCTS) or page.count("<table") != len(PRODUCTS)
            or "annualised where the performance period is more than one year" not in clean_text(page)
            or "do not include entry fees, exit fees or brokerage fees" not in clean_text(page)):
        raise ValueError("Changed products or basis for returns")
    rows = []
    for (product, (title, count)), section in zip(PRODUCTS.items(), sections, strict=True):
        before, body = section.split("<table>")
        table, after = body.split("</table>")
        if not before.startswith(title + "</h4>") or f'id="simple-tabpanel-{product}-table"' not in before:
            raise ValueError("Check performance table identity")
        notes = clean_text(after)
        general = caveat(product, notes)
        for fund in parse_table(table, as_of, product, count, skipped):
            note = fund_note(product, fund["name"], notes, general)
            rows.append(dict(product=product, scheme=title, note=note, **fund))
    return rows, as_of.isoformat()


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--product", choices=PRODUCTS)
    parser.add_argument("--fund", help="Text in the fund name, default all")
    parser.add_argument("--json", action="store_true")
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = plain(args.fund)
        alternate = fund_text(term)
        if args.fund is not None and not term:
            raise Invalid("Supply fund text or omit --fund")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"fisherfunds.co.nz"}, timeout=15, max_bytes=2_000_000)
        if final != URL:
            raise ValueError("Redirected performance page")
        rows, date_label = parse(body.decode("utf-8-sig"), today, skipped)
        results = [r for r in rows if (term in plain(r["name"]) or alternate in fund_text(r["name"]))
                   and (not args.product or args.product == r["product"])]
        if not results and skipped:
            raise ValueError("No verified match in incomplete fund tables")
        if not results:
            raise Invalid("No matching fund. Omit filters for all names.")
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=date_label)
        meta.update(total=len(rows) + len(skipped), skipped_count=len(skipped), skipped=skipped,
                    returned=len(results), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", partial=bool(skipped) or any(r["partial"] for r in results))
        if (today - datetime.fromisoformat(date_label).date()).days > 62:
            meta["notice"] += " Performance date over 62 days old. Data may be stale."
        return result_envelope(results, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        meta = provenance(URL, PUBLISHER, licence=LICENCE)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped, partial=True)
        return error_envelope(code, message, meta,
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" not in argv and data["meta"].get("skipped"):
        stream = sys.stderr if "error" in data else sys.stdout
        print("Skipped", data["meta"]["skipped_count"], "unverified funds", file=stream)
        for item in data["meta"]["skipped"]:
            print("  {product} | {name} ({reason})".format(**item), file=stream)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Fisher Funds | {meta['returned']} of {meta['total']} funds | performance as of {meta['latest_data']}")
        print(meta["notice"])
        scheme = None
        for row in data["results"]:
            if scheme != row["scheme"]:
                scheme = row["scheme"]
                print(scheme)
                print(" | ".join(["Fund", "Table inception", *PERIODS]))
            print(" | ".join([row["name"], row["table_inception"], *[
                "—" if v is None else v + "%" for v in row["returns_pct"].values()]]))
            if row["note"]:
                print("  ", row["note"])
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
