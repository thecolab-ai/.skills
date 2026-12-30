#!/usr/bin/env python3
"""Read the two monthly Combined Drought Indicator columns from NSW's State Seasonal Update."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.dpird.nsw.gov.au"
ROOT = f"https://{HOST}/climate_applications/state-seasonal-update/"
URL = ROOT + "monthly-indicators/seasonal-conditions-and-drought-assessment/combined-drought-indicator-cdi"
OWNER = "NSW Department of Primary Industries and Regional Development"
LICENCE = "© State of New South Wales. CC BY 4.0 with exclusions. For current information go to www.nsw.gov.au."
REGIONS = ("nsw", "central-tablelands", "central-west", "greater-sydney", "hunter", "murray", "north-coast",
           "northern-tablelands", "north-west", "riverina", "south-east", "western")
NOTICE = ("State Seasonal Update table only. Daily chart downloads may differ. "
          "Area percentages can lag local conditions and do not describe individual farms.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def slug(name):
    return "-".join(plain(name).split())


def region_slug(name):
    key = slug(name)
    if key in {"new-south-wales", "statewide"}:
        return "nsw"
    return re.sub(r"-(?:lls|local-land-services)(?:-region)?$", "", key)


def period(label):
    if re.fullmatch(r"[a-zA-Z]+ \d{4}", label):
        return datetime.strptime(label, "%B %Y").date(), False
    day = datetime.strptime(label, "%d %B %Y").date()
    if (day + timedelta(days=1)).day != 1:
        raise ValueError("Unexpected date within month")
    return day, True


def struck(node):
    return node.tag.lower() in {"del", "strike", "s"} or "line-through" in node.get("style", "").lower()


def cell_text(cell):
    if any(struck(node) for node in cell.iter()):
        return ""
    return " ".join(html.unescape("".join(cell.itertext())).split())


def parse(page, region, today):
    titles = [" ".join(re.sub("<[^>]+>", "", s).split()) for s in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
    issue = re.findall(r"<h5>([^<]+)</h5>", page)
    expected = "nsw-combined-drought-indicator-(nsw-cdi)" if region == "nsw" else region + "-local-land-services"
    if not titles or slug(titles[0]) != expected or len(issue) != 1 or "</html>" not in page:
        raise ValueError("Missing or unexpected region, issue month or incomplete page")
    month = datetime.strptime(issue[0], "%B %Y").date()
    if month > today or month.strftime("%Y-%m") == today.strftime("%Y-%m"):
        raise ValueError("Future or unfinished reporting month")
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    if len(tables) != 1:
        raise ValueError("Expected one monthly CDI table")
    table = ET.fromstring(tables[0].replace("&nbsp;", " "))
    if [node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1:
        raise ValueError("Unexpected table structure")
    heading = table[0][0]
    if (heading.tag != "tr" or [cell.tag for cell in heading] != ["th"] * 3
            or any(struck(node) for node in (table, *table, heading))):
        raise ValueError("Changed CDI columns")
    header, before, current = [cell_text(cell) for cell in heading]
    warnings = []
    if (today - month).days > 92:
        warnings.append("Reporting month began over 92 days ago. Conditions may have changed.")
    if plain(header) == "non drought" and region == "north-coast":
        warnings.append("First column heading reads Non-Drought. Individual row labels retained.")
    elif plain(header) not in ("cdi category", "nsw cdi category"):
        raise ValueError("Changed category header")
    dates = []
    for label, target in [(before, month - timedelta(days=1)), (current, month)]:
        day, precise = period(label)
        if day.replace(day=1) != target.replace(day=1):
            raise ValueError("Table dates disagree with issue month")
        dates.append(day.isoformat() if precise else day.strftime("%Y-%m"))
    expected_rows = {"Non-Drought", "Drought", "Intense Drought"}
    if region == "nsw":
        expected_rows.update(["Recovering", "Drought Affected"])
    else:
        expected_rows.update(["Recovery", "Drought Affected - Weakening", "Drought Affected - Intensifying"])
    categories = {plain(name): name for name in expected_rows}
    labels = [cell_text(row[0]) if len(row) else "" for row in table[1]]
    counts = Counter(map(plain, labels))
    rows, skipped = [], []
    for index, (row, name) in enumerate(zip(table[1], labels), 1):
        key = plain(name)
        if (row.tag != "tr" or struck(row) or [cell.tag for cell in row] != ["td"] * 3
                or key not in categories or counts[key] != 1):
            skipped.append(f"row {index} ({name or 'unlabelled'})")
            continue
        rows.append([name, cell_text(row[1]), cell_text(row[2])])
    if len(rows) <= len(categories) // 2 or len(rows) <= len(skipped):
        raise ValueError("Cannot verify monthly drought categories")
    if skipped:
        warnings.append(f"Skipped {len(skipped)} rows: " + ", ".join(skipped))
    missing = sorted(categories[key] for key in categories.keys() - counts.keys())
    if missing:
        warnings.append("Missing categories: " + ", ".join(missing))
    results = [{"category": r[0]} for r in rows]
    partial = bool(skipped or missing)
    for i, key in enumerate(("previous_pct", "current_pct"), 1):
        total = Decimal(0)
        complete = not (skipped or missing)
        for record, cells in zip(results, rows):
            value = cells[i]
            if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?%", value) or Decimal(value[:-1]) > 100:
                record[key] = None
                warnings.append(f"{dates[i - 1]} {cells[0]} percentage unknown")
                partial, complete = True, False
            else:
                record[key] = float(value[:-1])
                total += Decimal(value[:-1])
        if complete and abs(total - 100) > Decimal("0.05") * len(rows):
            warnings.append(f"{dates[i - 1]} source percentages sum to {total}%. Figures unchanged.")
            partial = True
    if not any(r["current_pct"] is not None for r in results):
        raise ValueError("No current percentages")
    return results, dict(region=region, heading=titles[0], issue=issue[0], previous_date=dates[0],
                         current_date=dates[1], previous_label=before, current_label=current,
                         category_header=header, partial=partial, warnings=warnings,
                         skipped_count=len(skipped), skipped=skipped)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=region_slug, choices=REGIONS, default="nsw")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.region != "nsw":
            url = ROOT + f"monthly-regional-breakdown/{args.region}-lls-region"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=25, max_bytes=4_000_000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirected away from the requested page")
        page = raw.decode("utf-8", "replace")
        results, info = parse(page, args.region, datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=info["current_date"])
        meta.update(**info, total=len(results), paging_complete=True, notice=NOTICE)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify NSW monthly drought table: {exc}", provenance(url, OWNER))


def percent(value):
    return "unknown" if value is None else f"{value}%"


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(meta["heading"], "—", meta["total"], "categories (one table)", NOTICE)
        if meta["partial"]:
            print("Partial or inconsistent table.")
        for warning in meta["warnings"]:
            print(warning)
        print("Category |", meta["previous_label"], "|", meta["current_label"])
        for row in data["results"]:
            print(row["category"], "|", percent(row["previous_pct"]), "|", percent(row["current_pct"]))
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
