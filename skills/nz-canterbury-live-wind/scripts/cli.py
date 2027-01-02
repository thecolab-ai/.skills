#!/usr/bin/env python3
"""Read the latest wind measurements from Environment Canterbury's monitoring stations."""
from datetime import datetime, timezone

import arcgis
from arcgis import BadRecord, Parser, SkillError, number, text

LAYER = "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Wind_Gauge_Data/MapServer/0"
OWNER = "Environment Canterbury, Canterbury Maps"
LICENCE = "CC BY 4.0 (Canterbury Maps default). Credit Environment Canterbury and Canterbury Maps."
OID = "ESRI_OID"
FIELDS = [OID, "station", "date_time", "windspeed_kph", "winddirection", "windcardinal"]
CURRENT_MINUTES = 60
NEAR_KM = 50
MEANS = "newest reading from any station, New Zealand time"


def now():
    return datetime.now(timezone.utc)


def reading(row):
    a = row["attributes"]
    name, speed, where = text(a["station"]), number(a["windspeed_kph"]), arcgis.point(row)
    if not name:
        raise BadRecord("no station name")
    if speed is None or not 0 <= speed <= 400:
        raise BadRecord(f"no usable wind speed ({a['windspeed_kph']})")
    age = (now() - arcgis.moment(a["date_time"])).total_seconds() / 60
    if age < 0:
        raise BadRecord("reading time is in the future")
    degrees = number(a["winddirection"])
    degrees = degrees if degrees is not None and 0 <= degrees <= 360 else None  # -9999 means no reading
    return {"station": name, "current": age <= CURRENT_MINUTES, "wind_speed_kmh": speed, "direction_degrees": degrees,
            "direction": text(a["windcardinal"]) if degrees is not None else None, "measured_at": arcgis.nz(a["date_time"]),
            "minutes_old": max(0, round(age)), "latitude": round(where[1], 5) if where else None,
            "longitude": round(where[0], 5) if where else None}


def label(row):
    return text(row["attributes"].get("station")) or f"{OID} {row['attributes'].get(OID)}"


def wind(args):
    centre, radius = arcgis.spot(args, NEAR_KM)
    if centre and args.station is not None:
        raise SkillError(2, "use --station or --lat and --lon, not both")
    arcgis.describe(LAYER, FIELDS)
    rows, short = arcgis.read_all(LAYER, FIELDS, OID, geometry=True)
    known, skipped = arcgis.parse_rows(rows, reading, label)
    if not known:
        raise SkillError(6, "the wind layer has no stations")
    newest = max(known, key=lambda k: -k["minutes_old"])
    live = [k for k in known if k["current"]]
    silent = sorted((k for k in known if not k["current"]), key=lambda k: k["minutes_old"])
    notes = []
    if args.station is not None:
        names = [k["station"] for k in known] + [s["record"] for s in skipped]
        spelt = [n for n in names if arcgis.fold(n).replace(" ", "") == arcgis.fold(args.station).replace(" ", "")]  # St Albans, StAlbans
        wanted = arcgis.choose(spelt[0] if spelt else args.station, names, "station")
        found = [k for k in known if k["station"] in wanted]
        failed = [s for s in skipped if s["record"] in wanted]
        if failed and not found:
            raise SkillError(6, f"{failed[0]['record']} has no usable reading: {failed[0]['reason']}")
        for k in found:
            if not k["current"]:
                notes.append(f"NOT CURRENT: {k['station']} last reported on {k['measured_at'][:10]}. Do not use it for the wind now.")
    else:
        if not live:
            raise SkillError(5, f"no station has reported in the last {CURRENT_MINUTES} minutes. The newest reading is "
                                f"{newest['station']} at {newest['measured_at']}")
        found = live
        if silent:
            notes.append("Not reporting now, so left out: "
                         + ", ".join(f"{k['station']} (last {k['measured_at'][:10]})" for k in silent) + ".")
    if centre:
        for k in known:
            k["distance_km"] = None if k["latitude"] is None else arcgis.km(centre, (k["longitude"], k["latitude"]))
        for k in live:
            if k["distance_km"] is None:
                skipped.append({"record": k["station"], "reason": "missing position for distance search"})
        ranked = sorted((k for k in found if k["distance_km"] is not None), key=lambda k: k["distance_km"])
        found = [k for k in ranked if k["distance_km"] <= radius]
        closer = [k for k in silent if found and k["distance_km"] is not None and k["distance_km"] < found[0]["distance_km"]]
        for k in ranked + closer:
            k["distance_km"] = round(k["distance_km"], 1)
        if not found and ranked:
            notes.insert(0, f"No reporting station within {radius:g} km. The nearest is {ranked[0]['station']}, {ranked[0]['distance_km']} km away.")
        if closer:
            notes.insert(0, f"{closer[0]['station']} is closer ({closer[0]['distance_km']} km) but is not reporting now.")
    else:
        found = sorted(found, key=lambda k: k["station"])
    return arcgis.answer(found, source=LAYER, publisher=OWNER, licence=LICENCE, latest=newest["measured_at"], latest_data_means=MEANS,
                         skipped=skipped, short=short, notes=notes, current_means=f"measured in the last {CURRENT_MINUTES} minutes")


def line(r):
    away = f"{r['distance_km']} km away | " if "distance_km" in r else ""
    old = "" if r["current"] else "NOT CURRENT | "
    heading = "direction not recorded" if r["direction_degrees"] is None else f"{r['direction'] or ''} {r['direction_degrees']:g}\u00b0".strip()
    return f"{old}{away}{r['station']} | {r['wind_speed_kmh']:g} km/h | {heading} | measured {r['measured_at'][:16].replace('T', ' ')} NZ time"


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="station name, such as Rangiora")
    arcgis.spot_arguments(parser, NEAR_KM)
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.set_defaults(ask=wind)
    return arcgis.run(parser, argv, source=LAYER, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
