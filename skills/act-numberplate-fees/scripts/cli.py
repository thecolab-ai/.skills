#!/usr/bin/env python3
"""Read the Australian Capital Territory numberplate fee schedule."""
import argparse
from collections import Counter
import html
import json
from urllib.parse import urlsplit
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from provenance import error_envelope, provenance, result_envelope

HOST = "www.accesscanberra.act.gov.au"
URL = f"https://{HOST}/driving-transport-and-parking/vehicle-and-transport-related-fees/numberplate-fees"
OWNER = "Access Canberra © Australian Capital Territory"
LICENCE = "CC BY 4.0"
GROUPS = {
    "exchange": "Exchange of numberplates",
    "replacement": "Replacement of numberplates",
    "remake": "Remake of current numberplates",
    "sequence": "Numberplates ordered out of sequence",
    "storage": "Numberplate storage",
    "transfer": "Transfer of rights",
    "rack": "Bike rack numberplates",
    "slogan": "Custom slogans and logos (not available in tin or 'Y' series numberplates)",
}
WARNING = ("Fees subject to change without notice. Keep the table heading and full conditions. "
           "Amounts for remaking plates exclude the purchase of display rights. "
           "Source wording with whitespace normalised.")
RIGHTS = f"https://{HOST}/driving-transport-and-parking/numberplates/non-standard-numberplates"
HIDDEN = re.compile(
    r"<(?:s|strike|del|template|script|style)\b|\bhidden\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|\ufffd",
    re.I,
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+"""
    r"""|>\s*Load more""", re.I,
)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
                                        expect_json=False)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed fee schedule")


def parse(page, today):
    page = visible_html(page, prices=True, markers={"template": "<template></template>"},
                        retain_hidden=r'<tr\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and "<!--" not in page and not PAGING.search(page))
    section, = re.findall(r"<h1\b[^>]*>Numberplate fees</h1>(.*?)</main>", page, re.S)
    require(section.count("<table") == section.count("</table>") == len(GROUPS))
    parts = re.split(r"(<table\b.*?</table>)", section, flags=re.S)
    require(len(parts) == 2 * len(GROUPS) + 1 and not any(clean(v) for v in parts[2::2]))
    require(not any(HIDDEN.search(s) for s in parts[::2]))
    date, = re.findall(r"Fees are correct as at (1 July [0-9]{4})\.", clean(parts[0]))
    require("subject to change without notice" in clean(parts[0]))
    published = datetime.strptime(date, "%d %B %Y").date()
    require(published <= today)
    rows, skipped = [], []
    for (group, heading), table in zip(GROUPS.items(), parts[1::2]):
        require(not HIDDEN.search(re.sub(r"<tbody>.*?</tbody>", "", table, flags=re.S)))
        header = re.findall(r'<th\b[^>]*\sid="([^"]+)"[^>]*>(.*?)</th>', table, re.S)
        require([clean(v) for _, v in header] == [heading, "Fee"])
        keys = [key for key, _ in header]
        require(len(set(keys)) == 2)
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        chunks = re.split(r"(<tr\b.*?</tr\s*>)", body, flags=re.I | re.S)
        records = chunks[1::2]
        require(len(records) == len(re.findall(r"<tr\b", body, re.I)) == len(re.findall(r"</tr\s*>", body, re.I)))
        require(records or clean(body))
        for position, gap in enumerate(chunks[::2]):
            require(not HIDDEN.search(gap))
            if clean(gap) or re.search(r"<t[dh]\b", gap, re.I):
                skipped.append(f"{group} unparsed content after {position} rows: {clean(gap)}")
        valid = []
        counts = Counter()
        for position, row in enumerate(records, 1):
            cells = re.findall(r'<td\b[^>]*\sheaders="([^"]+)"[^>]*>(.*?)</td>', row, re.I | re.S)
            item = clean(cells[0][1]) if cells else ""
            counts[item] += 1
            fee = clean(cells[1][1]) if len(cells) == 2 else ""
            if (not item or HIDDEN.search(row) or row.lower().count("<td") != 2 or clean(row) != f"{item} {fee}"
                    or [key for key, _ in cells] != keys or not re.fullmatch(r"Nil(?: fee)?|\$[0-9]+\.[0-9]{2}", fee)):
                skipped.append(f"{group} row {position} {item}")
                continue
            valid.append((position, dict(group=group, section=heading, item=item, fee_aud=fee)))
        for position, record in valid:
            if counts[record["item"]] > 1:
                skipped.append(f"{group} duplicate row {position} {record['item']}")
            else:
                rows.append(record)
    require(rows)
    return published.isoformat(), rows, skipped


def lookup(args):
    zone = ZoneInfo("Australia/Sydney")
    page = fetch_text(URL)
    today = datetime.now(zone).date()
    date, rows, skipped = parse(page, today)
    warning = WARNING
    if int(date[:4]) < today.year - (today.month < 7):
        warning += " Old schedule. Current charges are unknown."
    selected = [r for r in rows if args.group in ("all", r["group"])]
    require(selected)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
    meta.update(total=len(rows) + len(skipped), returned=len(selected), partial=bool(skipped), skipped=skipped,
                skipped_count=len(skipped), currency="AUD", paging_complete=True, warning=warning,
                non_standard_plates_url=RIGHTS)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, LICENCE, URL, "| as at", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(m["warning"])
    print("Non-standard plates", RIGHTS)
    print(m["returned"], "of", m["total"], "entries | all sections read")
    if m["partial"]:
        print("Partial schedule. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        print(r["section"], r["item"], r["fee_aud"], sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=["all", *GROUPS])
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Provide IANA time zone data for Australia/Sydney to verify July dates",
                              provenance(URL, OWNER, licence=LICENCE))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify numberplate fees or July dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
