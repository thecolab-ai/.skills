#!/usr/bin/env python3
"""Read the latest Tukino Skifield snow report (Mt Ruapehu, New Zealand)."""
from __future__ import annotations

import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

SOURCE = "https://tukino.frenchsta.gg/"
PAGE = "https://www.tukino.org/snow-report"
OWNER = "Tukino Mountain Clubs Association"
CONTACT = re.compile(r"\S+@\S+\.\w+|(?:\+64|\b0)[\s()-]*\d(?:[\s()-]*\d){7,9}\b")
REMOVED = "[contact details on the report page]"
AVALANCHE = re.compile(r"\bavalanche", re.I)


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def words(node, path: str) -> str | None:
    found = node.find(path) if node is not None else None
    return " ".join(html.unescape("".join(found.itertext())).split()) or None if found is not None else None


def number(node, path: str, name: str, problems: list[str]):
    """A published number, or None. A value that is not a number is named with its wording."""
    value = words(node, path)
    if value is None:
        return None
    if not re.fullmatch(r"-?\d{1,4}(?:\.\d+)?", value):
        problems.append(f"{name} (published as {value!r})")
        return None
    return float(value) if "." in value else int(value)


def prose(node, path: str, left_out: dict, road: bool = False) -> str | None:
    """Published wording less contact details and avalanche advice. Sentences changed are counted.

    Only the address or number goes, as the rest of the sentence may say the road is shut. Road wording keeps any mention of avalanches, because it may be why the road is shut.
    """
    value = words(node, path)
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+", value or ""):
        if not road and AVALANCHE.search(sentence):
            left_out["avalanche advice"] = left_out.get("avalanche advice", 0) + 1
            continue
        sentence, removed = CONTACT.subn(REMOVED, sentence)
        if removed:
            left_out["contact details"] = left_out.get("contact details", 0) + 1
        kept.append(sentence)
    return " ".join(kept) or None


def section(area, name: str, problems: list[str]):
    found = area.find(name)
    if found is None:
        problems.append(name)
    return found


def parse(markup: str, today: date) -> dict:
    if "<!DOCTYPE" in markup.upper() or "<!ENTITY" in markup.upper():
        raise SourceError(6, "source schema changed: the reply is not the expected XML report")
    try:
        # Bytes, because the reply declares its own encoding. A bare & or &nbsp; in typed text must not lose the report.
        report = ET.fromstring(re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", markup.strip()).encode("utf-8"))
    except ET.ParseError as exc:
        raise SourceError(6, f"source schema changed: the report is not complete XML ({exc})") from None
    areas = report.findall("skiarea")
    if report.tag != "report" or report.get("type") != "SingleField" or len(areas) != 1 or words(areas[0], "name") != "Tukino":
        raise SourceError(6, "source schema changed: this is not a single Tukino report")
    area = areas[0]
    problems: list[str] = []
    try:
        written = datetime.strptime(words(report, "date") or "", "%Y-%m-%d").date()
    except ValueError:
        raise SourceError(6, "source schema changed: the report has no valid date") from None
    clock = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?", words(report, "time") or "")
    if not clock:
        problems.append("report time")
    age = (today - written).days
    if age < 0:
        raise SourceError(6, "source schema changed: the report is dated in the future")
    label = words(area, "status/label")
    if not label:
        raise SourceError(6, "source schema changed: the report does not say whether the field is open")
    left_out: dict = {}
    road, snow, weather = (section(area, name, problems) for name in ("road", "snow", "weather"))
    if road is not None and not words(road, "brief"):
        problems.append("road label")
    tows, others = [], []
    listed = section(area, "facilities", problems)
    for group in listed.iter("facilitytype") if listed is not None else ():
        kind = words(group, "name")
        for item in group.findall("facility"):
            name, state = words(item, "name"), words(item, "status/label")
            if not name or not state:
                problems.append(f"facility: {name or 'no name'}")
                continue
            row = {"name": name, "label": state, "group": kind, "note": prose(item, "brief", left_out)}
            (tows if (kind or "").casefold() == "lifts" else others).append(row)
    if listed is not None and not tows:
        problems.append("rope tows")
    return {
        "field": "Tukino",
        "field_label": label,
        "reported_local": written.isoformat() + (f"T{int(clock[1]):02}:{clock[2]}" if clock else ""),
        "age_days": age,
        "opening_date": words(area, "status/openingdate"),
        "road": {"label": words(road, "brief"), "detail": prose(road, "detail", left_out, road=True)},
        "tows": tows if tows else None,
        "other_facilities": others if listed is not None else None,
        "snow": {
            "unit": "cm",
            "base_cm": number(snow, "base", "snow base", problems),
            "upper_base_cm": number(snow, "upperbase", "upper snow base", problems),
            "latest_fall_cm": number(snow, "latestfall", "latest snowfall", problems),
            "latest_fall_date": words(snow, "latestfalldate"),
            "detail": prose(snow, "detail", left_out),
        },
        "weather": {
            "summary": words(weather, "brief"), "wind": words(weather, "wind"),
            "temperature_c": number(weather, "temperature", "temperature", problems),
            "visibility": words(weather, "visibility"), "detail": prose(weather, "detail", left_out),
        },
        "information": prose(area, "information", left_out),
        "left_out": left_out,
        "skipped": problems,
        "report_page": PAGE,
    }


def fetch() -> str:
    try:
        return nzfetch.fetch_text(SOURCE, allowed_hosts={"tukino.frenchsta.gg"}, timeout=15, max_bytes=500_000,
                                  accept="application/xml,text/xml,*/*", same_page=True)
    except nzfetch.Blocked as exc:
        raise SourceError(4, str(exc), exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SourceError(6, f"source schema changed: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        raise SourceError(6, f"source schema changed: {exc}") from exc


def run(argv: list[str]) -> dict:
    meta = provenance(SOURCE, OWNER)
    try:
        cli_args.parse(build_parser(), argv)
        record = parse(fetch(), nztime.now().date())
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except SourceError as exc:
        return error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after)
    meta = provenance(SOURCE, OWNER, latest_data=record["reported_local"])
    warnings = []
    if record["age_days"] > 1:
        warnings.append(f"This report is {record['age_days']} days old. It describes conditions then, not now.")
    if record["skipped"]:
        warnings.append("Could not be read and left out or null: " + ", ".join(record["skipped"]))
    if record["left_out"]:
        warnings.append(f"Removed: {', '.join(record['left_out'])}. Read them at {PAGE}")
    meta.update(time_zone="New Zealand time as printed, offset not stated", partial=bool(record["skipped"]), warnings=warnings)
    return result_envelope([record], meta)


def shown(value) -> str:
    return "not reported" if value is None else str(value)


def print_text(data: dict) -> None:
    row, meta = data["results"][0], data["meta"]
    snow, weather = row["snow"], row["weather"]
    print(f"Tukino: {row['field_label']}")
    print(f"  Report written {row['reported_local'].replace('T', ' ')} New Zealand time ({row['age_days']} days ago)")
    if row["opening_date"]:
        print(f"  Opening date: {row['opening_date']}")
    print(f"  Access road: {shown(row['road']['label'])}. {row['road']['detail'] or ''}".rstrip())
    print("  Rope tows:" + (" not reported" if row["tows"] is None else ""))
    for item in row["tows"] or []:
        print(f"    {item['name']}: {item['label']}" + (f" ({item['note']})" if item["note"] else ""))
    for item in row["other_facilities"] or []:
        print(f"  {item['name']}: {item['label']}" + (f" ({item['note']})" if item["note"] else ""))
    print(f"  Snow (cm): base {shown(snow['base_cm'])}, upper base {shown(snow['upper_base_cm'])}, "
          f"latest fall {shown(snow['latest_fall_cm'])} on {shown(snow['latest_fall_date'])}")
    print(f"  Weather at the time: {shown(weather['summary'])}, wind {shown(weather['wind'])}, "
          f"{shown(weather['temperature_c'])} °C, visibility {shown(weather['visibility'])}")
    for extra in (snow["detail"], weather["detail"], row["information"]):
        if extra:
            print(f"  {extra}")
    for warning in meta["warnings"]:
        print("Warning:", warning)
    print(f"Source: {OWNER}, {PAGE} ({SOURCE}). Retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print_text(data)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main())
