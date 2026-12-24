#!/usr/bin/env python3
"""Read one Falls Creek resort lift, run or terrain park table group."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.skifalls.com.au"
URL = "https://" + HOST + "/discover-falls-creek/conditions-maps/lifts-terrain"
OWNER = "Falls Creek Ski Lift Pty Ltd"
ZONE = "Australia/Melbourne"
TABS = {"lifts": ("tab1", "Lifts", ["Status", "Lift", "Operating Hours"]),
        "parks": ("tab2", "Terrain Parks", ["Status", "Details"]),
        "runs": ("tab5", "Trails", ["Run", "Groomed", "Snowmaking", "Status"])}
NOTE = ("No update year. Freshness unknown. Report labels only, not real-time operation or safe access. "
        "Listed hours do not override the status icon.")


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


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def verify(text):
    if re.search(r"\ufffd|<(?:del|strike|s)\b|line-through|(?:display\s*:\s*none|visibility\s*:\s*hidden)|"
                 r"\shidden(?=[\s=/>])", text, re.I):
        raise ValueError("Hidden, struck out or damaged field")


def read_row(raw, columns, icons, level):
    cells = re.findall(r"<td\b[^>]*>.*?</td>", raw, re.S)
    if len(cells) != len(columns) or raw.count("<td") != len(cells) or raw.count("</td>") != len(cells):
        raise ValueError("Changed row width")
    fields = dict(zip(columns, cells))
    verify(raw.split(">", 1)[0] + ">")
    name = cells[0] if level else cells[1]
    verify(name)
    verify(fields["Status"])
    icon, = re.findall(r"""<i class=['"]([^'"]*)['"]></i>""", fields["Status"])
    if icon not in icons or clean(fields["Status"]) or not clean(name):
        raise ValueError("Unknown status or missing name")
    hours = None
    if "Operating Hours" in fields:
        verify(fields["Operating Hours"])
        hours = clean(fields["Operating Hours"]) or None
        clock = r"(?:0?[1-9]|1[0-2]):[0-5]\d[AP]M"
        if hours and not re.fullmatch(clock + " - " + clock + "|TBC|TBA", hours):
            raise ValueError("Changed operating hours format")
    return dict(name=clean(name), reported_status=icons[icon], level=level, listed_hours=hours)


def parse(page, kind, now):
    tab, title, columns = TABS[kind]
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "<!--" in page or "Lifts & Terrain | Falls Creek Ski Resort" not in page
            or not re.search(rf'<a href="#{tab}" role="tab"[^>]*>{title}</a>', page)
            or re.search(r"[?&]page=|>\s*Load more\b", page, re.I)):
        raise ValueError("Wrong, paged or truncated resort report")
    empty_page.no_next_page(page)
    block, = re.findall(rf'(<div role="tabpanel"[^>]* id="{tab}">.*?)(?=<div role="tabpanel"|</html>)', page, re.S)
    intro = block.split("<table", 1)[0]
    verify(intro)
    stamp, = re.findall(r"Last Update:\s*<span>([^<]+)</span>", intro)
    # A dummy leap year checks the format without attributing a year to the source.
    datetime.strptime("2000 " + stamp, "%Y %a %d %B, %I:%M%p")
    warnings = []
    if stamp.split(",")[0] != now.strftime("%a %d %B"):
        warnings.append("Report day label differs from the local calendar day. It may be stale.")
    if kind == "lifts":
        heading, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", intro, re.S)
        title = clean(heading)
        if "Lift" not in title:
            raise ValueError("Missing lift report heading")
    pairs = re.findall(r'<i class="([^"]+)"></i>\s*([^<]+)', intro)
    icons = {key: label.strip() for key, label in pairs}
    if (len(pairs) != len(icons) or len(set(icons.values())) != len(icons)
            or not {"Open", "Closed"} <= set(icons.values()) <= {"Open", "Closed", "Standby", "On Hold", "On-hold"}):
        raise ValueError("Unrecognised icon legend")
    groups = re.findall(r'(<h2>[^<]+</h2>\s*)?(<table\b[^>]*>)(.*?)</table>', block, re.S)
    if (not groups or len(groups) != block.count("<table") or len(groups) != block.count("</table>")
            or (kind != "runs" and len(groups) != 1)):
        raise ValueError("Unverified table count")
    rows, skipped, levels = [], [], set()
    for header, opening, table in groups:
        level = clean(header) or None
        if kind == "runs":
            if not level or level in levels:
                raise ValueError("Missing or repeated terrain level")
            levels.add(level)
        labels, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
        if [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", labels, re.S)] != columns:
            raise ValueError("Changed table columns")
        (container, body), = re.findall(r"(<tbody\b[^>]*>)(.*?)</tbody>", table, re.S)
        items = re.findall(r"<tr\b.*?</tr>", body, re.S)
        if not items or len(items) != body.count("<tr") or len(items) != body.count("</tr>"):
            raise ValueError("Missing or incomplete table rows")
        # Status icons are separate from the deliberately hidden snowmaking column.
        def name_key(raw):
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
            return clean(cells[0 if level else 1]).casefold() if len(cells) == len(columns) else None

        counts = Counter(name_key(raw) for raw in items)
        for pos, raw in enumerate(items, 1):
            try:
                verify(opening + container)
                if counts[name_key(raw)] > 1:
                    raise ValueError("Repeated name in report group")
                rows.append(read_row(raw, columns, icons, level))
            except ValueError as exc:
                skipped.append(dict(level=level, position=pos, label=clean(raw)[:120], reason=str(exc)))
    if not rows:
        raise ValueError("No readable status rows")
    if kind == "runs" and not {"Green Level", "Blue Level", "Black Level"} <= levels:
        warnings.append("Some expected terrain levels are absent.")
    return rows, dict(report=title, latest_data=stamp, timezone=ZONE, freshness="unknown",
                      total=len(rows) + len(skipped), skipped_count=len(skipped), skipped=skipped,
                      partial=bool(skipped or warnings), warnings=warnings, paging_complete=True, note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=TABS)
    parser.add_argument("--name", help="part of a lift, run or terrain park name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain((args.name or ""))
        if args.name is not None and not term:
            raise Invalid("Supply nonblank name text")
        zone = ZoneInfo(ZONE)
        source = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1500000, same_page=True)
        rows, info = parse(source, args.kind, datetime.now(zone))
        selected = [r for r in rows if term in plain(r["name"])]
        meta = provenance(URL, OWNER, licence="© " + OWNER)
        meta.update(**info, returned=len(selected))
        if not selected:
            # A stale date does not hide rows. Skipped rows and missing terrain levels do.
            unread = info["skipped"] or any("absent" in warning for warning in info["warnings"])
            return error_envelope(6 if unread else 2, "No match in readable rows.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Install system tzdata for Australia/Melbourne.", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Report unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify report. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], m.get("skipped") or "", m.get("warnings") or "",
              file=sys.stderr)
    else:
        print(m["licence"], URL, "retrieved", m["retrieved_at"])
        print(m["report"], m["latest_data"], ZONE, NOTE)
        print(m["returned"], "of", m["total"], "report rows")
        if m["partial"]:
            print("Partial.", *m["warnings"], m["skipped"])
        for row in data["results"]:
            print(row["name"], row["reported_status"], row["level"] or "", row["listed_hours"] or "", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
