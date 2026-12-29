#!/usr/bin/env python3
"""Read Northern Territory registration fee tables."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
SOURCE = f"https://{HOST}/driving/rego/fees/registration-fees"
OWNER = "Northern Territory Government of Australia"
LICENCE = "Copyright NT Government. Restricted reuse. Check fair dealing or express permission."
TERMS = ["12 months", "6 months", "3 months", "1 month"]
ENGINE = ["Engine size (cc)", *TERMS]
FEE = ["Description", "Fee"]
DELETED = re.compile(r"line-through|<(?:del|strike|s)\b", re.I)
SECTIONS = [
    ("other", "Administration", FEE, 3),
    ("other", "Number plate", FEE, 8),
    ("other", "Trader's plate", ["Description - cars only", "Fee"], 2),
    ("other", "History search", FEE, 3),
    ("other", "Replacement registration certificate", FEE, 1),
    ("other", "Transfer of ownership", FEE, 2),
    ("other", "Temporary licence", ["Vehicle type", "Fee"], 2),
    ("light", "Light vehicle registration", ENGINE, 5),
    ("light", "Light vehicle registration", ENGINE, 10),
    ("motorcycle", "Motorcycle registration", ENGINE, 4),
    ("trailer", "Trailer and caravan registration", ["Tare weight (kg)", *TERMS], 13),
    ("electric", "Electric vehicle registration", ["Description", *TERMS], 3),
    ("club", "Club and dedicated rally car scheme registration", ["Description", "12 months"], 3),
    ("inspection", "Vehicle inspection", ["Vehicle type", "Prescribed fee"], 3),
]
NOTES = {
    "other": ("Additional number plate or NHV fee may apply. Trader plates here are for cars only. "
              "Replacement certificates require current registration. Temporary licence bands omit exactly 4.5 t."),
    "light": ("Overlapping engine bands. First heading says less than 3000cc but rows extend to 3000. "
              "Second heading is ambiguous. Keep both tables. Applicability unknown."),
    "electric": "Plug-in vehicle prices are private use only. Concessions depend on eligibility.",
    "inspection": ("Authorised inspectors may charge less. Government roadworthy inspections are added at payment. "
                   "Defect clearance inspections require prepayment."),
}
NOTE = ("AUD. Registration fees include MAC insurance. Effective dates unknown, subject to change. "
        "No quote or determination of applicable band.")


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def require(test):
    if not test:
        raise ValueError("incomplete or changed registration fee schedule")


def row_charges(row, cells, headers, hybrid):
    item = plain(cells[0])
    if hybrid:
        attrs = re.findall(r"<td\b([^>]*)>", row)
        require(len(cells) == len(attrs) == 2 and "colspan" not in attrs[0]
                and re.search(r'\scolspan="4"', attrs[1]) and "hybrid" in item
                and "based on engine capacity" in plain(cells[1]))
        return {"All periods": cells[1]}
    require(len(cells) == len(headers) and "colspan" not in row)
    pattern = r"\$[1-9]\d{0,2}(?:,\d{3})*(?:\.\d\d)?"
    if item == "stamp duty":
        pattern = r"\d+(?:\.\d+)?% of purchase price"
    elif item == "vehicles over 4.5 tonnes":
        pattern += r" \(plus one week['’]s vehicle registration\)"
    require(all(re.fullmatch(pattern, value) for value in cells[1:]))
    return dict(zip(headers[1:], cells[1:]))


def read_table(table, spec, caption, skipped):
    key, heading, headers, count = spec
    raw = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    require(len(raw) == table.count("<tr") == table.count("</tr>") == count + 1 and "rowspan" not in table)
    columns = [plain(clean(c)) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", raw[0], re.S)]
    require(columns == list(map(plain, headers)) and "colspan" not in raw[0] and not DELETED.search(raw[0]))
    data = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in raw[1:]]
    prices = {}
    for cells in data:
        if cells:
            prices.setdefault(plain(cells[0]), set()).add(tuple(cells[1:]))
    results, seen = [], set()
    for i, (row, cells) in enumerate(zip(raw[1:], data), 1):
        item = cells[0] if cells and not cells[0].startswith("$") else None
        if item and len(prices[plain(item)]) > 1:
            skipped.append(dict(section=heading, group=caption, row=i, item=item,
                                reason="Conflicting charges for the same item"))
            continue
        try:
            require(plain(item) and all(cells) and clean(row) == " ".join(cells))
            require(plain(item) not in seen and not DELETED.search(row) and "\ufffd" not in clean(row))
            charges = row_charges(row, cells, headers, key == "electric" and i == 1)
        except ValueError:
            skipped.append(dict(section=heading, group=caption, row=i, item=item,
                                reason="Invalid or repeated item, layout or charge"))
            continue
        seen.add(plain(item))
        results.append(dict(section=heading, group=caption, basis=headers[0], item=item, charges=charges))
    return results


def extra_details(page, group):
    details = {}
    label = {"light": "light vehicle", "motorcycle": "motorcycle", "trailer": "trailer"}.get(group)
    if label:
        for url, text in re.findall(r'<a href="(https://nt\.gov\.au/_media/[^"?#]+\.pdf)">(.*?)</a>', page, re.S):
            if plain(clean(text)).startswith(f"breakdown of {label} registration fees "):
                details["breakdown_url"] = url
    marker = {"electric": "eligible plug in electric vehicles", "inspection": "must not charge more"}.get(group)
    if marker:
        for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", page, re.S):
            if marker in plain(clean(paragraph)):
                require(not DELETED.search(paragraph) and "\ufffd" not in clean(paragraph))
                details["condition"] = clean(paragraph)
                break
    return details


def parse(page, group, today):
    require("</html>" in page and not re.search(r"""\brel\s*=\s*['"]?next\b|load more|page-numbers""", page, re.I))
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    day = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if day > today:
        raise ValueError("future registration schedule")
    text = plain(clean(page))
    for condition in ("include Motor Accidents Compensation", "Number plate or NHV fee may also apply",
                      "only be issued for vehicles with current registration", "They may charge less",
                      "pre-pay for a defect clearance inspection", "eligible plug-in electric vehicles"):
        require(plain(condition) in text)
    tables = list(re.finditer(r"<table\b.*?</table>", page, re.S))
    require(len(tables) == page.count("<table") == len(SECTIONS))
    start = 0
    light_seen = False
    results = []
    skipped = []
    for spec, match in zip(SECTIONS, tables):
        before = page[start:match.start()]
        if spec[0] != "light" or not light_seen:
            require(plain(clean(re.findall("<h[234]\\b.*?</h[234]>", before, re.S)[-1])) == plain(spec[1]))
        caption = None
        if spec[0] == "light":
            caption, = [clean(p) for p in re.findall(r"<p\b.*?</p>", before, re.S) if "cylinders" in p]
            require("\ufffd" not in caption and "3000cc" in caption
                    and ("less than" if not light_seen else "greater than") in caption)
            light_seen = True
        start = match.end()
        if spec[0] == group:
            results.extend(read_table(match.group(), spec, caption, skipped))
    require(results)
    return day.isoformat(), results, skipped


def lookup(group):
    body, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={HOST}, timeout=18, max_bytes=500_000,
                                         expect_json=False)
    if final != SOURCE:
        raise ValueError("Unexpected registration schedule redirect")
    page = body.decode()
    today = datetime.now(timezone.utc).date()
    stamp, rows, skipped = parse(page, group, today)
    meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(total=len(rows) + len(skipped), returned=len(rows), partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped, paging_complete=True, currency="AUD", effective_date=None,
                warning=(NOTE + " " + NOTES.get(group, "")).strip())
    meta.update(extra_details(page, group))
    if (today - datetime.fromisoformat(stamp).date()).days > 400:
        meta["warning"] += " Schedule over 400 days old. Current fees unknown."
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "|", m["returned"], "of", m["total"], "rows | page modified", m["latest_data"],
          "| retrieved", m["retrieved_at"])
    print(m["warning"])
    if "condition" in m:
        print(m["condition"])
    if "breakdown_url" in m:
        print("Fee breakdown PDF", m["breakdown_url"])
    for issue in m["skipped"]:
        print("Partial. Skipped", issue["group"] or issue["section"], "row", issue["row"], issue["item"] or "")
    for row in result["results"]:
        amounts = " | ".join(f"{key} {value}" for key, value in row["charges"].items())
        print(row["group"] or row["section"], row["basis"], row["item"], amounts, sep=" | ")
    print(SOURCE, LICENCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", type=plain, choices=sorted({s[0] for s in SECTIONS}))
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv).section)
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        code, message = 6, f"cannot verify NT fees: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
