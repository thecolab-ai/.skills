#!/usr/bin/env python3
"""Drone zones the Department of Conservation publishes for public conservation land."""
from __future__ import annotations

import json

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError, nzfetch

SERVICE = "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/Drone_Zones/FeatureServer"
ITEM = "932aa5d8e2424475ad3927fc1dcf5bbc"
PUBLISHER = "Department of Conservation"
LICENCE = "CC BY 4.0, Crown copyright: Department of Conservation Te Papa Atawhai"
PERMITS = "https://www.doc.govt.nz/drones/"
USES = {"recreational": (2, "recreational_zoning"), "commercial": (3, "Commercial_zoning"),
        "research": (1, "research_zoning")}
MEANING = {"GREEN": "drone use suitable", "ORANGE": "drone use may be suitable",
           "RED": "drone use not suitable unless there are exceptional circumstances"}
MOST = 400
NOT_PERMISSION = ("A zone is not permission to fly. DOC says all aircraft operating on conservation land need "
                  "a permit. Airspace rules are not covered. The map may be out of date.")


def gather(args, ask, warnings) -> Answer:
    """Ask each chosen layer the same question and join the zones by area.

    ``ask(url, fields)`` returns [(relation or None, rows)]. A layer that fails leaves its use blank
    and the answer partial.
    """
    chosen = [args.use] if args.use else list(USES)
    areas: dict = {}
    skipped, edited, sources, unread = [], [], [], []
    failure, partial = None, False
    for use in chosen:
        number, column = USES[use]
        url = f"{SERVICE}/{number}"
        fields = {"OBJECTID": "OID", "NaPALIS_ID": "Integer", "Name": "String",
                  "Conservation_Unit_Number": "String", column: "String"}
        source = {"use": use, "publisher": PUBLISHER, "source_url": url, "checked": True}
        try:
            layer = arcgis.open_layer(url, ITEM, fields)
            groups = ask(url, fields)
            if not any(rows.features for _, rows in groups) and not arcgis.count(url):
                raise SourceError("the layer holds no areas")

            def parse(feature):
                row = feature["attributes"]
                return row["NaPALIS_ID"] + 0, arcgis.required(row["Name"]), arcgis.text(
                    row["Conservation_Unit_Number"]), arcgis.required(row[column]).upper()

            # Read together, so that one odd area nearby cannot hide a good answer at the point.
            place = {id(feature): relation for relation, rows in groups for feature in rows.features}
            found, odd = arcgis.parse_each([feature for _, rows in groups for feature in rows.features],
                                           lambda feature: (place[id(feature)], *parse(feature)), names=("Name",))
            skipped += [{**entry, "use": use} for entry in odd]
            for _, rows in groups:
                warnings += rows.warnings
                partial = partial or rows.partial
        except InputError:
            raise
        except (nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            failure = failure or exc
            partial = True
            source.update(checked=False, error=str(exc)[:200])
            warnings.insert(0, f"The {use} zones were NOT read: {str(exc)[:160]}")
        else:
            edited.append(layer.edited)
            source["latest_data"] = layer.edited.isoformat(timespec="seconds")
            for relation, identity, name, unit, zone in found:
                area = areas.setdefault(identity, {
                    **({"relation": relation} if relation else {}), "name": name,
                    "conservation_unit_number": unit, "napalis_id": identity,
                    "zones": dict.fromkeys(chosen)})
                area["zones"][use] = zone
        sources.append(source)
    if not areas and failure is not None:
        raise failure
    results = sorted(areas.values(), key=lambda row: (row.get("relation", ""), arcgis.fold(row["name"])))
    if not partial and any(None in row["zones"].values() for row in results):
        partial = True
        warnings.insert(0, "Some areas are missing from one of the zone layers. Their zone is blank.")
    strange = {zone for row in results for zone in row["zones"].values() if zone} - set(MEANING)
    if strange:
        warnings.append(f"New zone labels, shown as published: {', '.join(sorted(strange))}.")
    warnings.append(NOT_PERMISSION)
    return Answer(source_url=SERVICE, publisher=PUBLISHER, licence=LICENCE, results=results,
                  edited=min(edited), edited_means="last change to the zone layers read",
                  skipped=skipped, partial=partial, warnings=warnings,
                  extra={"zone_meaning": MEANING, "permits_url": PERMITS, "sources": sources})


def at(args) -> Answer:
    def ask(url, fields):
        inside = arcgis.read(url, fields, **arcgis.near(args.lat, args.lon))
        groups = [("inside", inside)]
        if args.within:
            seen = {feature["attributes"]["OBJECTID"] for feature in inside.features}
            around = arcgis.read(url, fields, **arcgis.near(args.lat, args.lon, args.within))
            around.features = [f for f in around.features if f["attributes"]["OBJECTID"] not in seen]
            groups.append(("nearby", around))
        return groups

    answer = gather(args, ask, [])
    if not answer.results:
        where = f"within {args.within} m of" if args.within else "at"
        answer.warnings.insert(-1, f"DOC's map has no area {where} this point, so it gives no classification there.")
    answer.extra["location"] = {"lat": args.lat, "lon": args.lon, "within_m": args.within or 0}
    return answer


def search(args, where, wanted, nothing) -> Answer:
    def ask(url, fields):
        rows = arcgis.read(url, fields, where=where, limit=MOST)
        if rows.matched > MOST:
            raise InputError(f"{rows.matched} area names are close to that. Add another word from the name")
        rows.features = [f for f in rows.features if arcgis.has_words(wanted, f["attributes"]["Name"])]
        return [(None, rows)]

    answer = gather(args, ask, [])
    if not answer.results:
        answer.warnings.insert(-1, nothing)
    return answer


def place(args) -> Answer:
    wanted = arcgis.words(args.name, "the place name")
    return search(args, arcgis.like("Name", wanted), wanted,
                  "No area in DOC's map has that name. Try fewer words, or a point.")


def unit(args) -> Answer:
    number = args.number.strip().upper()
    if not number:
        raise InputError("give a conservation unit number such as H36001")
    return search(args, f"Conservation_Unit_Number = {arcgis.quoted(number)}", [],
                  f"No area in DOC's map has the unit number {number}.")


def line(row) -> str:
    zones = ", ".join(f"{use} {zone or 'NOT KNOWN'}" for use, zone in row["zones"].items())
    place = f"{row['relation'].upper()} | " if "relation" in row else ""
    return f"{place}{row['name']} (unit {row['conservation_unit_number'] or 'not given'}) | {zones}"


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("at", help="zones at one point")
    arcgis.add_point(one)
    one.add_argument("--within", type=arcgis.whole(1, 5000), metavar="METRES", help="also list areas this close")
    one.set_defaults(run=at)
    two = sub.add_parser("place", help="zones by DOC area name")
    two.add_argument("name", help="words from the name, for example \"Cathedral Cove\"")
    two.set_defaults(run=place)
    three = sub.add_parser("unit", help="zones by conservation unit number")
    three.add_argument("number", help="for example H36001")
    three.set_defaults(run=unit)
    for command in (one, two, three):
        command.add_argument("--use", choices=sorted(USES), help="one kind of flying (default all three)")
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (SERVICE, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
