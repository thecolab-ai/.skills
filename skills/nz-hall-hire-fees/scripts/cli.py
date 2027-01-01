#!/usr/bin/env python3
"""Read one NZ council's hall hire fees."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "kapiti": ("Kāpiti Coast District Council",
               "https://www.kapiticoast.govt.nz/services/fees-and-charges/service-fees-and-charges/facilities-charges/hall-hire-charges/"),
    "ruapehu": ("Ruapehu District Council",
                "https://www.ruapehudc.govt.nz/our-facilities/community-halls/council-hall-hire-fees-and-charges"),
    "mackenzie": ("Mackenzie District Council",
                  "https://www.mackenzie.govt.nz/council/fees-and-charges"),
}
def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period hall hire schedule. Fees unknown.")


def unavailable(raw):
    return re.search(r"<(?:del|s|strike)\b|line-through|\ufffd|\shidden\b|class=[^>]*\bhidden\b|"
                     r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)", html.unescape(raw), re.I)


def conditions_text(raw):
    require(not unavailable(raw))
    return clean(raw)


KITCHEN_NOTES = ("Kitchen for cup", "for catering use", "PFPP manager")


def tables(section):
    found = re.findall(r"<table\b[^>]*>.*?</table>", section, re.S)
    require(found and len(found) == section.count("<table") == section.count("</table>"))
    for table in found:
        row_pattern = r"<tr\b[^>]*>.*?</tr>"
        outside = re.sub(row_pattern, "", table, flags=re.S)
        require(not unavailable(outside) and not clean(outside))
        body = re.findall(row_pattern, table, re.S)
        require(body and len(body) == table.count("<tr") == table.count("</tr>"))
        rows = []
        for raw in body:
            # A spanning cell can shift later prices into a different column.
            require(not re.search(r"""\browspan\s*=(?!\s*(?:["']1["']|1[\s>]))""", raw, re.I))
            cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", raw, re.S)
            require(len(cells) == len(re.findall(r"<t[dh]\b", raw)) == len(re.findall(r"</t[dh]>", raw)))
            values = [clean(c) for c in cells]
            if unavailable(raw):
                require(rows and "colspan" not in raw.lower())
                require(not values or not any(term in values[0] for term in KITCHEN_NOTES))
                values = values[:1]
            rows.append(values)
        yield rows[0], rows[1:]


def kapiti(page, period):
    stamp, = re.findall(r'<div class="pdate">Updated ([^<]+)</div>', page)
    modified = datetime.strptime(stamp, "%d %B %Y").date()
    section, = re.findall(r"<h2>Hall hire</h2>(.*?)<h2>Other charges</h2>", page, re.S)
    conditions = conditions_text(section.split("<table", 1)[0])
    require(all(word in conditions for word in ("bond", "cancelled", "invoice", "access card", "discretion")))
    money = r"\$[0-9]+(?:\.[0-9]{2})?"
    require(re.search(r"bond of " + money + " to " + money, conditions)
            and re.search(r"cancelled less than [1-9][0-9]* days? before the hire date", conditions)
            and re.search(r"access card or key.*?" + money + " fee", conditions))
    (hall, hourly), (other, extras) = tables(section)
    require(hall == ["Hall", f"{period} Fee"])
    basis = "unknown unit"
    if hourly:
        require(hourly.pop(0) == ["", "per hour"])
        basis = "per hour"
    require(other == ["Others", f"{period} Fee"] and "Hall hire - others" in section)
    groups = [("Hall hire", basis, hourly), ("Hall hire - others", "See charge label", extras)]
    return groups, "GST treatment unspecified here. " + conditions, modified, None


def ruapehu(page, period):
    section, = re.findall(r"<h1>Council Hall Hire Fees and Charges</h1>(.*?)</article>", page, re.S)
    path, = re.findall(r'href="(/repository/[^"]+)">Fees and Charges ' + period.replace("/", "-") + r"</a>", section)
    require(path.endswith(period.replace("/", "-")))
    _, after_table = section.split("</table>")
    note = conditions_text(after_table).split("Document Links")[0].strip()
    require("Goods and Services Tax (GST)" in note and "actual and reasonable" in note)
    (header, rows), = tables(section)
    require(header == ["Associated costs for Hall Hire", "Charge"])
    groups = [("Council halls", header[0], [])]
    common = None
    for row in rows:
        if row == [""]:
            continue
        if row and row[0] == "All Hall Hire":
            require(common is None and len(row) == 2 and re.search(r"minimum [1-9][0-9]* hours?\b", row[1])
                    and "cleaning charge" in row[1] and "refundable bond" in row[1])
            common = row[1]
        elif len(row) == 1 and row[0].startswith(("Casual Hire", "Regular Users", "Additional Items")):
            groups.append(("Council halls", row[0], []))
        else:
            groups[-1][2].append(row)
    require(common and len(groups) == 4 and all(g[2] for g in groups))
    for group, prefix in zip(groups[1:3], ("Casual Hire", "Regular Users")):
        require(group[1].startswith(prefix) and any(r and r[0].startswith("Hourly") for r in group[2])
                and any(r and "Cleaning Charge" in r[0] for r in group[2]))
    require(groups[3][1] == "Additional Items" and sum(bool(r and "deposit" in r[0]) for r in groups[0][2]) >= 2)
    return groups, common + ". " + note, None, "https://www.ruapehudc.govt.nz" + path


def mackenzie(page, period):
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo is not None)
    section, = re.findall(r'<h3 id="hall-and-venue-hire">Hall and Venue Hire</h3>(.*?)<h3 id="information-requests">',
                          page, re.S)
    gst = "Unless stated otherwise all fees and charges are inclusive of GST."
    notice, = [m[0] for m in re.finditer(r"<(ul|p)\b[^>]*>.*?</\1>", page, re.S) if gst in clean(m[0])]
    require(not unavailable(notice))
    parts = re.split(r"<h4>(.*?)</h4>", section, flags=re.S)
    venues = parts[1::2]
    require({"Albury Hall", "Lake Tekapo Community Hall", "Mackenzie Community Centre",
             "Twizel Events Centre"} <= set(venues) and len(venues) == len(set(venues)))
    groups, notes = [], []
    for venue, block in zip(venues, parts[2::2]):
        for header, rows in tables(block):
            require(len(header) == 2 and header[0] and header[1] == f"Fees {period}")
            basis = header[0]
            if rows and rows[0] and any(term in rows[0][0] for term in KITCHEN_NOTES):
                require(len(rows[0]) == 2)
                if rows[0][1] in ("", "-"):
                    detail = rows.pop(0)[0]
                    if detail.casefold().startswith(basis.casefold() + " "):
                        detail = detail[len(basis):].strip()
                    basis += " " + detail

            if venue != "Albury Hall":
                # Only tiered tables reference the numbered user categories.
                tiers = ("Standard 2", "Regular user 3", "Commercial 4")
                labels = [r[0].replace("Commercial function 4", "Commercial 4") for r in rows if r]
                present = {tier for tier in tiers if any(label.startswith(tier) for label in labels)}
                if present:
                    rows.extend([tier] for tier in tiers if tier not in present)
            groups.append((clean(venue), basis, rows))
        raw_notes = re.sub(r"<table\b.*?</table>", "", block, flags=re.S)
        detail = conditions_text(raw_notes).split("Return to top")[0].strip()
        if venue != "Albury Hall":
            # Keep each definition within its own list item and venue.
            items = [clean(item) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", raw_notes, re.S)]
            for pattern in (r"2 Standard: Not for profit .+",
                            r"3 Regular user: user with [1-9][0-9]* or more pre-bookings",
                            r"4 Commercial: .+ working for profit"):
                require(sum(bool(re.fullmatch(pattern, item, re.I)) for item in items) == 1)
        if detail:
            notes.append(f"{venue} — {detail}")
    conditions = "GST inclusive unless stated. Albury mixes session and hourly labels. Preserve both. "
    return groups, conditions + " ".join(notes), modified.astimezone(NZ).date(), None


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page)
    require(page.count("</html>") == 1 and "\ufffd" not in re.sub(r"<td\b[^>]*>.*?</td>", "", page, flags=re.S)
            and not re.search(r"""<a\b[^>]*\bhref\s*=\s*["']?\?page=\d+""", page, re.I)
            and not re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I))
    current = today.year - int(today.month < 7)
    pattern = {
        "kapiti": r"(20\d\d)/\d\d Fee",
        "mackenzie": r"Fees (20\d\d)/\d\d",
        "ruapehu": r"Fees and Charges (20\d\d)-\d\d",
    }[council]
    years = {int(y) for y in re.findall(pattern, page)}
    if not years or current in years:
        year = current
    else:
        year, = years
        require(year < current)
    period = f"{year}/{str(year+1)[-2:]}"
    read = {"kapiti": kapiti, "mackenzie": mackenzie, "ruapehu": ruapehu}[council]
    groups, note, modified, link = read(page, period)
    require(not modified or modified <= today)
    fees, skipped = [], []
    for venue, basis, rows in groups:
        if not rows:
            skipped.append(f"{venue} / {basis} / missing fee rows")
        for i, row in enumerate(rows, 1):
            label = row[0] if row else ""
            amount = row[1] if len(row) == 2 else ""
            on_request = council == "ruapehu" and label == "Commercial users" and amount == "Upon request"
            if not label or (not on_request and not re.fullmatch(r"\$[0-9]+(?:\.[0-9]{2})?", amount)):
                skipped.append(f"{venue} / {basis} / {label or 'row ' + str(i)}")
                continue
            fees.append(dict(venue=venue, basis=basis, charge=label, fee_nzd=amount))
    require(any(fee["fee_nzd"].startswith("$") for fee in fees))
    if year < current:
        note += " Old fee year. Current fees unknown."
    return period, fees, note, modified.isoformat() if modified else None, skipped, link


def normalise(value):
    name = plain(value)
    for council, (owner, _) in SOURCES.items():
        if name == plain(owner):
            return council
    return "kapiti" if name == "kapiti coast" else name


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["kapiti"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15,
                                           max_bytes=1500000, expect_json=False)
        if final != url:
            raise ValueError("Redirected hall hire schedule")
        page = raw.decode("utf-8", "replace")
        period, fees, note, updated, skipped, link = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. See council reuse terms."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, schedule_url=link, paging_complete=True, conditions=note,
                    scope="Hall hire fees only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify hall hire fees: {exc}", provenance(url, owner))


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
        if m["schedule_url"]:
            print("Linked fee year", m["schedule_url"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["venue"], row["charge"], row["basis"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
