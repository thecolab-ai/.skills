#!/usr/bin/env python3
"""Read Sea Swift's published Queensland and NT voyage tables."""
import argparse
import unicodedata
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)
WITHDRAWN = re.compile(r"<(?:del|s|strike)\b|\shidden\b|line-through|display\s*:\s*none|"
                       r"visibility\s*:\s*hidden", re.I)

OWNER = "Sea Swift"
BASE = "https://www.seaswift.com.au/schedules/"
ZONES = {"qld": "Australia/Brisbane", "nt": "Australia/Darwin"}
DEPOTS = {"qld": "Cairns Depot - Receivals & Collection Information", "nt": "Darwin Depot"}
NOTICE = ("Voyage tables only. Dates may be incomplete, inconsistent or past. Year unknown where omitted. "
          "Page modification time does not establish voyage freshness. Current operation and collection unknown.")
LICENCE = "© Sea Swift. All rights reserved."


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.seaswift.com.au"}, timeout=15, max_bytes=950_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def group_row(cells):
    return (cells and cells[0] and not any(cells[1:])
            and any(word in cells[0] for word in ("Island", "Fortnightly", "Mabuiag", "Badu/")))


def grid(table):
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if (not lines or (len(lines) == 1 and not re.search(r"<tbody>\s*</tbody>", table))
            or len(lines) != table.count("<tr") or len(lines) != table.count("</tr>")
            or "rowspan" in table or "colspan" in table
            or WITHDRAWN.search(re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S))):
        raise ValueError("Incomplete or merged voyage rows")
    result = []
    for i, line in enumerate(lines):
        cells = re.findall(r'<t[dh] class="column-(\d+)">(.*?)</t[dh]>', line, re.S)
        values = [text(x) for _, x in cells]
        if (WITHDRAWN.search(line) or len(cells) != line.count("<td") + line.count("<th")
                or len(cells) != line.count("</td>") + line.count("</th>")
                or [int(n) for n, _ in cells] != list(range(1, len(cells) + 1))):
            if not i:
                raise ValueError("Changed column layout")
            # A damaged subheading could put later voyages in the wrong group.
            # The first cell itself may have lost its column class.
            raw = [text(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", line, re.S)]
            if not any(raw[1:]):
                raise ValueError("Unverified voyage group")
            result.append(values[:1] if cells and cells[0][0] == "1" else [])
        elif values and values[0] and not any(values[1:]) and not group_row(values):
            raise ValueError("Unknown voyage group")
        else:
            result.append(values)
    return result


def voyage_table(table):
    headings, *rows = grid(table)
    labels = [x for x in headings if x]
    if (len(labels) not in (5, 6) or headings[:len(labels)] != labels
            or labels[0] != "VOYAGE #" or labels[3:5] != ["DEPARTURE DATE", "PLANNED ARRIVAL"]
            or (len(labels) == 6 and labels[5] != "UPDATED ARRIVAL")
            or not re.fullmatch(r"(?:GENERAL|GEMCO) CARGO (?:& )?DG (?:RECEIVAL|RECEIVE BY)", labels[1])
            or labels[2] not in ("FREEZER CHILLER RECEIVAL", "FREEZER CHILLER RECEIVE BY")):
        raise ValueError("Unrecognised voyage headings")
    entries, skipped, group = [], [], None
    pending_group = False
    for i, cells in enumerate(rows, 1):
        name = f"row {i} / {cells[0]}" if cells and cells[0] else f"row {i}"
        if group_row(cells):
            if len(cells) != len(headings) or "\ufffd" in cells[0]:
                raise ValueError("Unverified voyage group")
            if pending_group:
                skipped.append("empty group / " + group)
            group, pending_group = cells[0], True
            continue
        pending_group = False
        if len(cells) != len(headings) or not all(cells[:5]) or any("\ufffd" in c for c in cells):
            skipped.append(name)
            continue
        entries.append(dict(group=group, voyage_label=cells[0], cargo=cells[1], freezer_chiller=cells[2],
                            departure=cells[3], planned_arrival=cells[4],
                            updated_arrival=(cells[5] or None) if len(labels) == 6 else None,
                            unlabelled_values=[x for x in cells[len(labels):] if x]))
    if pending_group:
        skipped.append("empty group / " + group)
    return labels, entries, skipped


def depot_info(section, region):
    """Keep the original two header rows together above each Cairns grid."""
    # Inactive tabs are collapsed until selected. Check the content inside.
    section = re.sub(r'^\s*<div\b[^>]*\brole="tabpanel"[^>]*>', "", section)
    if WITHDRAWN.search(section):
        raise ValueError("Withdrawn depot information")
    if region == "nt":
        note = text(section)
        if "Freight Collection:" not in note or "Mon to Fri" not in note or "<table" in section:
            raise ValueError("Unverified Darwin collection note")
        return note, [], []
    parts = re.split(r"<table\b[^>]*>(.*?)</table>", section, flags=re.S)
    if len(parts) != 9 or section.count("<table") != 4:
        raise ValueError("Unverified Cairns depot tables")
    tables, skipped = [], []
    heading = ""
    for prefix, table in zip(parts[::2], parts[1::2]):
        heading = text(prefix) or heading
        lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if len(lines) < 3 or len(lines) != table.count("<tr"):
            raise ValueError("Incomplete Cairns depot table")
        cells = [[text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)] for line in lines]
        main, hours, *rows = cells
        if (not heading or len(main) not in (2, 3) or main[0] != "Destination"
                or (len(main) == 3 and "collection" not in main[1].casefold())
                or "Freight Receiving" not in main[-1] or len(hours) != 3
                or any("\ufffd" in c for c in main + hours)
                or not all(c.startswith(k) for c, k in zip(hours, ("Freezer", "Chiller", "Dry")))):
            raise ValueError("Unknown Cairns depot headings")
        entries, group = [], None
        for i, row in enumerate(rows, 1):
            if len(row) == 1:
                if "\ufffd" in row[0] or not row[0].startswith("Freight is trans-shipped"):
                    raise ValueError("Unverified trans-shipment group")
                group = row[0]
                continue
            separate = len(row) == 2 and "separately" in row[1]
            if (not separate and len(row) != len(main) + 2) or not all(row) or any("\ufffd" in c for c in row):
                skipped.append(f"{heading} row {i} / {row[0] if row else 'unknown'}")
                continue
            entries.append(dict(group=group, cells=row))
        if not entries:
            raise ValueError("No verifiable Cairns receivals")
        tables.append(dict(heading=heading, columns=main, hours=hours, rows=entries))
    return text(parts[-1]) or None, tables, skipped


def matches(row, query):
    if query in plain(row["destination"]):
        return True
    if any(query in plain(v["group"]) for v in row["voyages"]):
        return True
    # Match the explicitly listed island aliases, not incidental ports in the notes.
    grouping = re.search(r"Island grouping includes ([^.]+)\.", row["notes"] or "")
    return bool(grouping and query in plain(grouping[1]))


def parse(page, region, depot=False):
    page = visible_html(page, keep_scripts=True, prices=True, retain_hidden=r'<tr\b|\brole="tabpanel"')
    if ("</html>" not in page or NEXT_PAGE.search(page)
            or "\ufffd" in re.sub(r"<td\b[^>]*>.*?</td>", "", page, flags=re.S)):
        raise ValueError("Incomplete schedule page")
    stamp, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified > datetime.now(timezone.utc):
        raise ValueError("Invalid page timestamp")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    sections = re.split(r'<div class="elementor-tab-title elementor-tab-mobile-title"[^>]*>(.*?)</div>',
                        page, flags=re.S)
    titles = [text(x) for x in sections[1::2]]
    if (len(titles) != page.count('class="elementor-tab-title elementor-tab-desktop-title"')
            or len(set(titles)) != len(titles) or DEPOTS[region] not in titles):
        raise ValueError("Unverified destination tabs")
    results = []
    for title, section in zip(titles, sections[2::2]):
        # A separate narrow-screen copy follows the tab container.
        section = re.split(r"</div>\s*</div>\s*</div>", section, maxsplit=1)[0]
        if depot:
            if title == DEPOTS[region]:
                note, tables, skipped = depot_info(section, region)
                results.append(dict(destination=title, headings=[], voyages=[], notes=note,
                                    depot_tables=tables, skipped=skipped))
            continue
        if title == DEPOTS[region] and "VOYAGE #" not in section:
            continue
        table, = re.findall(r"<table\b.*?</table>", section, re.S)
        if not title or section.count("<table") != 1:
            raise ValueError("Missing destination or extra schedule")
        headers, entries, skipped = voyage_table(table)
        notes = text(section.replace(table, ""))
        results.append(dict(destination=title, headings=headers, voyages=entries, notes=notes or None, skipped=skipped))
    if not results:
        raise ValueError("No voyage schedules")
    return results, stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("region", choices=ZONES, type=str.lower)
    parser.add_argument("--destination", help="Destination tab, voyage group, Cairns Depot or Darwin Depot")
    parser.add_argument("--json", action="store_true")
    url, retry = BASE, None
    try:
        args = parser.parse_args(argv)
        if args.destination is not None and not plain(args.destination):
            raise InputError("Supply a nonblank destination")
        url = BASE + args.region + "/receivals/"
        page = fetch_text(url)
        query = plain(args.destination)
        depot_name = plain(DEPOTS[args.region].split(" - ")[0])
        depot = query in (depot_name.removesuffix(" depot"), depot_name, plain(DEPOTS[args.region]))
        rows, stamp = parse(page, args.region, depot)
        listed = len(rows)
        if query and not depot:
            matched = [r for r in rows if matches(r, query)]
            if not matched:
                if any(r["skipped"] or not r["voyages"] for r in rows):
                    raise ValueError("Incomplete voyage tables may hide a match")
                raise InputError("No matching voyage tab. Omit --destination to see group names.")
            rows = matched
        skipped = []
        for row in rows:
            skipped.extend(row["destination"] + " / " + name for name in row.pop("skipped"))
        blank = [r["destination"] for r in rows if not depot and not r["voyages"]]
        if len(blank) == len(rows):
            raise ValueError("No verifiable voyages for " + ", ".join(blank))
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(timezone=ZONES[args.region], listed=listed, returned=len(rows), paging_complete=True,
                    voyage_rows_returned=sum(len(r["voyages"]) for r in rows), warning=NOTICE)
        if depot:
            meta["warning"] = "Published depot information only. Current operation and collection unknown."
        meta.update(partial=bool(skipped or blank), skipped=skipped, skipped_count=len(skipped))
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unverified rows: " + "; ".join(skipped) + "."
        if blank:
            meta["warning"] += " Blank voyage tables for " + ", ".join(blank) + ". Service unknown."
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified schedule: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, meta["timezone"], f"{len(rows)} of {listed} tabs", "page modified", stamp)
            print(meta["warning"])
            for row in rows:
                print(row["destination"], row["notes"] or "")
                for table in row.get("depot_tables", []):
                    print(table["heading"])
                    print(*table["columns"], sep=" | ")
                    print(*table["hours"], sep=" | ")
                    for entry in table["rows"]:
                        print(entry["group"] or "", *entry["cells"], sep=" | ")
                for v in row["voyages"]:
                    print(v["group"] or "", v["voyage_label"], row["headings"][1], v["cargo"],
                          row["headings"][2], v["freezer_chiller"], "departure", v["departure"],
                          "planned", v["planned_arrival"], "updated", v["updated_arrival"] or "unknown", sep=" | ")
                    if v["unlabelled_values"]:
                        print("Unlabelled", *v["unlabelled_values"])
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
