#!/usr/bin/env python3
"""State highway sections in NZTA's indicative three-year resurfacing and pavement renewal programme."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.answer().
from __future__ import annotations

import re

import arcgis
from arcgis import Layer, Parser, Record

SOURCE_URL = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/ForwardWorks_ProgrammeDetails_view/FeatureServer/0"
PUBLISHER = "NZ Transport Agency Waka Kotahi"
LICENCE = ("Published by NZTA without warranty. Copying and onward use must say when the data was acquired and that it may now be "
           "out of date.")
WORKS = Layer("renewals", "NZTA forward works programme", SOURCE_URL, PUBLISHER, LICENCE, "line",
              ("SH", "RS", "locFrom", "locTo", "lane", "treatmentCategory", "financialYear"),
              ("networkName", "sectionID", "laneLength", "dateLoaded"), stale_after_days=75)
NOTE = ("Indicative programme by financial year, 1 July to 30 June. It gives no construction dates and no closures, "
        "and work can move or be dropped.")


def long_year(value: str) -> str:
    return re.sub(r"^(\d\d/\d\d)$", r"20\1", value)


def short_year(value: str) -> str:
    return re.sub(r"(?<!\d)20(?=\d\d(?!\d))", "", value.replace("-", "/").replace("\u2013", "/")).strip()


def section(record: Record) -> dict:
    return {"highway": record.need("SH"), "financial_year": long_year(record.need("financialYear")),
            "treatment": record.need("treatmentCategory"), "reference_station": record.text("RS"),
            "from_m": record.number("locFrom"), "to_m": record.number("locTo"), "lane": record.text("lane"),
            "total_lane_length_m": record.number("laneLength"), "network": record.text("networkName"),
            "section_id": record.number("sectionID"), "loaded": record.date("dateLoaded"), "map_box": record.box(),
            "source_id": record.oid}


def highways(given: str) -> list[str]:
    match = re.fullmatch(r"(?:STATE HIGHWAY|SH)?\s*0*([1-9]\d?)\s*([A-Z]?)", given.strip().upper())
    if not match:
        raise arcgis.InputError(f"unknown highway {given!r}. Use a state highway number such as 35, 1N or 29A")
    return ["1N", "1S"] if match.groups() == ("1", "") else ["".join(match.groups())]


def lookup(args) -> arcgis.Reply:
    if not (args.highway or args.network or args.near or args.bbox):
        raise arcgis.InputError("give --highway, --network, --near or --bbox")
    info = arcgis.describe(WORKS)
    clauses, notes, extra = [], [], {}
    listed = arcgis.distinct(WORKS, "financialYear")[0]
    extra["years_in_programme"] = [long_year(str(y)) for y in listed]
    if args.highway:
        extra["highways"] = highways(args.highway)
        clauses.append(f"SH IN ({','.join(map(arcgis.quote, extra['highways']))})")
    if args.network:
        extra["network"] = arcgis.one_of("network", args.network, arcgis.distinct(WORKS, "networkName")[0])
        clauses.append(f"networkName = {arcgis.quote(extra['network'])}")
    if args.year is not None:
        year = short_year(args.year)
        if not any(year in (short_year(str(y)), short_year(str(y)).split("/")[0]) for y in listed):
            raise arcgis.InputError(f"unknown year {args.year!r}. The source lists: {', '.join(extra['years_in_programme'])}")
        clauses.append(f"financialYear = {arcgis.quote(arcgis.one_of('year', args.year, listed, lambda v: short_year(str(v))))}")
    if args.treatment:
        kind = arcgis.one_of("treatment", args.treatment, arcgis.distinct(WORKS, "treatmentCategory")[0])
        clauses.append(f"treatmentCategory = {arcgis.quote(kind)}")
    order = "financialYear,SH,sectionID,locFrom" if "sectionID" in info.fields else "financialYear,SH,locFrom"  # along the road
    found = arcgis.select(info, section, where=" AND ".join(clauses) or "1=1", spatial=arcgis.area_of(args), order=order,
                          limit=args.limit, offset=args.offset,
                          geojson=args.format == "geojson", box=True)
    if not found.total:
        notes.append("The programme lists no section for this question. That does not rule out other work, such as pothole repairs.")
        if args.highway and not arcgis.count(WORKS, f"SH IN ({','.join(map(arcgis.quote, extra['highways']))})", {}):
            notes.append(f"SH{args.highway.upper().removeprefix('SH').strip()} is not in the programme at all. Check the highway number.")
    return arcgis.answer(found, [*notes, NOTE], **extra)


def show(row: dict) -> str:
    station = f"RS {row['reference_station']}" if row["reference_station"] else "reference station not stated"
    return (f"{row['financial_year']} | SH{row['highway']} | {row['treatment']} | {station}, {row['from_m']} to {row['to_m']} m | "
            f"lane {row['lane'] or 'not stated'} | {row['network'] or 'network not stated'} | {arcgis.show_box(row['map_box'])}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--highway", help="state highway number, for example 35, 1N or 29A. 1 means both 1N and 1S")
    parser.add_argument("--network", help="NZTA maintenance network, for example Tairawhiti")
    parser.add_argument("--year", help="financial year, for example 2027/28")
    parser.add_argument("--treatment", help="Chipseal, Asphalt or Pavement Rehabilitation")
    arcgis.add_area(parser, 2000)
    arcgis.add_paging(parser)
    arcgis.add_output(parser)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
