#!/usr/bin/env python3
"""Read Police Credit Union interest rates."""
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

ROOT = "https://www.policecu.org.nz"
URL = ROOT + "/about-us/rates/"
DETAIL = {"accounts": ROOT + "/accounts/", "term": ROOT + "/term-deposits/"}
OWNER = "Police and Families Credit Union"
LICENCE = "© Police Credit Union. All rights reserved."
NOTICE = ("Indicative annual rates for eligible NZ members only. Amounts in NZD. "
          "Effective date and freshness unknown. Rates may change. Check current conditions "
          "with the credit union. Fees and cash promotions excluded.")
PRODUCTS = {
    "home": ("Home Loans", ["", "Term", "Rate"]),
    "personal": ("Personal Loans and Overdrafts", ["Lending type", "Security", "Rate"]),
    "term": ("Term Deposits", ["Term", "Rate"]),
    "accounts": ("Accounts", ["Account", "Description", "Rate"]),
}
# A blank first cell continues a group. Check its qualifier against the named
# group to avoid treating a lost group heading as another rate for its neighbour.
FIXED = r"[1-9]\d? (?:months?|years?) fixed"
BONUS = r"Bonus Rate|Combined Rate"
GROUPS = {
    "home": {
        "Standard*": ("Floating", FIXED),
        "First Home TOGETHER": ("Floating", FIXED),
        "Retire Easy": ("Floating", None),
        "All home loans": (r"Default Interest \(in the event of a default\)", None),
    },
    "personal": {
        "Personal Loan": ("Fully secured by PSS or GSF", r"Partially secured by PSS or GSF|"
                          r"(?:Secured by motor vehicle|Unsecured) up to a maximum of \$[\d,]+"),
        "Overdraft": (r"Unsecured up to \$[\d,]+", r"Unsecured \$[\d,]+\.\d\d\+"),
        "Flexi Cash": ("Unsecured", None),
    },
    "accounts": {
        "Achiever Saver": ("", None), "Christmas Club": ("", None),
        "Bonus Saver": ("Base Rate", BONUS), "Future Saver": ("Base Rate", BONUS),
        "Spending and Goal Account": (r"\$0\s*[-‐‑‒–—―−]\s*\$[\d,]+", r"\$[\d,]+\.\d\d\+"),
    },
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def product_name(value):
    key = plain(value)
    return next((product for product, (title, _) in PRODUCTS.items() if plain(title) == key), key)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def complete(page):
    require(page.count("</html>") == 1 and not re.search(
            r"""rel\s*=\s*["']?next|<a\b[^>]*\bhref\s*=\s*["'][^"']*[?&](?:amp;)?page=\d+""", page, re.I),
            "Incomplete or paginated page")


def withdrawn(markup):
    return re.search(r"""<(?:s|strike|del)\b|line-through|\shidden\b|aria-hidden\s*=\s*["']?true|"""
                     r"display\s*:\s*none|visibility\s*:\s*hidden", markup, re.I)


def grid(page, product):
    complete(page)
    title, headers = PRODUCTS[product]
    require('<h1 class="color-navy">Rates and fees</h1>' in page, "Missing rates page title")
    chunks = re.split(r"<h3>(.*?)</h3>", page, flags=re.S)
    section, = [v for k, v in zip(chunks[1::2], chunks[2::2]) if text(k) == title]
    _, first = section.split("<table>", 1)
    body, rest = first.split("</table>", 1)
    require(body.count("<tbody>") == body.count("</tbody>") == 1 and "<table" not in body,
            "Incomplete rate table")
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    require(len(rows) > 1 and len(rows) == body.count("<tr") == body.count("</tr>"), "Incomplete rows")
    require(not withdrawn(rows[0]) and cells(rows[0]) == headers, "Changed rate headings")
    notes = []
    if product == "home":
        note = text(rest.partition("<table>")[0])
        require(re.fullmatch(r"\*Standard rates are for home loans with a minimum deposit of (\d+)%\. "
                             r"Home Loans with less than \1% deposit may include a high-LVR margin "
                             r"of up to \d+\.\d+% ?p\.a\. added to this rate\.", note), "Check home loan margin")
        notes.append(note)
    return rows[1:], notes


def cells(raw):
    return [text(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)]


def rate_kind(name, value):
    if name == "All home loans":
        if re.fullmatch(r"The interest rate applicable to the loan at the time, plus a margin of "
                        r"\d+(?:\.\d+)?% per annum\.", value):
            return "default margin"
    elif re.fullmatch(r"\d{1,2}\.\d\d% p\.a\.?", value):
        return "listed"
    elif name == "Personal Loan" and re.fullmatch(r"From \d{1,2}\.\d\d% p\.a\.(?: to \d{1,2}\.\d\d%)?", value):
        return "range" if " to " in value else "from"
    return None


def parse(page, product):
    records, notes = grid(page, product)
    rows, skipped, seen = {}, [], set()
    name = None
    last_months = 0
    size = len(PRODUCTS[product][1])
    for pos, record in enumerate(records, 1):
        _, _, raw = record.partition(">")
        parts = cells(raw)
        if len(parts) == size - 1 and raw.count("<td") == raw.count("</td>") == size - 1:
            # Only retain the group if the remaining cells pass the normal label checks.
            parts.append("")
        elif len(parts) != size or raw.count("<td") != size or raw.count("</td>") != size:
            skipped.append(f"{product} row {pos} (check cells)")
            name = None
            continue
        detail, rate = parts[-2:]
        if product == "term":
            name, pattern = "Term Deposits", r"[1-9]\d? months?"
        else:
            first = bool(parts[0])
            if first:
                name = parts[0]
                last_months = 0
            pattern = GROUPS[product].get(name, (None, None))[0 if first else 1]
        if (pattern is None or not re.fullmatch(pattern, detail)
                or re.search(r"(?:row|col)span=", raw, re.I)
                or withdrawn(raw.rsplit("<td", 1)[0])):
            skipped.append(f"{product} row {pos} ({name or 'unknown group'}, check labels)")
            name = None
            continue
        if product == "home" and not first:
            # A missing floating row must not attach the next block to this one.
            months = int(detail.split()[0]) * (12 if "year" in detail else 1)
            if months < last_months:
                skipped.append(f"home row {pos} (check missing product heading)")
                name = None
                continue
            last_months = months
        key = (name, plain(detail))
        label = f"{name} {detail}".strip()
        if key in seen:
            if rows.pop(key, None):
                skipped.append(label + " (duplicate)")
            skipped.append(label + " (duplicate)")
            continue
        seen.add(key)
        kind = rate_kind(name, rate)
        if not kind or withdrawn(record):
            skipped.append(label + " (check rate)")
            continue
        rows[key] = dict(product=name, term_security_or_tier=detail or None, rate_text=rate, rate_kind=kind)
    require(rows, "No readable rates")
    return list(rows.values()), skipped, notes


def details(page, product, warnings=None):
    complete(page)
    page = re.sub(r"<(del|s|strike|script|style)\b[^>]*>.*?</\1>|<!--.*?-->", "", page, flags=re.I | re.S)
    if warnings is None:
        warnings = []
    if product == "term":
        notes = []
        content = text(page)
        for label, pattern in (
            ("limits and payout", r"\$[\d,]+ minimum investment\. Maximum combined amount of "
                                  r"\$[\d,]+\. Interest paid out [^.]+\."),
            ("compounding", r"Interest on term deposits \d+ months or longer can be compounded [a-z, ]+?(?=, which means |\.)"),
            ("maturity", r"On maturity term deposits can be [a-zA-Z ,]+\."),
        ):
            found = re.findall(pattern, content)
            if len(found) == 1:
                notes.append(found[0])
            else:
                warnings.append(f"Term deposit {label} options could not be verified.")
        return notes

    notes = []
    card = []
    for name in ("Bonus Saver", "Future Saver"):
        blocks = page.split(f'<h3 class="mb-6">{name}</h3>')
        block = text(blocks[1].split("<h3", 1)[0]) if len(blocks) == 2 else ""
        conditions = re.findall(r"Earn bonus interest when [^.]+\.", block)
        if (len(conditions) == 1 and "no withdrawals" in conditions[0]
                and re.search(r"at least \$[\d,]+ each month", conditions[0])):
            notes.append(name + " — " + conditions[0])
        else:
            warnings.append(name + " bonus conditions unavailable.")
        if name == "Future Saver":
            card = re.findall(r"For members aged between \d+ and \d+ years of age\.", block)
    ages = re.findall(r"Future saver Eligible for members under \d+ years old\.", text(page))
    if len(ages) == 1:
        notes.append(ages[0])
    if len(card) == 1:
        notes.append("Future Saver — " + card[0])
    if len(ages) != 1 or len(card) != 1:
        warnings.append("Future Saver age information incomplete.")
    else:
        warnings.append("Future Saver age wording differs between the product card and fine print. "
                        "Eligibility unknown.")
    return notes


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.policecu.org.nz"}, timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source redirect")
    return raw.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", choices=PRODUCTS, type=product_name, help="command or full rate table heading")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        rows, skipped, notes = parse(fetch(URL), args.product)
        warnings = []
        if args.product in DETAIL:
            try:
                notes.extend(details(fetch(DETAIL[args.product]), args.product, warnings))
            except (nzfetch.FetchError, ValueError):
                warnings.append("Additional product conditions unavailable. Check the linked product page.")
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, latest_data=None,
                    notice=NOTICE, partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped),
                    conditions=notes, conditions_url=DETAIL.get(args.product, URL), warnings=warnings)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Police Credit Union rates. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["returned"], "of", meta["total"], "rate rows")
        print(NOTICE)
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        for note in meta["conditions"] + meta["warnings"]:
            print(note)
        for row in data["results"]:
            print(row["product"], row["term_security_or_tier"] or "—", row["rate_text"], sep=" | ")
        if meta["conditions_url"] != URL:
            print(meta["conditions_url"])
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
