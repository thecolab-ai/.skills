#!/usr/bin/env python3
"""Read the selected offences summary on South Australia's My Licence site."""
import argparse
import unicodedata
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "mylicence.sa.gov.au"
URL = "https://mylicence.sa.gov.au/roadrules/offences-and-penalties"
OWNER = "Government of South Australia, My Licence"
LICENCE = "CC BY 4.0"
BASE = ["Offence", "Legislation", "Expiation fee* $"]
POINTS = "Demerit points"
HEADERS = {
    "corporate": BASE,
    "speeding": [*BASE, "Expiation fee for road trains* $", POINTS],
    "general": ["Type", *BASE, POINTS],
    "novice": ["Offences", "Act / Regulation", "Expiation fee $", POINTS],
}
BANDS = ["by less than 10 km/h", "by 10 km/h or more but less than 20 km/h",
         "by 20 km/h or more but less than 30 km/h", "by 30 km/h or more but less than 45 km/h",
         "by 45 km/h or more"]
CHILDREN = {"general": ("1 person", "more than 1 person"), "novice": ("only one plate affixed", "no plates affixed")}
WARNING = ("Selected My Licence rows only. Actual liability unknown. The two levy notes differ on age detail. "
           "A December 2026 check found differences with SA Police PD320A for novice phone use and road "
           "train speeding. Do not treat this summary as a determination. Blanks and dashes are unspecified.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(condition):
    if not condition:
        raise ValueError("unverified schedule")


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def withdrawn(raw):
    return re.search(r"<(?:del|s|strike)\b|\bhidden\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden", raw, re.I)


def entries(section, table, notes, skipped):
    records = re.findall(r"<tr\b.*?</tr>", table, re.S)
    require(len(records) > 1 and len(records) == table.count("<tr") == table.count("</tr>"))
    header = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', records[0], re.S)
    require([clean(label) for _, label in header] == HEADERS[section])
    columns = [key for key, _ in header]
    require(len(set(columns)) == len(columns) and not withdrawn(records[0]))
    category, remaining, parent = None, 0, None
    for i, record in enumerate(records[1:], 1):
        cells = re.findall(r'<td\b([^>]*)>(.*?)</td>', record, re.S)
        values = [clean(cell) for _, cell in cells]
        if section == "general" and len(cells) == 1 and "colspan" in cells[0][0]:
            require(not withdrawn(record) and "Prescribed road" in values[0] and "GVM" in values[0])
            notes["trucks_and_buses"] = values[0]
            continue
        keys = [m[1] if (m := re.search(r'headers="([^"]+)"', attrs)) else "" for attrs, _ in cells]
        continued = section == "general" and keys == columns[1:]
        valid = keys == columns or continued
        if section == "general":
            if continued:
                valid = remaining > 0
                remaining -= 1
            else:
                if remaining > 0 and len(keys) >= len(columns):
                    skipped.append(f"{category}: incomplete row group")
                category, remaining = None, 0
                if keys and keys[0] == columns[0]:
                    category = values.pop(0) or None
                    if withdrawn(cells[0][1]):
                        category = None
                    span = re.search(r'rowspan="([0-9]{1,3})"', cells[0][0])
                    remaining = int(span[1]) - 1 if span else 0
        label = values[0] if values and values[0] else f"row {i}"
        if not valid or withdrawn(record) or not values[0] or record.count("<td") != len(cells):
            skipped.append(f"{section}: {label}")
            continue
        offence, law, fee, *other = values
        points = other[-1] if other else None
        train = other[0] if section == "speeding" else None
        if section in CHILDREN:
            if offence.endswith(":") and not fee and not points:
                if (section == "general" and "passengers under 16" in offence or
                        section == "novice" and "plates" in offence and law):
                    parent = (i, offence, law)
                    continue
            # In both tables the offence is the fourth cell from the right.
            # A self-contained offence can have its own inline list after the text.
            before, listed, _ = cells[-4][1].partition("<li")
            listed = listed and not clean(before)
            if listed or offence in CHILDREN[section]:
                if not parent or i - parent[0] > 2:
                    skipped.append(f"{section}: missing context for {label}")
                    continue
                offence = parent[1] + " " + offence
                law = law or parent[2]
        numeric = re.fullmatch(r"[0-9]+", fee)
        if (not law or not (numeric or section == "general" and fee == "Court imposed penalty")
                or (train is not None and not re.fullmatch(r"[0-9]+", train))
                or (points and not re.fullmatch(r"[0-9]+|-", points))):
            skipped.append(f"{section}: {label}")
            continue
        yield dict(section=section, category=category, offence=offence, legislation=law,
                   expiation_fee_aud=int(fee) if numeric else None, court_imposed=not numeric,
                   road_train_fee_aud=int(train) if train else None, demerit_points=points or None)


def parse(page, today):
    require("Summary of offences and penalties" in page and "</html>" in page and "\ufffd" not in page and not re.search(r"""rel=['"]next""", page))
    empty_page.no_next_page(page)
    summary = page.split("Summary of offences and penalties")[-1]
    summary, end, _ = summary.partition("Penalties for drink and drug driving")
    require(end and summary.count("<table") == summary.count("</table>") == 4)
    parts = re.split(r"(<table\b.*?</table>)", summary, flags=re.S)
    require(len(parts) == 9 and not any(withdrawn(raw) for raw in parts[::2]))
    intro, middle, gap, novice, tail = map(clean, parts[::2])
    require("Body Corporate Fee" in intro and "fails to nominate" in middle and "speeding offences" in middle
            and not gap and "Novice drivers" in novice and "** The penalty" in tail)
    dates = re.findall(r"Effective (1 July [0-9]{4}):", intro + " " + novice)
    require(len(dates) == 2 and dates[0] == dates[1])
    date = datetime.strptime(dates[0], "%d %B %Y").date()
    require(date.year == today.year - (today.month < 7))
    levy = intro.split(dates[0] + ":")[-1].split("Body Corporate Fee")[0].strip()
    require("Victims of Crime levy" in levy and "Victims of Crime levy" in novice)
    notes = dict(levy=levy, corporate_and_speeding=middle, novice=novice, novice_conditions=tail)
    rows, skipped = [], []
    for section, table in zip(HEADERS, parts[1::2]):
        require(not withdrawn(re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S)))
        group = list(entries(section, table, notes, skipped))
        if section == "speeding":
            for band in BANDS:
                same = [r for r in group if r["offence"].split(" (")[0] == band]
                if len(same) != 1:
                    if any(item.startswith(f"speeding: {band}") for item in skipped):
                        continue
                    skipped.append(f"speeding: missing or duplicate {band}")
                else:
                    rows.extend(same)
            skipped.extend("unexpected band: " + r["offence"] for r in group if r["offence"].split(" (")[0] not in BANDS)
        else:
            counts = Counter(r["offence"] for r in group)
            rows.extend(r for r in group if counts[r["offence"]] == 1)
            skipped.extend(f"{section}: duplicate {name}" for name, count in counts.items() if count > 1)
    require(rows and "trucks_and_buses" in notes)
    return date.isoformat(), notes, rows, skipped


def lookup(args):
    query = plain(args.search)
    if not query and args.search is not None:
        raise Invalid("enter an offence or legislation reference")
    zone = ZoneInfo("Australia/Adelaide")
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True)
    date, notes, rows, skipped = parse(page, datetime.now(zone).date())
    selected = [r for r in rows if args.section in ("all", r["section"])
                and any(query in plain((r[k] or "")) for k in ("category", "offence", "legislation"))]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
    meta.update(total_parsed=len(rows), returned=len(selected), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, notes=notes, paging_complete=True, warning=WARNING, currency="AUD",
                match="matched" if selected else ("unknown" if skipped else "no match"))
    if not selected:
        message = "No match in the readable rows, and some rows could not be read" if skipped else "No listed offence matches"
        return error_envelope(6 if skipped else 2, message + ". Whether a penalty applies is unknown.", meta)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| effective", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(WARNING)
    for note in m["notes"].values():
        print(note)
    print(m["returned"], "of", m["total_parsed"], "rows", m["match"])
    if m["partial"]:
        print("Partial schedule. Skipped", m["skipped_count"], "|", " | ".join(m["skipped"]))
    for r in data["results"]:
        amount = "court imposed" if r["court_imposed"] else f"AUD {r['expiation_fee_aud']}"
        if r["road_train_fee_aud"] is not None:
            amount += f" | road trains AUD {r['road_train_fee_aud']}"
        print(r["section"], r["category"] or "", r["offence"], r["legislation"], amount,
              "points " + (r["demerit_points"] or "unspecified"), sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=["all", *HEADERS])
    parser.add_argument("--search")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Provide IANA time zone data for Australia/Adelaide to verify July dates",
                              provenance(URL, OWNER, licence=LICENCE))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify penalty tables or July dates"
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
