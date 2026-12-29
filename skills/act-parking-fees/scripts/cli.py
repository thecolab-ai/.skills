#!/usr/bin/env python3
"""Read the Australian Capital Territory parking fee schedule."""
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
URL = f"https://{HOST}/driving-transport-and-parking/vehicle-and-transport-related-fees/parking-fees"
OWNER = "Access Canberra © Australian Capital Territory"
LICENCE = "CC BY 4.0"
GROUPS = {
    "short": "Rates applicable to all areas with short-stay pay parking",
    "city": "City Centre (including City and parts of Acton, Braddon, Parkes, Reid and Turner)",
    "town": "Belconnen, Woden and Tuggeranong Town Centres",
    "yarralumla": "Yarralumla",
    "group": "Dickson, Kingston and Manuka",
    "prepaid": "Pre-paid multi-day parking ticket fees",
}
WARNING = ("ACT Government rates in AUD. Keep area and row restrictions together. "
           "General short-stay and area tables may overlap. Blank rates are unknown. "
           "No determination for a particular space or stay.")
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
    section, = re.findall(r"<h1\b[^>]*>Parking fees</h1>(.*?)</main>", page, re.S)
    require(section.count("<table") == section.count("</table>") == len(GROUPS))
    parts = re.split(r"(<table\b.*?</table>)", section, flags=re.S)
    require(len(parts) == 2 * len(GROUPS) + 1 and not clean(parts[-1]))
    require(not any(HIDDEN.search(s) for s in parts[::2]))
    date, = re.findall(r"Fees effective (1 July [0-9]{4})", clean(parts[0]))
    effective = datetime.strptime(date, "%d %B %Y").date()
    require(effective <= today)
    intro = clean(parts[0])
    prefix = f"Fees effective {date} Pay and display parking ticket fees"
    require(intro.startswith(prefix) and intro.endswith(GROUPS["short"]))
    signage = intro[len(prefix):-len(GROUPS["short"])].strip()
    require("local signage" in signage)
    prepaid = clean(parts[-3])
    require(prepaid.startswith(GROUPS["prepaid"]) and "does not guarantee" in prepaid and "fee displayed" in prepaid)
    rows, skipped = [], []
    for i, (group, heading) in enumerate(GROUPS.items()):
        if group not in ("short", "prepaid"):
            require(clean(parts[i * 2]) == heading)
        table = parts[2 * i + 1]
        require(not HIDDEN.search(re.sub(r"<tbody>.*?</tbody>", "", table, flags=re.S)))
        header = re.findall(r'<th\b[^>]*\sid="([^"]+)"[^>]*>(.*?)</th>', table, re.S)
        columns = ["Multi-stay parking", "Fee"] if group == "prepaid" else ["Time restriction", "Maximum fee", "Hourly rate"]
        require([clean(v) for _, v in header] == columns)
        keys = [key for key, _ in header]
        require(len(set(keys)) == len(keys))
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        records = re.findall(r"<tr\b.*?</tr>", body, re.S)
        require(records and len(records) == body.count("<tr") == body.count("</tr>")
                and not re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S).strip())
        valid = []
        counts = Counter()
        for position, row in enumerate(records, 1):
            cells = re.findall(r'<td\b[^>]*\sheaders="([^"]+)"[^>]*>(.*?)</td>', row, re.S)
            values = [clean(v) for _, v in cells]
            item = values[0] if values else ""
            counts[item] += 1
            rate = values[2] if len(values) == 3 else ""
            if (not item or HIDDEN.search(row) or row.count("<td") != len(keys)
                    or [key for key, _ in cells] != keys or clean(row) != " ".join(v for v in values if v)
                    or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", values[1])
                    or (rate and not re.fullmatch(r"\$[0-9]+\.[0-9]{2} per hour( until maximum fee reached)?", rate))):
                skipped.append(f"{group} row {position} {item}")
                continue
            record = dict(group=group, section=heading, item=item)
            if group == "prepaid":
                record.update(ticket_fee_aud=values[1])
            else:
                record.update(maximum_fee_aud=values[1], hourly_rate_aud=rate or None)
            valid.append((position, record))
        for position, record in valid:
            if counts[record["item"]] > 1:
                skipped.append(f"{group} duplicate row {position} {record['item']}")
            else:
                rows.append(record)
    require(rows)
    return effective.isoformat(), rows, skipped, signage, prepaid


def lookup(args):
    zone = ZoneInfo("Australia/Sydney")
    page = fetch_text(URL)
    today = datetime.now(zone).date()
    effective, rows, skipped, signage, prepaid = parse(page, today)
    warning = WARNING
    if int(effective[:4]) < today.year - (today.month < 7):
        warning += " Old schedule. Current charges are unknown."
    selected = [r for r in rows if args.group in ("all", r["group"])]
    require(selected)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=effective)
    meta.update(total=len(rows) + len(skipped), returned=len(selected), partial=bool(skipped), skipped=skipped,
                skipped_count=len(skipped), currency="AUD", paging_complete=True, warning=warning,
                signage=signage, prepaid_conditions=prepaid)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, LICENCE, URL, "| effective", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(m["warning"], m["signage"])
    print(m["prepaid_conditions"])
    print(m["returned"], "of", m["total"], "entries | all sections read")
    if m["partial"]:
        print("Partial schedule. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        if r["group"] == "prepaid":
            print(r["section"], r["item"], r["ticket_fee_aud"], sep=" | ")
        else:
            print(r["section"], r["item"], "maximum " + r["maximum_fee_aud"],
                  r["hourly_rate_aud"] or "hourly rate unspecified", sep=" | ")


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
        message = str(exc) if code == 2 else "cannot verify parking rates or July dates"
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
