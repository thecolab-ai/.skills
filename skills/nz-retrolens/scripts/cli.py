#!/usr/bin/env python3
"""Historic New Zealand aerial photographs from Retrolens."""
from __future__ import annotations

import re
from datetime import timedelta
from urllib.parse import quote

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

LAYER = "https://services1.arcgis.com/ligOmcZkuYGDjlNm/arcgis/rest/services/Retrolens_Refresh_Data/FeatureServer/1"
ITEM = "8a514bdf3ae34829a32e11792e205362"
PUBLISHER = "Retrolens (Te Uru Kahika)"
LICENCE = "Images CC BY 4.0 (Retrolens), frames marked Crown copyright. The catalogue layer states no licence"
SITE = "https://retrolens.co.nz/"
FILES = "https://files.interpret.co.nz/Retrolens/Imagery"
FIELDS = {"OBJECTID": "OID", "Survey": "String", "Run": "String", "Photo_Number": "String", "Camera": "String",
          "Scale": "Integer", "Photo_Centre_Lat": "Double", "Photo_Centre_Long": "Double", "Date": "Date",
          "Decade": "String", "Photo_Type": "String", "Format": "String", "Scanned": "String",
          "Released_Filename": "String", "COPYRIGHT": "String", "Region": "String"}
ORDER = "Date ASC,OBJECTID ASC"
DECADES = [f"{year}s" for year in range(1930, 2010, 10)]
APPROXIMATE = "Frame outlines are approximate. Check the thumbnail before relying on a frame showing the place."


def decade(value: str) -> str:
    found = value.strip().lower().rstrip("s") + "s"
    if found not in DECADES:
        raise arcgis.argparse.ArgumentTypeError(f"must be one of {', '.join(DECADES)}")
    return found


def parse(feature) -> dict:
    row = feature["attributes"]
    survey, name = arcgis.required(row["Survey"]), arcgis.text(row["Released_Filename"])
    # The catalogue stores midnight UTC, so the New Zealand date helper would be wrong before 1946.
    taken = None if row["Date"] is None else (arcgis.EPOCH + timedelta(milliseconds=row["Date"])).date().isoformat()
    scanned = arcgis.text(row["Scanned"]) == "Y"
    folder = None
    if scanned and name and re.fullmatch(r"[A-Za-z0-9_.-]+", name) and ".." not in name + survey:
        folder = f"{FILES}/SN{quote(survey, safe='')}/{name}"
    return {"date_taken": taken, "decade": arcgis.text(row["Decade"]), "survey": survey,
            "run": arcgis.text(row["Run"]), "photo_number": arcgis.text(row["Photo_Number"]),
            "scale": arcgis.number(row["Scale"]), "photo_type": arcgis.text(row["Photo_Type"]),
            "camera": arcgis.text(row["Camera"]), "print_format": arcgis.text(row["Format"]),
            "photo_centre": {"lat": arcgis.number(row["Photo_Centre_Lat"]), "lon": arcgis.number(row["Photo_Centre_Long"])},
            "region": arcgis.text(row["Region"]), "copyright": arcgis.text(row["COPYRIGHT"]), "scanned": scanned,
            "file_name": name, "thumbnail_url": folder and folder + "/thumbnail.jpg",
            "details_url": folder and folder + "/metadata.json"}


def look(args, **read):
    """Read the frames that cover the point, after the layer proves to be the one expected."""
    where = ["1=1"]
    if args.decade:
        where = ["Decade IN (" + ",".join(arcgis.quoted(name) for name in sorted(set(args.decade))) + ")"]
    if args.scanned:
        where.append("Scanned = 'Y'")
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, where=" AND ".join(where), order=ORDER,
                       **arcgis.near(args.lat, args.lon), **read)
    records, skipped = arcgis.parse_each(rows.features, parse, names=("Released_Filename", "Survey"))
    warnings = [*rows.warnings, APPROXIMATE] if records else [*rows.warnings]
    if not rows.matched:
        if not arcgis.count(LAYER):
            raise SourceError("the catalogue is empty")
        chosen = " of that kind" if args.decade or args.scanned else ""
        warnings.append(f"This catalogue has no frame{chosen} over that point. Other archives may.")
    return layer, rows, records, skipped, warnings


def answer(layer, rows, skipped, warnings, extra=None, **page) -> Answer:
    return Answer(source_url=LAYER, publisher=PUBLISHER, licence=LICENCE, edited=layer.edited,
                  edited_means="last change to the photo catalogue, not a photo date", skipped=skipped,
                  partial=rows.partial, warnings=warnings, extra={"website": SITE, **(extra or {})}, **page)


def frames(args) -> Answer:
    layer, rows, records, skipped, warnings = look(args, offset=args.offset, limit=args.limit)
    return answer(layer, rows, skipped, warnings, {"location": {"lat": args.lat, "lon": args.lon}},
                  results=records, matched=rows.matched, offset=args.offset, service_paged=True)


def flights(args) -> Answer:
    layer, rows, records, skipped, warnings = look(args)
    groups: dict = {}
    for row in records:
        found = groups.setdefault((row["survey"], row["date_taken"]), {
            "date_taken": row["date_taken"], "decade": row["decade"], "survey": row["survey"], "frames": 0,
            "scanned_frames": 0, "scales": set(), "photo_types": set(), "example_file": None, "example_thumbnail_url": None})
        found["frames"] += 1
        found["scanned_frames"] += row["scanned"]
        found["scales"].add(row["scale"])
        found["photo_types"].add(row["photo_type"])
        if not found["example_file"] and row["thumbnail_url"]:
            found.update(example_file=row["file_name"], example_thumbnail_url=row["thumbnail_url"])
    results = sorted(groups.values(), key=lambda row: (row["date_taken"] or "9999", row["survey"]))
    for row in results:
        row["scales"] = sorted(value for value in row["scales"] if value is not None)
        row["photo_types"] = sorted(value for value in row["photo_types"] if value)
    return answer(layer, rows, skipped, warnings,
                  {"location": {"lat": args.lat, "lon": args.lon}, "frames_over_point": len(records)}, results=results)


def frame(args) -> Answer:
    name = args.file_name.strip().upper()
    if not re.fullmatch(r"[A-Z0-9_.-]+", name):
        raise InputError("give a Retrolens file name such as CROWN_70_E_7")
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, where=f"Released_Filename = {arcgis.quoted(name)}", order=ORDER)
    records, skipped = arcgis.parse_each(rows.features, parse, names=("Released_Filename",))
    warnings = list(rows.warnings)
    if not records:
        if not arcgis.count(LAYER):
            raise SourceError("the catalogue is empty")
        warnings.append(f"The catalogue has no frame named {name}.")
    return answer(layer, rows, skipped, warnings, results=records)


def line(row) -> str:
    when = row["date_taken"] or "date not recorded"
    if "frames" in row:
        scales = ", ".join(f"1:{value:,}" for value in row["scales"]) or "scale not recorded"
        return (f"{when} | survey {row['survey']} | {row['frames']} frame(s), {row['scanned_frames']} with an image | "
                f"{scales} | {', '.join(row['photo_types']) or 'type not recorded'} | {row['example_thumbnail_url'] or 'no image'}")
    scale = f"1:{row['scale']:,}" if row["scale"] else "scale not recorded"
    return (f"{when} | survey {row['survey']} run {row['run']} photo {row['photo_number']} | {scale} | "
            f"{row['photo_type'] or 'type not recorded'} | {row['file_name'] or 'not scanned'} | {row['thumbnail_url'] or 'no image'}")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("flights", help="dates a place was photographed")
    one.set_defaults(run=flights)
    two = sub.add_parser("frames", help="photographs that cover a place")
    arcgis.add_paging(two, 10, 200)
    two.set_defaults(run=frames)
    for command in (one, two):
        arcgis.add_point(command)
        command.add_argument("--decade", type=decade, action="append", metavar="1950s", help="only this decade (repeatable)")
        command.add_argument("--scanned", action="store_true", help="only frames with an image online")
    three = sub.add_parser("frame", help="one photograph by file name")
    three.add_argument("file_name", help="for example CROWN_70_E_7")
    three.set_defaults(run=frame)
    for command in (one, two, three):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (LAYER, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
