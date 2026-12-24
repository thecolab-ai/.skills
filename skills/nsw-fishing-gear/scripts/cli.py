#!/usr/bin/env python3
"""Read the DPIRD NSW recreational fishing gear rules."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "www.dpird.nsw.gov.au"
BASE = "https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/perm-prohib-"
OWNER = "NSW Department of Primary Industries and Regional Development"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0 unless excluded."
NOTE = ("Page month only. Legal effective dates unknown. Read all conditions and prohibitions. "
        "Local closures may apply. A dash gives no numeric maximum. No permission inferred.")
COLUMNS = {
    "saltwater": ["Recreational equipment permitted", "Maximum number permitted per person"],
    "freshwater": ["Non tidal waters (fishing technique)", "Maximum attended lines permitted for use",
                   "Maximum hooks per line permitted", "Maximum attended lines permitted in possession"],
}
PANELS = {
    "saltwater": ["Line fishing", "Hand", "Knife", "Pliers", "Hand (Nipper) pump", "Landing net",
                  "Bait trapping", "Hoop nets and witches hats", "Spanner crab net", "Crab trap",
                  "Lobster trap", "Prawn nets"],
    "freshwater": ["Open pyramid lift net", "Hoop or lift net", "Hand-hauled yabby net", "Shrimp trap"],
}
PANEL_FIELDS = {
    "freshwater": {
        "Open pyramid lift net": ("Dimensions", "Mesh size", "Maximum number", "Identification", "Maximum set time", "Waters"),
        "Hoop or lift net": ("Maximum dimensions", "Mesh size", "Maximum number", "Identification", "Maximum set time", "Waters"),
        "Hand-hauled yabby net": ("Maximum dimensions", "Mesh size", "Note", "Waters"),
        "Shrimp trap": ("Maximum dimensions", "Mesh size", "Entrance funnels", "Maximum number", "Identification", "Maximum set time", "Waters"),
    },
}
UNAVAILABLE = re.compile(r"""<(?:strike|s|del)\b|\shidden\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|aria-hidden=['"]true|\ufffd""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def lines(section):
    section = re.sub(r'</th>', ' | ', section)
    return "\n".join(filter(None, map(clean, re.split(r"</(?:h[234]|li|p|tr)>|<br\s*/?>", section))))


def summary(table, water):
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if len(rows) < (13 if water == "saltwater" else 6) or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete summary")
    headers = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', rows[0], re.S)
    columns = COLUMNS[water]
    ids = [key for key, _ in headers]
    if ([clean(v) for _, v in headers] != columns or len(set(ids)) != len(columns)
            or UNAVAILABLE.search(rows[0])):
        raise ValueError("Changed summary columns")
    results, skipped = [], []
    for pos, row in enumerate(rows[1:], 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', row, re.S)
        values = [clean(v) for _, v in cells]
        if (UNAVAILABLE.search(html.unescape(row)) or row.count("<td") != len(ids)
                or [key for key, _ in cells] != ids or not all(values)
                or not all(re.match(r"\d", v) or v == "-" and values[0] == "Spear/ spear gun"
                           for v in values[1:])):
            skipped.append(f"Summary row {pos}: {values[0] if values and values[0] else 'unknown'}")
        else:
            results.append(dict(zip(columns, values)))
    if not results:
        raise ValueError("No verifiable summary rows")
    return results, skipped


def validate_panel_tables(panel_map, water):
    expected_panels = PANEL_FIELDS.get(water, {})
    for title, expected in expected_panels.items():
        body = panel_map.get(title, "")
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        found = {}
        for row in rows:
            ths = re.findall(r"<th\b([^>]*)>(.*?)</th>", row, re.S)
            tds = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
            if len(ths) != 1 or len(tds) != 1:
                raise ValueError(f"Missing gear requirements ({title}: malformed row)")
            th_attrs, th_body = ths[0]
            td_attrs, td_body = tds[0]
            label, value = clean(th_body), clean(td_body)
            th_id = re.search(r'\bid="([^"]+)"', th_attrs)
            td_hdr = re.search(r'\bheaders="([^"]+)"', td_attrs)
            if not label or not value or (th_id and td_hdr and th_id.group(1) != td_hdr.group(1)) or label in found:
                raise ValueError(f"Missing gear requirements ({title}: invalid row {label or 'unknown'})")
            found[label] = value
        missing = [field for field in expected if field not in found]
        if missing:
            raise ValueError(f"Missing gear requirements ({title}: missing {', '.join(missing)})")


def parse(page, water, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    heading = f"<h1>Permitted and prohibited {water} fishing methods</h1>"
    if ("</html>" not in page or "<!--" in page or page.count(heading) != 1
            or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected or incomplete page")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta name="Dateline" content="([^"]+)"', page)
    date = datetime.strptime(stamp, "%B %Y")
    months = (today.year - date.year) * 12 + today.month - date.month
    if months < 0:
        raise ValueError("Future page month")
    content, = re.findall(r'<h2>Permitted</h2>(.*?)<aside class="rhs-column"', page, re.S)
    permitted, prohibited = content.split("<h2>Prohibited</h2>")
    intro, table = permitted.split("<table", 1)
    summary_markup, details = table.split("</table>", 1)
    shared = intro + details + prohibited
    if (UNAVAILABLE.search(html.unescape(shared)) or re.search(r"<t(?:head|body)\b[^>]*hidden", summary_markup) or UNAVAILABLE.search(table.split(">", 1)[0])
            or any(shared.count("<" + tag) != shared.count("</" + tag + ">")
                   for tag in ("li", "tr", "td", "th", "h4", "ul"))
            or any(not clean(v) for v in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", details, re.S))):
        raise ValueError("Incomplete or withdrawn conditions")
    panels = re.split(r'<h4 class="panel-title">(.*?)</h4>', details, flags=re.S)
    titles = list(map(clean, panels[1::2]))
    bodies = panels[2::2]
    if (not set(PANELS[water]).issubset(titles) or not all(map(clean, bodies))
            or not all(titles) or details.count("<h4") != len(titles)):
        raise ValueError("Missing gear requirements")
    validate_panel_tables(dict(zip(titles, bodies)), water)
    anchors = (["in use or in possession", "* A gang", "# This gear", "Hand-hauled net",
                "Scissors (push) net", "Scoop net"] if water == "saltwater" else
               ["above the tidal limits", "Attended lines", "Specific closures", "Bowfishing"])
    headings = (["Line fishing", "Invertebrates"] if water == "saltwater" else
                ["Gear and methods", "Fish filleting", "Baits", "Crayfish"])
    if (not all(a in clean(intro + details) for a in anchors)
            or not all(a in clean(prohibited) for a in ["You are not permitted to", *headings])
            or not clean(prohibited.split("</h3>")[-1])):
        raise ValueError("Missing exceptions or prohibitions")
    rows, skipped = summary(summary_markup, water)
    note = NOTE + (" Page over 12 months old. Rules may have changed." if months > 12 else "")
    return rows, dict(latest_data=stamp, scope=lines(intro), conditions=lines(details),
                      prohibited=lines(prohibited), links=re.findall(r'<a href="(https?://[^"]+)"', shared),
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                      total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, note=note)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("water", choices=COLUMNS)
    parser.add_argument("--json", action="store_true")
    url = BASE + "saltwater"
    try:
        args = parser.parse_args(argv)
        url = BASE + args.water
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000, same_page=True)
        rows, fields = parse(page, args.water, datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(fields)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(url, OWNER))
    except ValueError as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, f"Cannot read gear rules: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "summary rows.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        print(m["scope"])
        print(" | ".join(data["results"][0]))
        for row in data["results"]:
            print(" | ".join(row.values()))
        print(m["conditions"], "Prohibited", m["prohibited"], *m["links"], CREDIT, sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
