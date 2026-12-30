#!/usr/bin/env python3
"""Read one NZ council's mobile trading fees."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "timaru": ("Timaru District Council",
               "https://www.timaru.govt.nz/council/publications/fees-and-charges/licence-fees/bylaw-licences"),
    "otorohanga": ("Ōtorohanga District Council",
                   "https://www.otodc.govt.nz/about-council/fees-and-charges"),
    "mackenzie": ("Mackenzie District Council",
                  "https://www.mackenzie.govt.nz/council/fees-and-charges"),
}
# HTML rel is a space-separated list, e.g. rel="nofollow next".
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])""", re.I)


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period mobile trading schedule. Fees unknown.")


def unavailable(raw):
    return re.search(r"<(?:del|s|strike)\b|line-through|\ufffd|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden",
                     html.unescape(raw), re.I)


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
    return rows[1:]


def before(rows, boundary):
    end, = [i for i, row in enumerate(rows) if clean(row).startswith(boundary)]
    require(end > 0)
    return rows[:end]


def timaru(page, year, period):
    stamp, = re.findall(r'<p class="published-date">Last updated: ([^<]+)</p>', page)
    modified = datetime.strptime(stamp, "%d %b %Y").date()
    block, = re.findall(r"<h3>Bylaws Licences</h3>(.*?)<h3>Bylaws Regulatory function", page, re.S)
    rows = before(table(block, ["Description", f"{period} (GST incl.)"]), "Street Dining Areas")
    require("all charges are GST inclusive unless indicated otherwise." in page)
    return [("Bylaws Licences", rows)], modified, "GST inclusive unless indicated. Street dining and enforcement excluded."


def otorohanga(page, year, period):
    block, = re.findall(r"<p>Licences Fees and Charges approved for (.*?)</table>", page, re.S)
    intro, body = block.split("<table")
    dates = f"1 July {year} to 30 June {year+1}."
    require(conditions_text(intro) == dates + " All fees and charges are inclusive of GST (except as noted *).")
    rows = table("<table" + body + "</table>", ["Licences", "Fee (incl GST)"])
    title = "Trading in a Public Place - Mobile or Temporary Trading"
    start, = [i for i, row in enumerate(rows) if "<th " in row and plain(clean(row)) == plain(title)]
    require(not unavailable(rows[start]))
    selected = before(rows[start+1:], "Offensive Trades")
    return [(clean(rows[start]), selected)], None, "GST inclusive except where marked with an asterisk."


def mackenzie(page, year, period):
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo is not None)
    section, = re.findall(r'<h3 id="mobile-trading">Mobile Trading</h3>(.*?)<h3 id="parks-and-reserves">', page, re.S)
    environmental, = re.findall(r'<h3 id="environmental-health">Environmental Health</h3>(.*?)<h3 id="food-act">',
                                page, re.S)
    require("Unless stated otherwise all fees and charges are inclusive of GST." in page)
    policy = conditions_text(environmental.split("<table", 1)[0])
    require("recover all fair and reasonable costs" in policy)
    header = ["", f"Fees {period}"]
    groups = [("Mobile Trading", table(section, header)),
              ("Environmental Health", before(table(environmental, header), "Camping ground registration"))]
    return groups, modified.astimezone(NZ).date(), "GST inclusive unless stated. " + policy


def valid_charge(council, section, label, amount):
    money = r"\$[0-9]+\.[0-9]{2}"
    if council == "timaru":
        if label.startswith("Annual Multiple mobile shop outlets for same produce/same trader"):
            return re.fullmatch(money + r" for first unit plus [0-9]+% for each additional unit", amount)
        return re.fullmatch(r"(?:Annual|Monthly|One Day) Mobile Shop (?:or|/) Stall(?: or Hawkers)? permit / public trader",
                            label, re.I) and re.fullmatch(money, amount)
    if council == "otorohanga":
        # Dash folding must not turn a negative duration into a valid term.
        if re.search(r"\bfor\s*[-\u2010-\u2015\u2212]\s*[0-9]", label, re.I):
            return False
        text = plain(label)
        return (text.startswith("mobile trading ") and re.search(
            r" (?:annual permit per site|temporary permit for 0*[1-9][0-9]* months per location|one day permit)$",
            text) and re.fullmatch(money, amount))
    if section == "Environmental Health":
        if label.startswith("Multiple mobile shop outlets for same produce/same trader"):
            percent = re.search(r"plus ([0-9]+)% for each additional fee", label)
            return percent and re.fullmatch(money + r" \+ " + percent[1] + r"% for additional units", amount)
        return label == "Food premises fee per hour (including mobile shop food premises)" and re.fullmatch(money, amount)
    return (re.fullmatch(r"Mobile Shop and Trader [Ll]icense(?: compliance inspection if required \(per inspection\) "
                         r"(?:fixed fee for the first hour|and fixed fee per [0-9]+ minutes or part thereof after that))?",
                         label) and re.fullmatch(money, amount))


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page)
    require(page.count("</html>") == 1 and not NEXT_LINK.search(page))
    year = today.year if today.month >= 7 else today.year - 1
    period = f"{year}/{str(year+1)[-2:]}"
    read = {"timaru": timaru, "mackenzie": mackenzie, "otorohanga": otorohanga}[council]
    groups, modified, note = read(page, year, period)
    require(not modified or modified <= today)
    fees, skipped = [], []
    for section, rows in groups:
        parsed = []
        for raw in rows:
            raw = re.sub(r"""<th\b(?=[^>]*\bscope=["']row["'])([^>]*)>(.*?)</th>""",
                         r"<td\1>\2</td>", raw, count=1, flags=re.S)
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
            label = clean(cells[0]) if cells else ""
            intact = "<th" not in raw and len(cells) == raw.count("<td") == raw.count("</td>") == 2 and not unavailable(raw)
            parsed.append((label, clean(cells[1]) if intact else ""))
        counts = Counter(plain(label) for label, amount in parsed)
        for i, (label, amount) in enumerate(parsed, 1):
            if counts[plain(label)] != 1 or not valid_charge(council, section, label, amount):
                skipped.append(f"{section} / row {i} / {label or 'unknown charge'}")
                continue
            fees.append(dict(section=section, charge=label, fee_nzd=amount))
    require(fees)
    return period, fees, note, modified.isoformat() if modified else None, skipped


def normalise(value):
    return re.sub(r" district(?: council)?$", "", plain(value)).replace(" ", "")


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["timaru"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = fetch(url)
        period, fees, note, updated, skipped = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. Personal non-commercial use."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="Mobile trading fees only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify mobile trading fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["latest_data"], "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["section"], row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
