#!/usr/bin/env python3
"""Read Whangārei dam storage and district water restriction tables."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://www.wdc.govt.nz/Services/Water-services/Water-Supply"
DAM_URL = ROOT + "/Water-supply-network"
RULE_URL = ROOT + "/Water-restrictions"
LICENCE = "© Whangarei District Council. Personal, informational and non-commercial use only."
LEVELS = ["Level 1", "Level 2", "Level 3", "Level 4"]
# Expected numbers of uses in each table, in council display order.
SECTORS = {"residential": [4, 3, 3, 2], "commercial": [2, 3, 4, 2, 2, 1, 1, 1]}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dams(page, today):
    (section, stamp), = re.findall(
        r"<h2>Current dam levels</h2>(.*?)<p><em>Last updated: ([^<]+)</em></p>", page, re.S)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future readings")
    pattern = re.compile(r'<p><strong>([^<]+)</strong></p>\s*<p>\s*'
                         r'<progress value="(\d+)" max="100"[^>]*></progress>\s*(\d+)%</p>')
    section = re.sub(r"<style\b.*?</style>", "", section, flags=re.S | re.I)
    if text(pattern.sub("", section)) or section.count("<progress") != 2:
        raise ValueError("Unexpected content in levels")
    rows = []
    for name, gauge, shown in pattern.findall(section):
        if shown != gauge or int(shown) > 100:
            raise ValueError("Inconsistent storage reading")
        rows.append(dict(dam=name, percent_full=int(shown)))
    if len(rows) != 2 or {r["dam"] for r in rows} != {"Whau Valley Dam", "Wilsons Dam"}:
        raise ValueError("Missing or repeated dam")
    warnings = []
    if (today - updated).days > 7:
        warnings.append("Potentially stale. More than a week old. Current storage unknown.")
    return rows, dict(latest_data=updated.isoformat(), unit="percent full", warnings=warnings)


def restrictions(page):
    (notice, definitions, block), = re.findall(
        r"<h2>Current water restriction level</h2>(.*?)<h2[^>]*>What do the levels mean\?</h2>"
        r"(.*?)<h2[^>]*>Restriction guidelines</h2>(.*?)<!--normalTemplateEnd-->", page, re.S)
    notice, _ = notice.split("<p>You can also check our:</p>")
    levels = re.findall(r"<h3>([^<]*)</h3>\s*<p>(.*?)</p>", definitions, re.S)
    if (not text(notice) or [key for key, _ in levels] != LEVELS or any(not text(v) for _, v in levels)
            or text(definitions) != " ".join(f"{key} {text(v)}" for key, v in levels)):
        raise ValueError("Missing restriction notice or level meanings")
    parts = re.split(r"<h3>([^<]+) restrictions</h3>", block)
    if [v.lower() for v in parts[1::2]] != list(SECTORS):
        raise ValueError("Changed restriction groups")
    rows = []
    table = re.compile(r"<h4[^>]*>([^<]+)</h4>\s*<table\b[^>]*>(.*?)</table>", re.S)
    for sector, content in zip(SECTORS, parts[2::2]):
        tables = table.findall(content)
        if text(table.sub("", content)) or len(tables) != len(SECTORS[sector]):
            raise ValueError("Unexpected or incomplete table group")
        for (activity, body), count in zip(tables, SECTORS[sector]):
            cells = [[text(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)]
                     for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)]
            if (len(cells) != count + 1 or cells[0] != ["Water use", *LEVELS]
                    or text(body) != " ".join(v for row in cells for v in row)):
                raise ValueError("Unexpected restriction headings or row count")
            for row in cells[1:]:
                if len(row) != 5 or not row[0] or set(row[1:]) - {"Yes", "No"}:
                    raise ValueError("Missing or changed rule")
                rows.append(dict(sector=sector, activity=text(activity), use=row[0],
                                 levels=dict(zip(LEVELS, row[1:]))))
    if (page.count("<table") != sum(len(counts) for counts in SECTORS.values())
            or len(rows) != len({(r["sector"], r["activity"], r["use"]) for r in rows})):
        raise ValueError("Extra tables or duplicate rows")
    return rows, dict(latest_data=None, notice=text(notice), definitions={k: text(v) for k, v in levels},
                      warnings=["Restriction notice is undated. Current applicability unknown. Check the source."])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    dam = sub.add_parser("dams", allow_abbrev=False)
    dam.add_argument("--json", action="store_true")
    rules = sub.add_parser("restrictions", allow_abbrev=False)
    rules.add_argument("--sector", choices=SECTORS)
    rules.add_argument("query", nargs="?", help="part of an activity or use")
    rules.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, "Whangarei District Council", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = DAM_URL if args.command == "dams" else RULE_URL
        query = (getattr(args, "query", None) or "").strip().casefold()
        if getattr(args, "query", None) is not None and not query:
            raise InputError("Supply a non-empty water use or activity")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.wdc.govt.nz"}, timeout=15, max_bytes=1_000_000)
        if page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next""", page):
            raise ValueError("Incomplete page")
        if args.command == "dams":
            rows, info = dams(page, datetime.now(NZ).date())
            selected = rows
        else:
            rows, info = restrictions(page)
            selected = [r for r in rows if (not args.sector or args.sector == r["sector"])
                        and (query in r["activity"].casefold() or query in r["use"].casefold())]
            if not selected:
                raise InputError("No matching activity or use in the published tables")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows),
                                              timezone="Pacific/Auckland", paging_complete=True, **info))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify council readings or restriction tables. Check the source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} rows | Pacific/Auckland | {licence}".format(**info))
        for warning in info["warnings"]:
            print(warning)
        if info["latest_data"]:
            print("Council update", info["latest_data"])
            for row in result["results"]:
                print("{dam} {percent_full}%".format(**row))
        else:
            print(info["notice"])
            for level, definition in info["definitions"].items():
                print(level, definition)
            for row in result["results"]:
                print(row["sector"], row["activity"], row["use"],
                      *(f"{k} {v}" for k, v in row["levels"].items()), sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
