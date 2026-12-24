#!/usr/bin/env python3
"""Read VicRoads annual light vehicle renewal amounts by vehicle group."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.vicroads.vic.gov.au"
SOURCE = f"https://{HOST}/registrations/fees-and-charges/vehicle-fees"
OWNER = "VicRoads"
LICENCE = "© VicRoads. Personal or non-commercial use only. No charging third parties."
ZONES = ["Metropolitan area (high risk zone)", "Outer metropolitan area (medium risk zone)", "Rural (low risk zone)"]
GROUPS = {
    "passenger": "Sedan, station wagon, hatch or SUV",
    "goods": "Ute (including dual cab), tray, van - up to 2 tonnes",
    "trailer": "Light trailer or caravan",
}
NOTE = ("Annual renewal guide only. Concessions may change fees. Zone depends on where the vehicle is usually "
        "kept. Effective dates unknown. Check the renewal notice for the amount due.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def prices(kind, body):
    if kind == "trailer":
        fee = re.fullmatch(r"Annual registration fee: \$([1-9][0-9]*\.[0-9]{2})", clean(body))
        if not fee:
            raise ValueError("unexpected trailer fee")
        return [dict(zone=None, annual_aud=fee[1], tac_included=False)]
    category = "passenger" if kind == "passenger" else "goods carrying"
    title = f"Annual registration fee including TAC charge for {category} vehicles:"
    cells = [clean(cell) for cell in re.findall(r"<li>(.*?)</li>", body, re.S)]
    if len(cells) != len(ZONES) or clean(body) != " ".join([title, *cells]):
        raise ValueError("incomplete or changed zone list")
    result = []
    for zone, cell in zip(ZONES, cells):
        fee = re.fullmatch(re.escape(zone) + r": \$([1-9][0-9]*\.[0-9]{2})", cell)
        if not fee:
            raise ValueError("unexpected fee or zone name")
        result.append(dict(zone=zone, annual_aud=fee[1], tac_included=True))
    return result


def parse(page, kind, now):
    visible = clean(page)
    if ("</html>" not in page or "Registration renewal fees" not in visible
            or "you only have a 12-month registration option" not in visible
            or "For light trailers or caravans, you don’t have to pay the TAC charge or motor vehicle duty" not in visible
            or "you may be able to get a discount" not in visible):
        raise ValueError("missing renewal conditions")
    sections = re.findall(r'<h3\b[^>]*>(.*?)</h3>(.*?)(?=<h3\b|</html>)', page, re.S)
    if [clean(title) for title, _ in sections] != list(GROUPS.values()):
        raise ValueError("changed vehicle groups")
    rows = {}
    for key, (_, section) in zip(GROUPS, sections):
        encoded, = [v for v in re.findall(r'data-cmp-data-layer="([^"]+)"', section)
                    if "Annual registration fee" in v]
        component, = json.loads(html.unescape(encoded)).values()
        stamp = component["repo:modifyDate"]
        modified = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if modified > now:
            raise ValueError("future-dated fee block")
        body = component["xdm:text"]
        if not clean(section).startswith(clean(body)) or clean(section).count("Annual registration fee") != 1:
            raise ValueError("visible and embedded fees disagree")
        rows[key] = (stamp, prices(key, body))
    return rows[kind]


def lookup(kind):
    page = nzfetch.fetch_text(SOURCE, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    now = datetime.now(timezone.utc)
    stamp, rows = parse(page, kind, now)
    meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=stamp)
    meta.update(vehicle=GROUPS[kind], period_months=12, total=len(rows), paging_complete=True,
                warning=NOTE, effective_date=None)
    if (now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).days > 400:
        meta["warning"] += " Stale fee block. Current charges unknown."
    return result_envelope(rows, meta)


def display(result):
    meta = result["meta"]
    print(meta["vehicle"], "| all", meta["total"], "rows |", meta["warning"])
    for row in result["results"]:
        print(row["zone"] or "No zone split", "| AUD", row["annual_aud"],
              "| TAC included" if row["tac_included"] else "| no TAC charge")
    print(LICENCE)
    print("Fee block edited", meta["latest_data"], "| retrieved", meta["retrieved_at"], SOURCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("vehicle", choices=GROUPS)
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv).vehicle)
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"cannot verify VicRoads fees: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
