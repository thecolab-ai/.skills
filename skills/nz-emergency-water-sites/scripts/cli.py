#!/usr/bin/env python3
"""Planned emergency water sites in Porirua and Wellington."""
from __future__ import annotations

import json
import re

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

PORIRUA = "https://services1.arcgis.com/kIwRm3UCyRHYbM8a/ArcGIS/rest/services/PCC_Community_Emergency_Water_Distribution/FeatureServer/0"
WELLINGTON = "https://services1.arcgis.com/CPYspmTk3abe6d7i/ArcGIS/rest/services/Emergency_Water_Tank_Location/FeatureServer/0"
PUBLISHER = "Porirua City Council and Wellington City Council"
LICENCE = "Porirua: no licence stated. Wellington: CC BY 3.0 NZ, Wellington City Council"
EARLY = "E_Day___1_to_3_Deployable_Capac"
ROLES = ("tap stand", "supply reserve", "reservoir", "mobile asset", "spare unit", "storage tank", "not clear")
# Place names misspelt in Porirua's list, so that a search for the real name finds them too.
MISSPELT = {"pukarua": "Pukerua", "pukurua": "Pukerua", "paramita": "Paremata", "cambourne": "Camborne",
            "pickarere": "Pikarere", "whitehose": "Whitehouse"}
FAR = 5000  # metres
PLAN = ("A planning list, not live. It does not show that a site is set up, has water, is open to the public or is safe to "
        "drink from. In an emergency follow the council's and Civil Defence's current notices.")
CONFLICT = "Some rows have capacity numbers that disagree with their own description. Quote the description."


def position(feature):
    """Longitude and latitude, or blanks for equipment with no place on the map."""
    shape = feature.get("geometry") or {}
    if shape.get("x") in (None, "NaN") or shape.get("y") in (None, "NaN"):
        return None, None
    return arcgis.lon_lat(feature)


def role_of(equipment: str, comments: str, location: str, activation: str | None) -> str:
    """How the council's words describe a piece of equipment. The order of the rules is in the source notes."""
    said = f"{equipment} {comments}".lower()
    if re.search(r"community (water )?supply point", said):
        return "tap stand"
    if "mobile asset" in said:
        return "mobile asset"
    if "spare unit" in said:
        return "spare unit"
    if re.search(r"\breservoir\b", f"{equipment} {location}", re.I) and "bladder" not in equipment.lower():
        return "reservoir"
    if activation == "Buffer Supply":
        return "supply reserve"
    if re.search(r"supply reserve|supply point for bladders|buffer supply", said):
        return "not clear" if activation in ("High", "Medium") else "supply reserve"
    return "tap stand" if "tap stand" in said else "not clear"


def odd_numbers(said: str, early, total) -> bool:
    """Whether the number columns contradict the description or each other."""
    litres = [int(value.replace(",", "")) for value in re.findall(r"\b(\d{1,3}(?:,\d{3})+|\d{4,})\b", said)]
    if total == 0 or early is not None and 0 < early < 1000:
        return True
    if litres and total is not None and max(litres) != total:
        return True
    return bool(early and total is not None and early > total)


def real_names(location: str) -> str:
    """The correct spelling of any misspelt place in an address, for searching only."""
    return " ".join(MISSPELT[word] for word in arcgis.fold(location).split() if word in MISSPELT)


def porirua(feature) -> dict:
    row = feature["attributes"]
    location = arcgis.required(row["Location_Address"])
    equipment, comments = arcgis.text(row["Distribution_type"]) or "", arcgis.text(row["Comments"]) or ""
    activation = arcgis.text(row["Priority_Activation"])
    early, total = arcgis.number(row[EARLY]), arcgis.number(row["Total_Capacity"])
    lon, lat = position(feature)
    return {"council": "porirua", "location": " ".join(location.split()), "role": role_of(equipment, comments, location, activation),
            "equipment": equipment or None, "comments": comments or None, "activation": activation,
            "capacity_days_1_to_3": early, "total_capacity": total,
            "capacity_conflict": odd_numbers(f"{equipment} {comments}", early, total),
            "area": arcgis.text(row["PCC_Water_Island"]), "lat": lat, "lon": lon}


def wellington(feature) -> dict:
    row = feature["attributes"]
    lon, lat = position(feature)
    return {"council": "wellington", "location": arcgis.required(row["Location"]), "role": "storage tank",
            "equipment": arcgis.required(row["ID"]), "comments": arcgis.text(row["Set_up"]), "activation": None,
            "published_state": arcgis.text(row["Status"]), "total_capacity": arcgis.number(row["Capacity_L"]),
            "capacity_conflict": False, "lat": lat, "lon": lon}


SOURCES = {
    "porirua": {"url": PORIRUA, "item": "2885423adcd548d4b2765fcbe4429978", "publisher": "Porirua City Council",
                "licence": "none stated", "oid": "OBJECTID", "parse": porirua, "named": ("Location_Address",),
                "fields": {"OBJECTID": "OID", "PCC_Water_Island": "String", "Location_Address": "String",
                           "Distribution_type": "String", "Comments": "String", EARLY: "Integer",
                           "Total_Capacity": "Integer", "Priority_Activation": "String"}},
    "wellington": {"url": WELLINGTON, "item": "c6a47fbc2317457aa1e7290c49173e55", "publisher": "Wellington City Council",
                   "licence": "CC BY 3.0 NZ", "oid": "FID", "parse": wellington, "named": ("ID", "Location"),
                   "fields": {"FID": "OID", "ID": "String", "Status": "String", "Location": "String", "Set_up": "String",
                              "Capacity_L": "SmallInteger"}},
}


def sites(args) -> Answer:
    council = arcgis.pick(args.council, SOURCES, "council")
    role = arcgis.pick(args.role, ROLES, "role")
    wanted = arcgis.words(args.find, "--find")
    if (args.lat is None) != (args.lon is None):
        raise InputError("--lat and --lon go together")
    found, skipped, edits, sources, warnings, failure, partial = [], [], [], [], [], None, False
    for name in [council] if council else SOURCES:
        source = SOURCES[name]
        entry = {"publisher": source["publisher"], "source_url": source["url"], "licence": source["licence"], "checked": True}
        try:
            layer = arcgis.open_layer(source["url"], source["item"], source["fields"])
            rows = arcgis.read(source["url"], source["fields"], oid=source["oid"], order=source["oid"], positions=True)
            if not rows.features:
                raise SourceError("the list is empty")
            records, odd = arcgis.parse_each(rows.features, source["parse"], oid=source["oid"], names=source["named"])
        except (arcgis.nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            failure = failure or exc
            entry.update(checked=False, error=str(exc)[:200])
            warnings.append(f"{source['publisher']}'s list was NOT read: {str(exc)[:160]}")
        else:
            entry["latest_data"] = layer.edited.isoformat(timespec="seconds")
            edits.append(layer.edited)
            found += records
            skipped += odd
            warnings += rows.warnings
            partial = partial or rows.partial
        sources.append(entry)
    found = [row for row in found if arcgis.has_words(wanted, row["location"], real_names(row["location"]), row.get("area")) and role in (None, row["role"])]
    if args.lat is not None:
        for row in found:
            row["distance_m"] = None if row["lat"] is None else arcgis.distance_m(args.lat, args.lon, row["lat"], row["lon"])
        found.sort(key=lambda row: (row["distance_m"] is None, row["distance_m"]))
    else:
        found.sort(key=lambda row: (row["council"], ROLES.index(row["role"]), arcgis.fold(row["location"])))
    page = arcgis.cut(found, args)
    if not found:
        if failure is not None:
            raise failure
        read = " or ".join(entry["publisher"] for entry in sources if entry["checked"])
        warnings.append(f"Nothing like that is in the list from {read}. Other places are not covered."
                        + (" Some addresses leave out the suburb, so also search by position with --lat and --lon." if wanted else ""))
    elif args.lat is not None and (found[0]["distance_m"] or 0) > FAR:
        warnings.append(f"The nearest match is {found[0]['distance_m'] / 1000:.0f} km away. Only Porirua and Wellington cities are "
                        "covered, so a closer site run by another council would not show.")
    if any(row["capacity_conflict"] for row in page["results"]):
        warnings.append(CONFLICT)
    return Answer(source_url=sources[0]["source_url"], publisher=" and ".join(entry["publisher"] for entry in sources), licence=LICENCE,
                  edited=min(edits), edited_means="last change to the older list read, not an inspection", skipped=skipped,
                  partial=partial or failure is not None, warnings=[*warnings, PLAN],
                  extra={"sources": sources, "capacity_unit": "litres, by the descriptions. Porirua's columns state no unit"}, **page)


def line(row) -> str:
    near = f" | {row['distance_m']} m away" if row.get("distance_m") is not None else ""
    place = f"{row['lat']},{row['lon']}" if row["lat"] is not None else "no position"
    size = f"{row['total_capacity']:,} L" if row["council"] == "wellington" and row["total_capacity"] else None
    facts = [row["equipment"], size, row["comments"], row["activation"] and f"activation: {row['activation']}",
             row.get("published_state"), "NUMBERS CONFLICT" if row["capacity_conflict"] else None]
    return f"{row['role'].upper()} | {row['location']} | {place}{near}\n  " + " | ".join(value for value in facts if value)


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("sites", help="planned emergency water sites and equipment")
    one.add_argument("--council", help="porirua or wellington (default both)")
    one.add_argument("--find", help="words in the location, such as a suburb or school")
    one.add_argument("--role", help=f"one of: {', '.join(ROLES)}")
    arcgis.add_point(one, needed=False)
    arcgis.add_paging(one, 20, 200)
    arcgis.add_output(one)
    one.set_defaults(run=sites)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (PORIRUA, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
