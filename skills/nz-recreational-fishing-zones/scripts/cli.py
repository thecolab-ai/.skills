#!/usr/bin/env python3
"""Hauraki Gulf and Motiti marine protection areas, by point or by name."""
from __future__ import annotations

import json
from dataclasses import dataclass

import arcgis
from arcgis import Answer, ArgumentParser, SourceError, nzfetch

DOC = "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_HaurakiGulf_TikapaMoana_MarineProtectionAct_HFV/FeatureServer/0"
PLAN = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/Regional_Coastal_Environment_Plan_Operative/FeatureServer"
DOC_RULES = ("https://www.doc.govt.nz/parks-and-recreation/places-to-go/auckland/hauraki-gulf-marine-park/"
             "hauraki-gulf-marine-protected-areas/what-you-can-and-cant-do/")
MOTITI_RULES = "https://www.boprc.govt.nz/environment/coast-and-ocean/motiti-protection-area/"
PUBLISHER = "Department of Conservation"
LICENCE = "CC BY 4.0 (DOC, © Crown). Motiti records: CC BY-ND 4.0, Bay of Plenty Regional Council"
KINDS = {"S20_HIGH_PROTECTION_AREAS_DECLARED": "high protection area",
         "S16_SEAFLOOR_PROTECTION_AREAS_DECLARED": "seafloor protection area"}
MOTITI = "Motiti protection area"
FILTERS = {"high": "high protection area", "seafloor": "seafloor protection area", "motiti": MOTITI}
NOT_COVERED = ("These 20 areas only. Marine reserves, rāhui, fisheries closures and catch limits are not "
               "checked, and nothing here says fishing is allowed.")
POINT_FIELDS = {"OBJECTID": "OID", "ProtectionAreaName": "String", "ProtectionAreaID": "String",
                "ProtectionAreaPointID": "String", "Lat_DD": "Double", "Long_DD": "Double",
                "Lat_DDM": "String", "Long_DDM": "String"}


@dataclass
class Source:
    label: str
    url: str
    item: str
    publisher: str
    licence: str
    fields: dict
    parse: object


def parse_doc(feature) -> dict:
    row = feature["attributes"]
    section = arcgis.required(row["Section"])
    return {"name": arcgis.required(row["Name"]), "kind": KINDS.get(section, section),
            "area_id": f"NaPALIS {arcgis.number(row['NaPALIS_ID'])}",
            "start_date": arcgis.nz_date(row["Start_Date"]), "end_date": arcgis.nz_date(row["End_Date"]),
            "rules_url": DOC_RULES}


def parse_motiti(feature) -> dict:
    row = feature["attributes"]
    return {"name": arcgis.required(row["ProtectionAreaName"]), "kind": MOTITI,
            "area_id": arcgis.required(row["ProtectionAreaID"]), "start_date": None, "end_date": None,
            "rules_url": MOTITI_RULES}


SOURCES = (
    Source("Hauraki Gulf", DOC, "df4286efc6594011877076644d317011", PUBLISHER, "CC BY 4.0, © Crown",
           {"OBJECTID": "OID", "NaPALIS_ID": "Integer", "Start_Date": "Date", "End_Date": "Date",
            "Name": "String", "Section": "String"}, parse_doc),
    Source("Motiti", PLAN + "/128", "e0bdc01f33064784a16998f66060206d", "Bay of Plenty Regional Council",
           "CC BY-ND 4.0", {"OBJECTID": "OID", "ProtectionAreaName": "String", "ProtectionAreaID": "String"},
           parse_motiti),
)


class Gathered:
    """Records from the two maps. One map failing leaves the other's answer, marked partial."""

    def __init__(self):
        self.results, self.skipped, self.warnings, self.sources = [], [], [], []
        self.partial, self.edited, self.failure = False, [], None

    def add(self, source, look) -> None:
        entry = {"area": source.label, "source_url": source.url, "publisher": source.publisher,
                 "licence": source.licence, "checked": True}
        try:
            layer = arcgis.open_layer(source.url, source.item, source.fields)
            groups = look(source)
            if not any(rows.features for _, rows in groups) and not arcgis.count(source.url):
                raise SourceError("the map holds no protection areas")
            # Read together, so that one odd area nearby cannot hide a good answer at the point.
            place = {id(feature): relation for relation, rows in groups for feature in rows.features}
            found, skipped = arcgis.parse_each(
                [feature for _, rows in groups for feature in rows.features],
                lambda feature: {**source.parse(feature),
                                 **({"relation": place[id(feature)]} if place[id(feature)] else {}),
                                 "publisher": source.publisher, "source_url": source.url},
                names=("Name", "ProtectionAreaName"))
            self.skipped += skipped
            for _, rows in groups:
                self.warnings += rows.warnings
                self.partial = self.partial or rows.partial
        except (nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            self.failure = self.failure or exc
            self.partial = True
            entry.update(checked=False, error=str(exc)[:200])
            self.warnings.insert(0, f"{source.label} areas were NOT checked: {str(exc)[:160]}")
        else:
            self.results += found
            self.edited.append(layer.edited)
            entry["latest_data"] = layer.edited.isoformat(timespec="seconds")
        self.sources.append(entry)

    def answer(self, results, **extra) -> Answer:
        if not results and self.failure is not None:
            raise self.failure
        return Answer(source_url=DOC, publisher=PUBLISHER, licence=LICENCE, results=results,
                      edited=min(self.edited), edited_means="older of the two maps' last changes, see meta.sources",
                      skipped=self.skipped, partial=self.partial, warnings=[*self.warnings, NOT_COVERED],
                      extra={"sources": self.sources, **extra})


def at(args) -> Answer:
    def look(source):
        inside = arcgis.read(source.url, source.fields, **arcgis.near(args.lat, args.lon))
        groups = [("inside", inside)]
        if args.within:
            seen = {feature["attributes"]["OBJECTID"] for feature in inside.features}
            around = arcgis.read(source.url, source.fields, **arcgis.near(args.lat, args.lon, args.within))
            around.features = [f for f in around.features if f["attributes"]["OBJECTID"] not in seen]
            groups.append(("nearby", around))
        return groups

    gathered = Gathered()
    for source in SOURCES:
        gathered.add(source, look)
    if not gathered.results:
        where = f"within {args.within} m of" if args.within else "at"
        gathered.warnings.append(f"No area was found {where} this point in the maps checked.")
    return gathered.answer(gathered.results,
                           location={"lat": args.lat, "lon": args.lon, "within_m": args.within or 0})


def areas(args) -> Answer:
    wanted = arcgis.words(args.name, "--name")
    kind = FILTERS.get(args.kind)
    gathered = Gathered()
    for source in SOURCES:
        if not kind or (kind == MOTITI) == (source.label == "Motiti"):
            gathered.add(source, lambda source: [(None, arcgis.read(source.url, source.fields))])
    results = [row for row in gathered.results
               if (not kind or row["kind"] == kind) and arcgis.has_words(wanted, row["name"], row["area_id"])]
    if not results:
        gathered.warnings.append("No area has that name.")
    return gathered.answer(sorted(results, key=lambda row: (row["kind"], arcgis.fold(row["name"]))))


def points(args) -> Answer:
    url = PLAN + "/129"
    source = SOURCES[1]
    layer = arcgis.open_layer(url, source.item, POINT_FIELDS)
    rows = arcgis.read(url, POINT_FIELDS)
    if not rows.features:
        raise SourceError("the council lists no corner points")

    def parse(feature):
        row = feature["attributes"]
        order = arcgis.required(row["ProtectionAreaPointID"])
        lat, lon = arcgis.number(row["Lat_DD"]), arcgis.number(row["Long_DD"])
        if not (-38.5 < lat < -37 and 175.5 < lon < 178):
            raise ValueError("corner point is outside the Bay of Plenty")
        return {"area_id": arcgis.required(row["ProtectionAreaID"]), "name": arcgis.required(row["ProtectionAreaName"]),
                "point": int(order), "lat": lat, "lon": lon,
                "lat_degrees_minutes": arcgis.text(row["Lat_DDM"]), "lon_degrees_minutes": arcgis.text(row["Long_DDM"])}

    records, skipped = arcgis.parse_each(rows.features, parse, names=("ProtectionAreaID", "ProtectionAreaPointID"))
    area = arcgis.pick(args.area, {row["area_id"] for row in records}, "Motiti area")
    chosen = sorted((row for row in records if not area or row["area_id"] == area),
                    key=lambda row: (row["area_id"], row["point"]))
    return Answer(source_url=url, publisher=source.publisher, licence=source.licence, results=chosen,
                  edited=layer.edited, edited_means="last change to the council's map", skipped=skipped,
                  partial=rows.partial, warnings=[*rows.warnings, NOT_COVERED],
                  extra={"datum": "as published by the council (Lat_DD, Long_DD)", "rules_url": MOTITI_RULES})


def line(row) -> str:
    if "point" in row:
        return (f"{row['area_id']} point {row['point']} | {row['lat']}, {row['lon']} | "
                f"{row['lat_degrees_minutes']} {row['lon_degrees_minutes']} | {row['name']}")
    since = f" | from {row['start_date']}" if row["start_date"] else ""
    since += f" to {row['end_date']}" if row["end_date"] else ""
    place = f"{row['relation'].upper()} | " if "relation" in row else ""
    return f"{place}{row['name']} ({row['area_id']}) | {row['kind']}{since} | rules: {row['rules_url']}"


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("at", help="areas that cover one point")
    arcgis.add_point(one)
    one.add_argument("--within", type=arcgis.whole(1, 20000), metavar="METRES",
                     help="also list areas this close to the point")
    one.set_defaults(run=at)
    two = sub.add_parser("areas", help="list the areas")
    two.add_argument("--kind", choices=sorted(FILTERS), help="only this kind")
    two.add_argument("--name", help="words from the area name")
    two.set_defaults(run=areas)
    three = sub.add_parser("points", help="corner coordinates of the Motiti areas")
    three.add_argument("--area", metavar="ID", help="MPA1, MPA2 or MPA3")
    three.set_defaults(run=points)
    for command in (one, two, three):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (DOC, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
