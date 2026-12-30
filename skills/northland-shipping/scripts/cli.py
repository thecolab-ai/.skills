#!/usr/bin/env python3
"""Read Northport's public All Harbour Vessels shipping tables."""
import argparse
from datetime import date, datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://northport.co.nz/inportpage/allshippingmovements"
HEADINGS = ["", "", "Ship Name", "ETA", "Pilot on Board (POB)", "ETD", "Berth", "Agent",
            "Stevedores", "Cargo", "Last Port", "Next Port"]
SECTIONS = {"in-port": "In Port", "expected": "Expected Shipping"}
TIME_NOTE = ("The visible table gives no time zone. Its HTML marks the same clock values with Z (UTC). "
             "Port-local interpretation is unconfirmed. Times are reproduced without conversion.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def elements(tag, body):
    parts = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", body, re.S)
    if len(parts) != len(re.findall(fr"<{tag}\b", body)) or len(parts) != body.count(f"</{tag}>"):
        raise ValueError(f"Incomplete {tag} element")
    return parts


def timestamp(cell):
    label = text(cell)
    if not label and "<time" not in cell:
        return None
    stamp, = re.findall(r'<time datetime="([^"]+)">', cell)
    printed = datetime.strptime(label, "%d/%m/%Y - %H:%M")
    if printed.strftime("%Y-%m-%dT%H:%M:00Z") != stamp:
        raise ValueError("Printed and embedded times disagree")
    return printed.isoformat(timespec="minutes")


def call(row, section):
    cells = elements("td", row)
    if len(cells) != len(HEADINGS) or any(text(c) for c in cells[:2]):
        raise ValueError("Unexpected row layout")
    name = text(cells[2])
    eta, pilot, etd = map(timestamp, cells[3:6])
    if not name or "\ufffd" in text(row) or not eta or (etd and etd < eta):
        raise ValueError("Missing or inconsistent ship or dates")
    berth, agent, stevedores, cargo, previous, following = [text(c) or None for c in cells[6:]]
    return dict(section=section, vessel=name, eta=eta, pilot_on_board=pilot, etd=etd,
                berth=berth, agent=agent, stevedores=stevedores, cargo=cargo,
                last_port=previous, next_port=following)


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S)
    if (page.count("</html>") != 1 or elements("title", page) != ["All Harbour Vessels | Northport"]
            or re.search(r"""\brel\s*=\s*['"]?next\b|href\s*=\s*['"][^'"]*[?&]page="""
                         r"""|data-side-pagination\s*=\s*['"]?server\b|data-url\s*=""", page, re.I)):
        raise ValueError("Incomplete, paged or unexpected source")
    tables = elements("table", page)
    calls, skipped = [], []
    for expected, table in zip(SECTIONS.values(), tables, strict=True):
        caption, = elements("caption", table)
        header, = elements("thead", table)
        body, = elements("tbody", table)
        if text(caption) != expected or [text(c) for c in elements("th", header)] != HEADINGS:
            raise ValueError("Changed schedule columns")
        rows = elements("tr", body)
        if not rows and body.strip():
            raise ValueError("Unreadable schedule section")
        for number, row in enumerate(rows, 1):
            try:
                calls.append(call(row, expected))
            except ValueError as exc:
                cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
                # A missing vessel cell can put the ETA in the third column.
                aligned = len(cells) >= 3 and not any(text(c) for c in cells[:2]) and "<time" not in cells[2]
                name = text(cells[2]) if aligned else None
                skipped.append(dict(section=expected, row=number, vessel=name or None, reason=str(exc)))
    if not calls:
        raise ValueError("No verifiable harbour calls")
    if len({(r["vessel"], r["eta"]) for r in calls}) != len(calls):
        raise ValueError("Repeated port call")
    return calls, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--vessel", help="part of a ship name")
    parser.add_argument("--cargo", help="part of the printed cargo description")
    parser.add_argument("--berth", help="part of the printed berth label")
    parser.add_argument("--etd-date", help="printed departure date YYYY-MM-DD")
    parser.add_argument("--eta-date", help="printed arrival date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Northport Ltd", licence="Reuse licence unknown")

    try:
        args = parser.parse_args(argv)
        filters = {}
        for key in ("vessel", "cargo", "berth"):
            value = getattr(args, key)
            if value is not None:
                filters[key] = plain(value)
                if not filters[key]:
                    raise InputError(f"Supply a non-empty {key} fragment")
        for value in (args.eta_date, args.etd_date):
            if value is None:
                continue
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid printed date YYYY-MM-DD") from None
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"northport.co.nz"}, timeout=15, max_bytes=2_000_000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirected away from the requested page")
        page = raw.decode("utf-8", "replace")
        today = datetime.now(NZ).date()
        calls, skipped = parse(page)
        selected = [r for r in calls if (not args.section or r["section"] == SECTIONS[args.section])
                    and all(value in plain(r[key]) for key, value in filters.items())
                    and (not args.eta_date or r["eta"][:10] == args.eta_date)
                    and (not args.etd_date or (r["etd"] or "")[:10] == args.etd_date)]
        blank = [name for name in SECTIONS.values()
                 if not any(r["section"] == name for r in calls + skipped)]
        info = dict(meta(), total=len(selected), listed=len(calls) + len(skipped), paging_complete=True,
                    latest_data=max((r["etd"][:10] for r in calls if r["etd"]), default=None), timezone=None,
                    partial=bool(skipped or blank), skipped_count=len(skipped), skipped=skipped)
        warnings = [TIME_NOTE, "No update timestamp. Section labels and times do not confirm actual ship movements."]
        info["warnings"] = warnings
        if skipped:
            names = [f"{r['section']} row {r['row']} ({r['vessel'] or 'unnamed'})" for r in skipped]
            warnings.append(f"Skipped {len(skipped)} calls: " + ", ".join(names))
            if not selected and any(not args.section or r["section"] == SECTIONS[args.section] for r in skipped):
                return error_envelope(6, "Match unknown. " + warnings[-1], info)
        if not selected and blank and (not args.section or SECTIONS[args.section] in blank):
            raise ValueError("Cannot verify a match with blank schedule sections: " + ", ".join(blank))
        if not selected:
            scope = SECTIONS[args.section] if args.section else "the two published tables"
            raise InputError(f"No matching call in {scope}. Other movements unknown.")
        if blank:
            warnings.append("Blank section, movements unknown: " + ", ".join(blank))
        if any(r["etd"] is None for r in selected):
            warnings.append("Some departure times are unknown.")
        if any(r["etd"] and r["etd"][:10] < (today - timedelta(days=1)).isoformat() for r in selected):
            warnings.append("Past departure dates in this listing. The schedule may be stale.")
        return result_envelope(selected, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Unable to verify Northport schedule: {exc}", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} calls | last listed ETD date".format(**info), info["latest_data"] or "unknown")
        for warning in info["warnings"]:
            print(warning)
        for row in data["results"]:
            print(("{section} | {vessel} | ETA {eta} | POB {pilot_on_board} | ETD {etd} | {berth}\n"
                   "{last_port} to {next_port} | {cargo} | Agent {agent} | Stevedores {stevedores}").format(
                       **{k: v or "unknown" for k, v in row.items()}))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
