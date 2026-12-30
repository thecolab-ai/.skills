#!/usr/bin/env python3
"""Read one Northern Territory ferry fare page from Island Connections."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Island Connections Northern Territory"
HOST = "www.islandconnections.com.au"
BASE = "https://" + HOST
TERMS = BASE + "/northern-territory-terms-conditions/"
DELETED = re.compile(r"line-through|<(?:del|strike|s)\b", re.I)
PAGES = {
    "mandorah": "/darwin/ferry-information/mandorah-ferry-fares/",
    "tiwi": "/tiwi-islands/ferry-information/tiwi-islands-ferry-fares/",
    "groote": "/groote-eylandt/ferry-information/groote-eylandt-ferry-fares/",
}
# Section, heading row, expected priced cells in each subsequent row.
TABLES = {
    "mandorah": [
        ("Standard ferry fares", ["Ticket type", "One Way", "Return", "Multi-trip^"], [3, 2, 3, 3, 1]),
        ("Frequent Traveller Fares", ["Ticket type", "Fare"], [1, 1, 1, 1, 1]),
    ],
    "tiwi": [
        ("Ferry fares", ["Ticket type", "One way", "Return", "Multi-ticket"], [2, 2, 2, 1, 1]),
    ],
    "groote": [
        ("Groote Eylandt - Bickerton - Numbulwar ferry fares",
         ["One way fares", "Anindilyakwa Child (5-14 years)", "Anindilyakwa Adult",
          "Child (5-14 years)", "Adult"], [4, 4, 4]),
    ],
}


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


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def table_rows(raw, section, headers, counts, skipped):
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", raw, re.S)
    if (len(rows) != len(counts) + 1 or len(rows) != raw.count("<tr")
            or len(rows) != raw.count("</tr>") or "rowspan" in raw):
        raise ValueError("Incomplete or changed fare table")
    heading = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if (list(map(plain, heading)) != list(map(plain, headers)) or "colspan" in rows[0]
            or DELETED.search(rows[0]) or "<sup" in rows[0]):
        raise ValueError("Changed fare columns")
    data = [[clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)] for tr in rows[1:]]
    prices = {}
    for cells in data:
        if cells:
            prices.setdefault(plain(cells[0]), set()).add(tuple(cells[1:]))
    seen = set()
    for i, (tr, cells, count) in enumerate(zip(rows[1:], data, counts), 1):
        label = cells[0] if cells else ""
        if label == "N/A" or re.fullmatch(r"\$?[\d,.]+", label):
            label = ""  # A price cannot identify a ticket.
        values = cells[1:]
        amounts = [v for v in values if v not in ("", "N/A")]
        if (len(cells) != len(headers) or len(cells) != tr.count("<td") or not plain(label)
                or clean(tr) != " ".join(filter(None, cells)) or plain(label) in seen
                or DELETED.search(tr) or re.search(r"colspan|<sup\b", tr, re.I)
                or any("\ufffd" in cell for cell in cells)):
            reason = "unreadable or repeated ticket"
        elif len(prices[plain(label)]) > 1:
            reason = "conflicting prices for the same ticket"
        elif len(amounts) != count or not all(re.fullmatch(r"\$?\d{1,3}(?:,\d{3})*\.\d{2}", v) for v in amounts):
            reason = "missing or changed price"
        else:
            seen.add(plain(label))
            yield dict(section=section, label=label, fares=dict(zip(headers[1:], (v or None for v in values))))
            continue
        skipped.append(dict(section=section, row=i, label=label or None, reason=reason))


def parse(page, area, now):
    url = BASE + PAGES[area]
    if ("</html>" not in page or f'<link href="{url}" rel="canonical">' not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|load more|page-numbers""", page, re.I)):
        raise ValueError("Wrong, incomplete or paged fare listing")
    stamp, = re.findall(r'"dateModified":"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Future or invalid page date")
    panels = re.findall(r'<li class="accordion-item-wrapper"[^>]*>(.*?)</li>', page, re.S)
    if len(panels) != len(TABLES[area]) or page.count("<table") != len(panels):
        raise ValueError("Missing or unexpected fare sections")
    results = []
    skipped = []
    notes = {}
    for panel, (title, headers, counts) in zip(panels, TABLES[area]):
        prefix, rest = panel.split("<table>")
        raw, suffix = rest.split("</table>")
        if plain(clean(prefix)) != plain(title):
            raise ValueError("Changed fare section")
        note = clean(suffix).replace("BOOK NOW", "").strip()
        markers = r"\*+|\^"
        if (not note or "\ufffd" in note or DELETED.search(suffix)
                or set(re.findall(markers, clean(raw))) - set(re.findall(markers, note))):
            raise ValueError("Missing ticket conditions")
        notes[title] = note
        results.extend(table_rows(raw, title, headers, counts, skipped))
    if not results:
        raise ValueError("No verifiable fare rows")
    return stamp, notes, results, (now - modified).days > 366, skipped


def area_name(value):
    name = plain(value)
    return {"tiwi islands": "tiwi", "groote eylandt": "groote"}.get(name, name)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", type=area_name, choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = BASE + PAGES["mandorah"]
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.area]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000,
                                             expect_json=False)
        if final != url:
            raise ValueError("Unexpected fare redirect")
        stamp, notes, rows, stale, skipped = parse(body.decode(), args.area, datetime.now(timezone.utc))
        warning = ("Published fares only. Prices can change. Effective dates, availability and eligibility unknown. "
                   "Blank cells are unknown. N/A is the operator's wording.")
        if args.area == "mandorah":
            warning += (" The multi-trip note and student footnote may be unclear. "
                        "Keep unsigned amounts as printed. Do not infer conditions.")
        if stale:
            warning += " Stale page, updated over 366 days ago. Current fares unknown."
        meta = provenance(url, OWNER, latest_data=stamp, licence="© Journey Beyond. All rights reserved.")
        meta.update(area=args.area, listed=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    currency="AUD", notes=notes, warning=warning, terms_url=TERMS)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ferry fares: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], "page updated", m["latest_data"])
        print(m["returned"], "of", m["listed"], "rows | AUD |", m["warning"])
        for issue in m["skipped"]:
            print("Partial. Skipped", issue["section"], "row", issue["row"], issue["label"] or "", issue["reason"])
        for section, note in m["notes"].items():
            print(section)
            for row in data["results"]:
                if row["section"] == section:
                    print(row["label"], *(f"{k} {v or 'unknown'}" for k, v in row["fares"].items()), sep=" | ")
            print(note)
        print(m["terms_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
