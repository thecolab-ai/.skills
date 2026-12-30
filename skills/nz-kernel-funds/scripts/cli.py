#!/usr/bin/env python3
"""Read Kernel Wealth NZ fund results and management fees."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://kernelwealth.co.nz/funds"
PUBLISHER = "Kernel Wealth Limited"
LICENCE = "© Kernel Wealth Limited. Personal use subject to terms."
NOTICE = ("Fund returns after fees at 0% PIR with distributions reinvested. "
          "Three- and five-year results and management fees are per annum. "
          "N/A means unavailable. Past performance cannot predict future returns.")
FIELDS = ["three_months_pct", "one_year_pct", "three_years_pa_pct", "five_years_pa_pct", "management_fee_pa_pct"]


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


def visible_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def parse(page, today):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    if page.count("</html>") != 1:
        raise ValueError("Incomplete or paginated fund page")
    page = re.sub(r"<(script|svg|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S)
    if page.count("<table") != 1 or page.count("</table>") != 1:
        raise ValueError("Missing or repeated performance table")
    table, rest = page.split("<table", 1)[1].split("</table>")
    mobile, notes = rest.split("Performance as of")
    basis = visible_text(notes)
    if ("after fees, assuming distributions are reinvested and at 0% PIR tax" not in basis
            or "periods of more than a year are annualised" not in basis
            or "Fund management fees are per annum" not in basis):
        raise ValueError("Changed tax, fee or return basis")
    stamp = visible_text(notes.split("</p>", 1)[0])
    as_of = datetime.strptime(stamp, "%d %B %Y").date()
    if as_of > today:
        raise ValueError(f"Future performance date {as_of}")
    headers = [visible_text(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headers != ["Name", "3M", "1Y", "3Y", "5Y", "Mgmt Fee", "Link"]:
        raise ValueError("Unexpected performance columns")
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    titles = [visible_text(h) for h in re.findall(r"<h3\b[^>]*>(.*?)</h3>", mobile, re.S)]
    if (not titles or len(blocks) != table.count("<tr") or len(blocks) != len(titles) + 1
            or mobile.count("Inception date:") > len(titles)):
        raise ValueError("Fund table and mobile list differ")
    candidates = []
    skipped = []
    for pos, (block, title) in enumerate(zip(blocks[1:], titles, strict=True), 1):
        try:
            row = fund_row(block, title, today)
        except ValueError as exc:
            label = title.partition(" Inception date:")[0]
            if not label:
                label = visible_text(block).partition(" Inception date:")[0] or "unknown fund"
            skipped.append(f"row {pos} ({label}): {exc}")
            continue
        candidates.append((pos, row))
    # A shared link makes both identities ambiguous, regardless of row order.
    counts = Counter(row["fund_url"] for _, row in candidates)
    rows = []
    for pos, row in candidates:
        if counts[row["fund_url"]] > 1:
            skipped.append(f"row {pos} ({row['name']}): Duplicate fund link")
        else:
            rows.append(row)
    return rows, as_of.isoformat(), skipped


def fund_row(block, title, today):
    if "\ufffd" in block:
        raise ValueError("Damaged fund text")
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
    if len(cells) != len(FIELDS) + 2 or block.count("<td") != len(cells):
        raise ValueError("Missing or shifted fund field")
    links = [re.findall(r'href="(/funds/[a-z0-9-]+)"', cell) for cell in cells]
    if len(links[0]) != 1 or any(link != links[0] for link in links):
        raise ValueError("Mixed fund links")
    path = links[0][0]
    name, = [visible_text(a) for a in re.findall(r"<a\b[^>]*>(.*?)</a>", cells[0], re.S)]
    inception, = re.findall(r"Inception date:\s*([^<]+)</p>", cells[0])
    inception = visible_text(inception)
    started = datetime.strptime(inception, "%d %B %Y").date()
    if (not name or started > today
            or title != f"{name} Inception date: {inception}"):
        raise ValueError("Inconsistent fund identity or inception date")
    row = dict(name=name, fund_url="https://kernelwealth.co.nz" + path, inception=started.isoformat())
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", cells[0], re.S)
    if len(paragraphs) == 2 and visible_text(paragraphs[0]).startswith("Inception date:"):
        row["description"] = visible_text(paragraphs[1])
    for field, cell in zip(FIELDS, cells[1:-1], strict=True):
        raw = visible_text(cell)
        if raw == "N/A":
            row[field] = None
        elif re.fullmatch(r"-?\d+(?:\.\d+)?%", raw) and not (field == FIELDS[-1] and raw.startswith("-")):
            row[field] = raw[:-1]
        else:
            raise ValueError(f"Invalid percentage for {field}")
    row["partial"] = any(row[key] is None for key in FIELDS)
    return row


def fund_term(value):
    term = plain(value).replace("(", " ").replace(")", " ")
    term = re.sub(r"\bun hedged\b", "unhedged", " ".join(term.split()))
    term = term.removeprefix("kernel ").removesuffix(" fund")
    return re.sub(r"^s\s*(?:&|and)\s*p\s*500\b", "s&p 500", term)


def matches(term, name):
    label = fund_term(name)
    if term == "hedged":
        return term in label.split()
    return term in label or (term.endswith(" hedged") and term in label.replace(" nzd hedged", " hedged"))


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"kernelwealth.co.nz"}, timeout=15, max_bytes=2_000_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--fund", help="Text in the fund name, default all")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fund_term(args.fund) if args.fund is not None else ""
        if args.fund is not None and not term:
            raise Invalid("Supply fund text or omit --fund")
        page = fetch_page(URL)
        rows, date_label, skipped = parse(page, today)
        results = [r for r in rows if matches(term, r["name"])]
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=date_label)
        meta.update(total=len(rows) + len(skipped), skipped_count=len(skipped), skipped=skipped,
                    returned=len(results), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", partial=bool(skipped) or any(r["partial"] for r in results))
        if skipped:
            meta["notice"] += f" Skipped {len(skipped)}: " + " | ".join(skipped)
        if not results:
            if skipped:
                return error_envelope(6, "Cannot verify a match. " + meta["notice"], meta)
            return error_envelope(2, "Unknown fund name. Omit --fund for all published names.", meta)
        if (today - date.fromisoformat(date_label)).days > 62:
            meta["notice"] += " Stale performance figures over 62 days old."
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
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Kernel | {meta['returned']} of {meta['total']} funds | performance as of {meta['latest_data']}")
        print(meta["notice"])
        print("Fund | Inception | 3M | 1Y | 3Y pa | 5Y pa | Management fee pa")
        for r in data["results"]:
            print(" | ".join([r["name"], r["inception"], *[
                "N/A" if r[k] is None else r[k] + "%" for k in FIELDS]]))
            print(r["fund_url"], r.get("description", ""))
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
