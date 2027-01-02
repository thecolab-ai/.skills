#!/usr/bin/env python3
"""Look up coastal permits and applications on Waikato Regional Council's consent register."""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
import unicodedata

import arcgis
from provenance import add_spatial_arguments, geojson_envelope, provenance, result_envelope
import runner
from runner import InputError, SourceChanged

ROOT = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/"
OWNER = "Waikato Regional Council"
LICENCE = "CC BY 4.0. Attribute Waikato Regional Council. The council says this data may be subject to the Privacy Act."
# Holder, applicant, address and free-text fields exist in both layers. They are never requested.
PERMITS = arcgis.Layer(ROOT + "WDP_AUTH_ACTIVE_RESOURCE_CONSENTS_EXT/FeatureServer/0", "65aec83c68294b28b9e7dca376228904",
                       ["AUTHORISATIONIRISID", "APPLICATIONIRISID", "AUTHORISATION_TYPE", "ACTIVITY_TYPE", "ACTIVITY_SUBTYPE",
                        "PRIMARY_INDUSTRY_PURPOSE", "STATUS", "S124STATUS", "SUBLAYER", "COMMENCEMENT_DATE", "EXPIRY_DATE"])
APPLICATIONS = arcgis.Layer(ROOT + "APPLICATION_ACTIVITIES_LODGED_POINT_EXT/FeatureServer/0", "597f2ef844dc4ba787ec1ac0a6d00956",
                            ["APPIRISID", "ACTIRISOBJECTID", "APPLICATION_TYPE", "ACTIVITY_TYPE", "ACTIVITY_SUBTYPE",
                             "PRIMARY_PURPOSE", "SUBLAYER", "LODGED_DATE"])
PURPOSE = {PERMITS: "PRIMARY_INDUSTRY_PURPOSE", APPLICATIONS: "PRIMARY_PURPOSE"}
NEWEST = {PERMITS: "COMMENCEMENT_DATE", APPLICATIONS: "LODGED_DATE"}
# The council's "Coastal" group also holds inland dams, which are water permits.
GROUP = "SUBLAYER LIKE 'Coastal%'"
COASTAL = GROUP + " AND ACTIVITY_TYPE='Coastal Permit'"
REGION = (174.0, -40.0, 177.0, -36.0)


def fold(value):
    value = unicodedata.normalize("NFKD", value).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in value if not unicodedata.combining(c))).split())


def permit(feature):
    data = feature["attributes"]
    if not arcgis.text(data["AUTHORISATIONIRISID"]):
        raise ValueError("no consent number")
    lon, lat = arcgis.point(feature)
    return {"reference": arcgis.text(data["AUTHORISATIONIRISID"]), "application": arcgis.text(data["APPLICATIONIRISID"]),
            "record_type": arcgis.text(data["AUTHORISATION_TYPE"]), "permit_type": arcgis.text(data["ACTIVITY_TYPE"]),
            "activity": arcgis.text(data["ACTIVITY_SUBTYPE"]), "purpose": arcgis.text(data["PRIMARY_INDUSTRY_PURPOSE"]),
            "council_status": arcgis.text(data["STATUS"]), "section_124_status": arcgis.text(data["S124STATUS"]),
            "commenced": arcgis.day(data["COMMENCEMENT_DATE"]), "expires": arcgis.day(data["EXPIRY_DATE"]),
            "points": [{"lon": lon, "lat": lat}]}


def application(feature):
    data = feature["attributes"]
    if not arcgis.text(data["APPIRISID"]):
        raise ValueError("no application number")
    lon, lat = arcgis.point(feature)
    return {"reference": arcgis.text(data["APPIRISID"]), "activity_id": data["ACTIRISOBJECTID"],
            "record_type": arcgis.text(data["APPLICATION_TYPE"]), "permit_type": arcgis.text(data["ACTIVITY_TYPE"]),
            "activity": arcgis.text(data["ACTIVITY_SUBTYPE"]), "purpose": arcgis.text(data["PRIMARY_PURPOSE"]),
            "lodged": arcgis.day(data["LODGED_DATE"]), "points": [{"lon": lon, "lat": lat}]}


PARSE = {PERMITS: permit, APPLICATIONS: application}


def group(rows, date_key):
    """One record per consent or activity. The map repeats it for every mapped point."""
    merged = {}
    for row in rows:
        key = tuple(value for name, value in row.items() if name != "points")
        kept = merged.setdefault(key, dict(row, points=[]))
        kept["points"] += [place for place in row["points"] if place not in kept["points"]]
    return sorted(merged.values(), key=lambda row: (row[date_key] or "", row["reference"]), reverse=True)


def source(layer=PERMITS, edited=None):
    return provenance(layer.url, OWNER, licence=LICENCE, latest_data=edited.isoformat(timespec="seconds") if edited else None)


def describe(layer, edited):
    newest = arcgis.day(layer.newest(NEWEST[layer], COASTAL))
    meta = dict(source(layer, edited), latest_data_meaning="when the council last reloaded this map layer, UTC",
                dates="calendar dates as the council records them", coordinates="WGS84 longitude and latitude in degrees",
                terms_url="https://www.arcgis.com/home/item.html?id=" + layer.item, warnings=[])
    warnings = meta["warnings"]
    if layer is PERMITS:
        meta["newest_commencement_in_region"] = newest
    else:
        meta["newest_lodgement_in_region"] = newest
        if newest is None or (datetime.now(timezone.utc).date() - date.fromisoformat(newest)).days > 60:
            warnings.append(f"The newest coastal application anywhere in this layer was lodged {newest}. Later applications "
                            "are probably missing, so do not read this as every current application.")
    if edited is None:
        warnings.append("The layer gives no edit date, so its age is unknown.")
    elif (datetime.now(timezone.utc) - edited).days > 30:
        warnings.append(f"The council last reloaded this layer on {edited.date()}. It may be out of date.")
    warnings.append("The council says no quality check is made on mapped locations. A record is not proof of a vacant mooring, "
                    "a usable ramp or permission for anyone else.")
    return meta


def attach_permits(rows):
    """Say which lodged applications already have a permit on the other register."""
    numbers = sorted({row["reference"] for row in rows if re.fullmatch(r"APPW?[\d_]+", row["reference"])})
    found = {}
    if numbers:
        listed = ",".join(f"'{value}'" for value in numbers)
        for feature in PERMITS.rows(f"APPLICATIONIRISID IN ({listed})", shapes=False):
            data = feature["attributes"]
            found.setdefault(data["APPLICATIONIRISID"], set()).add(data["AUTHORISATIONIRISID"])
    for row in rows:
        row["permits_now_listed"] = sorted(found.get(row["reference"], ()))


def by_area(args, layer):
    if bool(args.near) == bool(args.bbox):
        raise InputError("Give one area: --near LAT,LON (with --radius-km) or --bbox west,south,east,north.")
    if args.radius_km and not args.near:
        raise InputError("--radius-km goes with --near.")
    km = args.radius_km or 1.0
    box = arcgis.circle(args.near, km) if args.near else args.bbox
    west, south, east, north = REGION
    if box[0] > east or box[2] < west or box[1] > north or box[3] < south:
        raise InputError("That area is outside the Waikato region, so this register cannot answer for it.")
    edited = layer.edited()
    where, chosen = COASTAL, None
    if args.purpose:
        labels = layer.values(PURPOSE[layer], COASTAL)
        chosen = [label for label in labels if fold(args.purpose) and fold(args.purpose) in fold(label)]
        if not chosen:
            raise InputError(f"No purpose on this register contains {args.purpose!r}. The council uses: {'; '.join(labels)}.")
        where += f" AND {PURPOSE[layer]} IN ({','.join(chr(39) + label.replace(chr(39), chr(39) * 2) + chr(39) for label in chosen)})"
    area = arcgis.envelope(box)
    features = arcgis.within(layer.rows(where, **area), box)
    if args.near:
        # A record with unreadable coordinates stays in, to be counted as skipped.
        def inside(feature):
            try:
                return arcgis.distance_km(args.near, *arcgis.point(feature)) <= km
            except ValueError:
                return True
        features = [feature for feature in features if inside(feature)]
    meta = describe(layer, edited)
    meta["area"] = {"near": list(args.near), "radius_km": km} if args.near else {"bbox": list(args.bbox)}
    if chosen:
        meta["purposes_matched"] = chosen
    if not args.purpose:
        others = layer.count(GROUP + " AND ACTIVITY_TYPE<>'Coastal Permit'", **area)
        if others:
            meta["warnings"].append(f"Left out {others} map points in the surrounding box that the council files with coastal "
                                    "records but types as water permits, mostly dams.")
    return finish(args, layer, features, meta)


def finish(args, layer, features, meta):
    rows, skipped = arcgis.read(features, layer.key, PARSE[layer])
    if skipped:
        meta["warnings"].append(f"Partial answer. {len(skipped)} of {len(features)} map records could not be read.")
    meta["skipped"] = skipped
    rows = group(rows, "commenced" if layer is PERMITS else "lodged")
    shown = runner.page(rows, args, meta)
    if layer is APPLICATIONS:
        attach_permits(shown)
        if any(row["permits_now_listed"] for row in shown):
            meta["warnings"].append("Some applications here already have a permit on the permits register, so they may be decided.")
    if not rows:
        meta["warnings"].insert(0, "The council lists no matching coastal record in this area. The register covers the Waikato "
                                "region only, so an area in Auckland or Bay of Plenty also comes back empty.")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": {k: v for k, v in row.items() if k != "points"},
                                  "geometry": {"type": "MultiPoint", "coordinates": [[p["lon"], p["lat"]] for p in row["points"]]}}
                                 for row in shown], meta)
    return result_envelope(shown, meta)


def by_reference(args):
    match = re.fullmatch(r"(AUTH|APP)[ .-]*(W?\d{3,9})((?:\.\d{1,3}){0,2}|_\d{1,3})", args.reference.strip().upper())
    if not match or (match[1] == "APP") == ("." in match[3]) and match[3]:
        raise InputError("Give a council number such as AUTH140110.01.01, AUTH140110 or APP147245.")
    kind, digits, tail = match.groups()
    layer, field = (PERMITS, "AUTHORISATIONIRISID") if kind == "AUTH" else (APPLICATIONS, "APPIRISID")
    edited = layer.edited()
    if kind == "APP":
        # Older applications carry a part number after an underscore.
        where = f"{field}='APP{digits}{tail}'"
    elif tail.count(".") == 2:
        where = f"{field}='AUTH{digits}{tail}'"
    else:
        where = f"{field} LIKE 'AUTH{digits}{tail}.%'"
    features = layer.rows(f"{GROUP} AND {where}")
    meta = describe(layer, edited)
    if not features:
        raise InputError(f"{kind}{digits}{tail} is not on this layer's coastal records. It may be an inland consent, or it may have "
                         "ended, been withdrawn, been decided or be newer than the data."
                         + (" Permits granted from an application are under its AUTH number." if kind == "APP" else ""))
    return finish(args, layer, features, meta)


def purposes(args):
    rows, dates = [], []
    for layer, name in ((PERMITS, "permits"), (APPLICATIONS, "applications")):
        dates.append(layer.edited())
        rows += [{"command": name, "purpose": label} for label in layer.values(PURPOSE[layer], COASTAL)]
    if not rows:
        raise SourceChanged("The council's layers list no purposes.")
    edited = min(dates) if all(dates) else None
    warnings = [] if edited else ["At least one layer has no edit date, so the age of this list is unknown."]
    return result_envelope(rows, dict(source(PERMITS, edited), also_read=APPLICATIONS.url, total=len(rows), warnings=warnings))


def lookup(argv):
    parser = runner.Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, words in (("permits", "coastal permits in an area, newest first"),
                        ("applications", "coastal applications still listed as lodged in an area, newest first")):
        sub = commands.add_parser(name, help=words)
        sub.add_argument("--near", type=arcgis.place, metavar="LAT,LON", help="centre point, latitude first (write --near=-36.83,175.70)")
        sub.add_argument("--radius-km", type=arcgis.radius, help="distance from --near (default 1, maximum 50)")
        add_spatial_arguments(sub)
        sub.add_argument("--purpose", help="words in the council's purpose label, such as mooring, jetty, mussel or protection")
        runner.add_paging(sub)
    record = commands.add_parser("record", help="one permit (AUTH number) or application (APP number)")
    record.add_argument("reference")
    record.add_argument("--format", choices=("json", "geojson"), default="json")
    runner.add_paging(record)
    commands.add_parser("purposes", help="the purpose labels the council uses now")
    for sub in commands.choices.values():
        sub.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = runner.cli_args.parse(parser, argv)
    if args.command == "purposes":
        return purposes(args)
    if args.command == "record":
        return by_reference(args)
    return by_area(args, PERMITS if args.command == "permits" else APPLICATIONS)


def main(argv=None):
    return runner.main(argv, lookup, source)


if __name__ == "__main__":
    raise SystemExit(main())
