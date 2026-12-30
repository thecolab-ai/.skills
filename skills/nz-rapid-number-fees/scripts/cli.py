#!/usr/bin/env python3
"""Read one NZ council's RAPID numbering fees."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "mackenzie": ("Mackenzie District Council", "https://www.mackenzie.govt.nz/council/fees-and-charges"),
    "far-north": ("Far North District Council",
                  "https://www.fndc.govt.nz/Services/Property/rapid-numbers/Apply-for-a-RAPID-number"),
    "marlborough": ("Marlborough District Council",
                    "https://www.marlborough.govt.nz/services/property-addressing/rural-rapid"),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def council_key(value):
    name = plain(value).removesuffix(" district council")
    return "far-north" if name == "fndc" else name.replace(" ", "-")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


PAGING = re.compile(
    r"""<(?:a|link)\b[^>]*?(?:\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b|[?&](?:amp;)?(?:page|offset|start)=\d)""",
    re.I,
)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period RAPID numbering schedule. Fees unknown.")


def unavailable(raw):
    return re.search(r"<(?:del|s|strike)\b|line-through|\ufffd|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden",
                     raw, re.I)


def conditions_text(raw):
    require(not unavailable(raw))
    return clean(raw)


def table(block, header):
    require(block.count("<table") == block.count("</table>") == 1)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    require(len(rows) > 1 and len(rows) == block.count("<tr") == block.count("</tr>"))
    # Check the shared table and section markup separately from individual rows.
    require(not unavailable(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S)))
    require(not unavailable(rows[0]))
    require([conditions_text(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] == header)
    require(rows[0].count("<th") == 2 and "<td" not in rows[0])
    return rows[1:]


def modified(page, today):
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    value = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(value.tzinfo is not None and value.astimezone(NZ).date() <= today)
    return value.astimezone(NZ).date().isoformat()


def fee_rows(rows, labels):
    parsed = []
    for raw in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
        label = clean(cells[0]) if cells else ""
        intact = (len(cells) == raw.count("<td") == raw.count("</td>") == 2
                  and "<th" not in raw and not unavailable(raw))
        parsed.append((label, clean(cells[1]) if intact else ""))
    counts = Counter(label for label, amount in parsed)
    fees, skipped = [], []
    for i, (label, amount) in enumerate(parsed, 1):
        if label not in labels or counts[label] != 1 or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", amount):
            skipped.append(f"row {i} / {label or 'unknown charge'}")
            continue
        fees.append(dict(charge=label, fee_nzd=amount))
    if len(parsed) < len(labels):
        skipped.extend("missing / " + label for label in labels if not counts[label])
    return fees, skipped


def parse(page, council, today):
    # Retired conditions and markup examples can contain complete paragraphs.
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1\s*>", "", page, flags=re.I | re.S)
    require(page.count("</html>") == 1 and not PAGING.search(page))
    if council == "far-north":
        updated = modified(page, today)
        block, = re.findall(r"<h3>What is RAPID numbering\?</h3>(.*?)<h3>Related information</h3>", page, re.S)
        paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", block, re.S)
        prices = [p for p in paragraphs if "$" in clean(p)]
        require(len(prices) == 1 and clean(block).count("$") == 1)
        price, = re.findall(r"You can pay the (\$[0-9]+(?:\.[0-9]{2})?) administration fee using Visa or Mastercard$",
                            conditions_text(prices[0]))
        supply, = [conditions_text(p) for p in paragraphs if "no longer supply RAPID plates" in clean(p)]
        date, = re.findall(r"As at ([0-9]+ [A-Za-z]+ [0-9]{4}), FNDC will no longer supply RAPID plates\.", supply)
        require(datetime.strptime(date, "%d %B %Y").date() <= today)
        require(any(f"responsibility to source a plate as of {date}." in conditions_text(p)
                    for p in paragraphs if "responsibility to source a plate" in clean(p)))
        note = f"GST and fee period unspecified. FNDC stopped supplying plates as of {date}."
        note += " The council lists payment by Visa or Mastercard."
        timing = "The payment transaction is completed when you lodge this application."
        if any(not unavailable(p) and clean(p).endswith(timing) for p in paragraphs):
            note += " Payment is completed at lodgement."
        return [dict(charge="New RAPID number administration fee", fee_nzd=price)], [], updated, updated, note

    if council == "mackenzie":
        year = today.year - (today.month < 7)
        latest = f"{year}/{str(year+1)[-2:]}"
        updated = modified(page, today)
        block, = re.findall(r"<h4>RAPID Numbers</h4>(.*?)<h4\b", page, re.S)
        rows = table(block, ["", "Fees " + latest])
        fees, skipped = fee_rows(rows, ["Rapid Number application and plate", "New Rapid Plate"])
        require("<li>Unless stated otherwise all fees and charges are inclusive of GST.</li>" in page)
        note = "GST inclusive unless stated otherwise. New plate and combined application fees listed separately."
    else:
        latest = updated = None  # The last-modified attribute is for a global alert.
        block, = re.findall(r"RAPID number fees</span>(.*?)</section>", page, re.S)
        rows = table(block, ["Fee table: RAPID numbers (GST inclusive)", ""])
        require(conditions_text(rows[0]) == "Service Fee" and rows[0].count("<td") == 2)
        fees, skipped = fee_rows(rows[1:], ["Brand new RAPID plate", "Replacement RAPID plate"])
        paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", page, re.S)
        rule = [p for p in paragraphs if "range plate" in clean(p)]
        if (len(rule) == 1 and not unavailable(rule[0]) and
                re.match(r"Where up to five addresses share a single entranceway, Council will provide a range plate "
                         r"free of charge upon the issuance of the fifth RAPID number\.", clean(rule[0]))):
            fees.append(dict(charge=clean(rule[0]), fee_nzd="free of charge"))
        else:
            skipped.append("shared entrance range plate condition")
        note = "Paid plate fees include GST. Fee period and page update unknown."
        replacement = ("If your RAPID number plate has been lost, stolen, or damaged, "
                       "you can request a replacement by completing the RAPID Number Application Form.")
        if any(not unavailable(p) and clean(p) == replacement for p in paragraphs):
            note += " The council lists replacement for lost, stolen or damaged plates."
    require(fees)
    return fees, skipped, latest, updated, note



def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=council_key)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["mackenzie"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
        fees, skipped, period, updated, note = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. Personal non-commercial use." if args.council != "far-north" else f"© {owner}. Reuse permission unknown."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="RAPID fees only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked) or (args.council == "marlborough" and exc.status == 405)
        return error_envelope(4 if blocked else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify RAPID number fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m.get("latest_data", "date unknown"), "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
