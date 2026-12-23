#!/usr/bin/env python3
"""Read Northport's public All Harbour Vessels shipping tables."""
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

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


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S)
    if (page.count("</html>") != 1 or elements("title", page) != ["All Harbour Vessels | Northport"]
            or re.search(r'rel="next"|href="[^"]*[?&]page=|data-side-pagination="server"|data-url=', page)):
        raise ValueError("Incomplete, paged or unexpected source")
    tables = elements("table", page)
    calls = []
    for expected, table in zip(SECTIONS.values(), tables, strict=True):
        caption, = elements("caption", table)
        header, = elements("thead", table)
        body, = elements("tbody", table)
        if text(caption) != expected or [text(c) for c in elements("th", header)] != HEADINGS:
            raise ValueError("Changed schedule columns")
        rows = elements("tr", body)
        if not rows:
            raise ValueError("Empty schedule section")
        for row in rows:
            cells = elements("td", row)
            if len(cells) != len(HEADINGS) or any(text(c) for c in cells[:2]):
                raise ValueError("Unexpected row layout")
            name = text(cells[2])
            eta, pilot, etd = map(timestamp, cells[3:6])
            if not name or not eta or not etd or etd < eta:
                raise ValueError("Missing or inconsistent ship or dates")
            berth, agent, stevedores, cargo, previous, following = [text(c) or None for c in cells[6:]]
            calls.append(dict(section=expected, vessel=name, eta=eta, pilot_on_board=pilot, etd=etd,
                              berth=berth, agent=agent, stevedores=stevedores, cargo=cargo,
                              last_port=previous, next_port=following))
    if len({(r["vessel"], r["eta"]) for r in calls}) != len(calls):
        raise ValueError("Repeated port call")
    if max(r["etd"][:10] for r in calls) < today.isoformat():
        raise ValueError("Schedule has expired")
    return calls


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--vessel", help="part of a ship name")
    parser.add_argument("--eta-date", help="printed arrival date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Northport Ltd", licence="Reuse licence unknown")

    try:
        args = parser.parse_args(argv)
        vessel = (args.vessel or "").strip().casefold()
        if args.vessel is not None and not vessel:
            raise InputError("Supply part of a ship name")
        if args.eta_date is not None:
            try:
                if date.fromisoformat(args.eta_date).isoformat() != args.eta_date:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid printed arrival date YYYY-MM-DD") from None
        page = nzfetch.fetch_text(URL, allowed_hosts={"northport.co.nz"}, timeout=15, max_bytes=2_000_000)
        today = datetime.now(timezone.utc).date()
        calls = parse(page, today)
        selected = [r for r in calls if (not args.section or r["section"] == SECTIONS[args.section])
                    and vessel in r["vessel"].casefold()
                    and (not args.eta_date or r["eta"][:10] == args.eta_date)]
        if not selected:
            raise InputError("No matching call in the two published tables. Other movements unknown.")
        warnings = [TIME_NOTE, "No update timestamp. Section labels and times do not confirm actual ship movements."]
        if any(r["etd"][:10] < (today - timedelta(days=1)).isoformat() for r in selected):
            warnings.append("Past departure dates in this listing. The schedule may be stale.")
        info = dict(meta(), total=len(selected), listed=len(calls), paging_complete=True,
                    latest_data=max(r["etd"][:10] for r in calls), timezone=None, warnings=warnings)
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
        print("{total} of {listed} calls | last listed ETD date {latest_data}".format(**info))
        for warning in info["warnings"]:
            print(warning)
        for row in data["results"]:
            print(("{section} | {vessel} | ETA {eta} | POB {pilot_on_board} | ETD {etd} | {berth}\n"
                   "{last_port} to {next_port} | {cargo} | Agent {agent} | Stevedores {stevedores}").format(
                       **{k: v or "unknown" for k, v in row.items()}))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
