#!/usr/bin/env python3
"""Read the public Ngawha Springs admission and session tables."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.ngawha.nz/booking-info.html"
OWNER = "Ngā Waiariki Ngawha Springs"
GROUPS = {
    "general": "GENERAL ADMISSION PRICING",
    "northland": "NORTHLAND RESIDENTS CONCESSION PRICING",
    "local": "LOCAL RESIDENTS CONCESSION PRICING",
    "uri": "NGĀ URI O PARAHIRAHI CONCESSION PRICING",
}
CLOCK = r"(?:0?[1-9]|1[012])\.[0-5]\d[ap]m"
NOTE = ("Undated weekly schedule. Holiday hours, availability and eligibility unknown. "
        "Check boundary maps on the source page. No Ngā Puna session times inferred.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\u200b", "").split())


def pairs(table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete price or session table")
    result = []
    for row in rows:
        cells = re.findall(r'<td class="cell">(.*?)</td>', row, re.S)
        if len(cells) != 2 or row.count("<td") != 2 or "�" in row:
            result.append(("", ""))
        else:
            result.append(tuple(map(text, cells)))
    return result


def clock(value):
    return datetime.strptime(value, "%I.%M%p")


def schedule(prefix, table, skipped):
    hours, length = re.findall(r'<div class="paragraph"[^>]*>(.*?)</div>', prefix, re.S)
    lines = list(filter(None, map(text, re.split(r"<br\s*/?>", hours))))
    if ("�" in prefix or len(lines) != 7 or lines[0] not in ("Open", "We are open 7 days per week")
            or lines[1] != "Ngā Puna" or lines[4] != "Ngā Waiariki"
            or not text(length).startswith("Each session is approximately")):
        raise ValueError("Cannot verify opening hours")
    sites = []
    for i in [1, 4]:
        if not re.fullmatch(rf"{CLOCK} - {CLOCK}", lines[i+2]):
            raise ValueError("Unrecognised weekly hours")
        opening, closing = lines[i+2].split(" - ")
        if clock(opening) >= clock(closing):
            raise ValueError("Inconsistent weekly hours")
        sites.append(dict(site=lines[i], days=lines[i+1], hours=lines[i+2]))
    title, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", prefix, re.S)
    if text(title) != "Ngā Waiariki Sessions " + sites[1]["days"]:
        raise ValueError("Session heading disagrees with hours")
    slots = pairs(table)
    sessions, numbers = [], []
    opening, closing = sites[1]["hours"].split(" - ")
    expected = 1
    for position, (label, times) in enumerate(slots, 1):
        match = re.fullmatch(r"Session ([1-9]\d?)", label)
        number = int(match[1]) if match else expected
        if number < expected:
            raise ValueError("Repeated or out-of-order session number")
        skipped.extend(f"Ngā Waiariki Session {n}" for n in range(expected, number))
        expected = number + 1
        if (not match or not re.fullmatch(rf"{CLOCK} to {CLOCK}", times)
                or number == 1 and not times.startswith(opening + " ")
                or position == len(slots) and not times.endswith(" " + closing)):
            skipped.append(f"Ngā Waiariki Session {number}")
            continue
        sessions.append(times)
        numbers.append(number)
    clocks = [clock(t) for slot in sessions for t in slot.split(" to ")]
    if (not sessions or clocks[0] < clock(opening) or clocks[-1] > clock(closing)
            or any(a >= b for a, b in zip(clocks, clocks[1:]))):
        raise ValueError("Inconsistent Ngā Waiariki sessions")
    sites[1].update(sessions=sessions, session_numbers=numbers)
    return dict(weekly_hours=sites, session_note=text(length))


def prices(key, table, skipped):
    entries = pairs(table)
    conditions = None
    if key != "general":
        label, conditions = entries.pop()
        if label != "Concession Eligibility" or ("register" if key == "uri" else "proof of address") not in conditions:
            skipped.append(f"{key} group (concession requirements)")
            return None
    labels = ["Matua", "Kaumatua/Kuia", "Tamariki", "Preschool"]
    if key in ("general", "northland"):
        labels.append("Whānau")
    labels.extend(["Spectators", "Ngā Puna"])
    rows = []
    for expected in labels:
        matches = [(label, value) for label, value in entries
                   if (plain(label) + " ").startswith(plain(expected) + " ")]
        if len(matches) != 1:
            skipped.append(f"{key} {expected}")
            continue
        label, amount = matches[0]
        if (not re.fullmatch(r"Free|\$\d+\.\d{2}(?: \(additional tamariki \$\d+(?:\.\d{2})?\))?", amount)
                or expected == "Kaumatua/Kuia" and "card must be presented" not in label
                or expected == "Whānau" and ("additional tamariki" not in amount or "2 matua + 2 tamariki" not in label)):
            skipped.append(f"{key} {expected}")
            continue
        rows.append(dict(label=label, price=amount))
    if len(entries) > len(labels):
        raise ValueError("Unexpected additional admission rows")
    if not rows:
        return None
    return dict(group=key, heading=GROUPS[key], conditions=conditions, prices=rows)


def boundary_maps(intro):
    maps = {}
    sections = re.split(r'<div class="paragraph"[^>]*>', intro)
    for section in sections[1:]:
        heading, _, body = section.partition("</div>")
        for group in ("northland", "local"):
            if plain(text(heading)) != group + " residents boundary map":
                continue
            image = re.search(r'<img src="(/uploads/[\w/-]+\.(?:jpe?g|png))"', body)
            if image:
                maps[group] = "https://www.ngawha.nz" + image[1]
    return maps


def parse(page):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if ("</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)""", page, re.I)
            or "<title>BOOKING INFO - Nga Waiariki Ngawha Springs</title>" not in page):
        raise ValueError("Incomplete or unexpected booking information")
    body = page.split("YOUR CART</h2>")[1]
    chunks = body.split('<table class="simple-table style-basic">')
    if len(chunks) != 2 + len(GROUPS):
        raise ValueError("Changed schedule or admission groups")
    slots, intro = chunks[1].split("</table>", 1)
    rows, skipped = [], []
    details = schedule(chunks[0], slots, skipped)
    for key, part in zip(GROUPS, chunks[2:], strict=True):
        headings = re.findall(r'<div class="paragraph"[^>]*>(.*?)</div>', intro, re.S)
        if [plain(text(h)) for h in headings] != [plain(GROUPS[key])]:
            raise ValueError("Missing admission heading")
        table, intro = part.split("</table>", 1)
        group = prices(key, table, skipped)
        if group:
            rows.append(group)
    details.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    maps = boundary_maps(intro)
    for group in rows:
        if group["group"] in maps:
            group["boundary_map_url"] = maps[group["group"]]
    proof = re.findall(r'<div class="paragraph"[^>]*>(.*?)</div>', intro, re.S)[0]
    if ("�" in proof or "Acceptable Proof of Address:" not in text(proof) or "Unacceptable Proof of Address:" not in text(proof)
            or "within 12 months" not in text(proof) or "Boundary Map" not in text(intro)):
        raise ValueError("Cannot verify proof-of-address information")
    details["concession_notes"] = text(re.sub(r"</li>", " • ", proof)).rstrip(" •")
    return rows, details


def group_name(value):
    name = plain(value)
    for key, heading in GROUPS.items():
        full = plain(heading)
        if name in (key, full, full.removesuffix(" pricing").removesuffix(" concession")):
            return key
    return name


def run(argv):
    meta = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", type=group_name, choices=GROUPS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.ngawha.nz"}, timeout=12,
                                            max_bytes=800_000, expect_json=False)
        if final != URL:
            raise ValueError("Redirected booking page")
        page = raw.decode("utf-8")
        rows, details = parse(page)
        selected = [r for r in rows if not args.group or r["group"] == args.group]
        if not selected:
            raise ValueError("Missing price group")
        meta = provenance(URL, OWNER)
        meta.update(**details, total=len(GROUPS), returned=len(selected), paging_complete=True,
                    currency="NZD", timezone="Pacific/Auckland", update_date="unknown", warning=NOTE)
        if meta["partial"]:
            meta["warning"] += f" Skipped {meta['skipped_count']}: " + ", ".join(meta["skipped"])
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify Springs tables: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(f'{m["returned"]} of {m["total"]} price groups on one page | NZD | Pacific/Auckland')
        print(m["warning"])
        for site in m["weekly_hours"]:
            print(site["site"], site["days"], site["hours"])
            if "sessions" in site:
                print("Sessions", ", ".join(f"{n}. {time}" for n, time in
                                            zip(site["session_numbers"], site["sessions"])))
        print(m["session_note"])
        for row in data["results"]:
            print(row["heading"])
            for item in row["prices"]:
                print(item["label"], item["price"], sep=" | ")
            if row["conditions"]:
                print(row["conditions"])
            if "boundary_map_url" in row:
                print("Boundary map", row["boundary_map_url"])
        print(m["concession_notes"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
