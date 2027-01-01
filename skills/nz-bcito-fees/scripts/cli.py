#!/usr/bin/env python3
"""Read BCITO trade pages and their Apprentice Fees tables."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "bcito.org.nz"
URL = "https://bcito.org.nz/find-a-trade/"
OWNER = "BCITO Limited"
LICENCE = "© BCITO Limited. Non-commercial, accurate and unmodified reproduction with credit only. https://bcito.org.nz/tees-and-cees/"
NOTE = ("Undated trade pages, NZD. Amount payable and GST treatment unknown. Keep table order and any "
        "conflicts. The separate annual schedule may differ. Off-job training and other charges may apply.")
PRICING = "https://bcito.org.nz/pricing/"

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)
PAGE_LINK = re.compile(
    r"""<a\b[^>]*\shref\s*=\s*["']?(?:(?:https://bcito\.org\.nz)?/find-a-trade(?:/[a-z-]+)?/?)?"""
    r"""\?(?:[^"'<>\s]*&(?:amp;)?)?page=\d""", re.I)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def payload(page):
    if "</html>" not in page or "�" in page or NEXT_LINK.search(page) or PAGE_LINK.search(page):
        raise ValueError("Incomplete page")
    parts = []
    for m in re.finditer(r"self\.__next_f\.push\(", page):
        chunk, _ = json.JSONDecoder().raw_decode(page, m.end())
        if chunk[0] == 1:
            parts.append(chunk[1])
    return "".join(parts)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def trade_key(value):
    return plain(value.replace("&", " and "))


def index(page, skipped=None):
    if skipped is None:
        skipped = []
    source = payload(page)
    links = Counter(re.findall(r'"trade_page":"([^"]+)"', source))
    cards = re.findall(r'<a href="/find-a-trade/([a-z-]+)/">(.*?)</a>', page, re.S)
    if not cards or not links:
        raise ValueError("Incomplete trade directory")
    items = {}
    counts = Counter(slug for slug, _ in cards)
    for slug, card in cards:
        path = f"/find-a-trade/{slug}/"
        titles = re.findall(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
        title = clean(titles[0]) if len(titles) == 1 else ""
        if not title or counts[slug] != 1 or links[path] != 1:
            skipped.append(f"Trade card {slug} (check title or link)")
            continue
        items[slug] = dict(trade=title, slug=slug, url=URL + slug + "/")
    for path in links:
        if path.removeprefix("/find-a-trade/").rstrip("/") not in counts:
            skipped.append(f"Missing trade card for {path}")
    if not items:
        raise ValueError("No verifiable trade cards")
    return items


def compare(heading, prefix, rows, key):
    values = []
    for row in rows:
        if row.get("first_year") and row.get("remaining_years"):
            price = row[key].replace(",", "")
            if not re.fullmatch(r"\$[0-9]+", price):
                return False
            values.append(int(price[1:]))
    match = re.fullmatch(prefix + r" \$([0-9]+)(?:-\$([0-9]+))?", heading.replace(",", ""))
    return bool(match and values and min(values) == int(match[1]) and max(values) == int(match[2] or match[1]))


def fees(page, trade):
    source = payload(page)
    duration, title = re.findall(r'<span[^>]*>([^<]*)</span><h1[^>]*>(.*?)</h1>', page, re.S)[0]
    if trade_key(clean(title)) != trade_key(trade) or not re.fullmatch(r"[0-9 .-]+years?", duration):
        raise ValueError("Trade or duration mismatch")
    marker, = re.finditer(r'"tradeAttributes":', source)
    attrs, _ = json.JSONDecoder().raw_decode(source, marker.end())
    if [a["icon"] for a in attrs] != ["qualification", "fees", "fees"]:
        raise ValueError("Unexpected trade summary")
    summary = [clean(a["text"]) for a in attrs[1:]]
    qualification = attrs[0].get("text")
    marker, = re.finditer(r'{"type":"table_content_block"', source)
    block = json.JSONDecoder().raw_decode(source, marker.start())[0]["value"]
    if block["heading"] != "Apprentice Fees" or block["description"] or ">Apprentice Fees</h3>" not in page:
        raise ValueError("Changed fee table")
    rows, issues, skipped = [], [], []
    for n, table in enumerate(block["table_blocks"]):
        data = table["value"]
        if n == 0:
            if (table["type"] != "three_column_table_block" or data["header_col1"] != "Subject"
                    or data["header_col2"] not in ("First Year", "First Years")
                    or data["header_col3"] != "Remaining Years"):
                raise ValueError("Unexpected fee columns")
            fields = ["subject", "first_year", "remaining_years"]
        else:
            if (table["type"] != "two_column_table_block" or data["header_col1"] != "Optional strand(s)"
                    or data["header_col2"]):
                raise ValueError("Unexpected strand columns")
            fields = ["optional_strands", "charge"]
        if not isinstance(data["content_rows"], list) or not data["content_rows"]:
            raise ValueError("Empty fee table")
        for i, record in enumerate(data["content_rows"], 1):
            location = f"Table {n + 1} row {i}"
            if not isinstance(record, dict):
                skipped.append(f"{location} (unreadable record)")
                continue
            raw = [record.get(f"col{j}") for j in range(1, len(fields) + 1)]
            values = [clean(cell) or None if isinstance(cell, str) else None for cell in raw]
            malformed = any(cell is not None and not isinstance(cell, str) for cell in raw)
            if not values[0]:
                skipped.append(f"{location} (missing subject)")
                continue
            if malformed or not any(values[1:]):
                issues.append(f"Table {n + 1} row {i}: incomplete fee details")
            elif not n and not all(values[1:]) and "strand" not in values[0].lower():
                issues.append(f"Table {n + 1} row {i}: incomplete fee columns")
            row = dict(zip(fields, values))
            # Some trades publish a paragraph per bullet instead of an HTML list.
            bullets = []
            for tag, content in re.findall(r"<(li|p)\b[^>]*>(.*?)</\1>", raw[0], re.S):
                text = clean(content)
                if tag == "li" or text.startswith("•"):
                    bullets.append(text.removeprefix("•").strip())
            if bullets:
                row["list_items"] = bullets
            rows.append(row)
    if not any(r.get("subject") and r.get("first_year") and r.get("remaining_years") for r in rows):
        raise ValueError("No complete programme fees")
    for label, prefix, key in zip(summary, [r"1st year", r"2nd\+ years?"], ["first_year", "remaining_years"]):
        if not compare(label, prefix, rows, key):
            issues.append(f"Table and headline disagree or cannot be reconciled: {label}. Fee unconfirmed.")
    return rows, dict(trade=clean(title), duration=duration, headline_fees=summary,
                      qualification=clean(qualification) if isinstance(qualification, str) else None, issues=issues,
                      skipped=skipped, partial=bool(issues or skipped))


def get(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1000000)
    if final.rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("trade", nargs="?", help="Trade name or slug from the index")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        skipped = []
        trades = index(get(url), skipped)
        details = {}
        if args.trade is None:
            rows = list(trades.values())
        else:
            key = trade_key(args.trade)
            matches = [t for t in trades.values() if key in (trade_key(t["trade"]), trade_key(t["slug"]))]
            if args.trade in trades:
                trade = trades[args.trade]
            elif len(matches) == 1:
                trade = matches[0]
            elif not matches and skipped:
                raise ValueError("Incomplete directory. Check " + ", ".join(skipped))
            else:
                raise Invalid("Unknown or ambiguous trade. Omit the argument for the list.")
            url = trade["url"]
            rows, details = fees(get(url), trade["trade"])
        skipped.extend(details.pop("skipped", []))
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(currency="NZD", warning=NOTE, schedule_page=PRICING, total=len(rows), returned=len(rows),
                    paging_complete=True, **details)
        meta.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or meta.get("issues")))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify BCITO tables ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["total"], "rows on one page", NOTE, PRICING)
        if "trade" in meta:
            print(meta["trade"], meta["qualification"] or "Qualification unknown", meta["duration"],
                  *meta["headline_fees"], sep=" | ")
            if meta["issues"]:
                print("Partial:", *meta["issues"], sep="\n")
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(" | ".join(f"{key}: {value or '—'}" for key, value in row.items() if key != "list_items"))
            for item in row.get("list_items", []):
                print("  •", item)
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
