#!/usr/bin/env python3
"""Past flooding mapped by Horizons Regional Council."""
from __future__ import annotations

from datetime import date
import json
import math
import re

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

SERVICE = "https://services1.arcgis.com/VuN78wcRdq1Oj69W/ArcGIS/rest/services/NaturalHazards_ObservedFloodingExtent/FeatureServer"
ITEM = "e98fcfef8c0843d8ac567bc6b39ea8ff"
PUBLISHER = "Horizons Regional Council"
LICENCE = "CC BY 4.0, Horizons Regional Council"
PER_CALL = 10
# The region's boundary at 1 January 2025, simplified to about 2 km. Stats NZ, CC BY 4.0.
REGION = (
    (175.47, -40.69), (175.43, -40.75), (175.37, -40.73), (175.21, -40.76), (175.17, -40.71), (174.85, -40.63),
    (174.89, -40.62), (174.94, -40.5), (174.95, -40.24), (174.86, -40.13), (174.77, -40.07), (174.72, -40.07),
    (174.77, -39.85), (174.92, -39.75), (174.93, -39.68), (174.99, -39.67), (174.99, -39.54), (174.88, -39.44),
    (174.89, -39.36), (174.76, -39.29), (174.75, -39.23), (174.7, -39.21), (174.68, -39.13), (174.79, -39.06),
    (174.77, -38.99), (174.8, -38.97), (174.78, -38.92), (174.83, -38.91), (174.79, -38.82), (174.94, -38.75),
    (174.96, -38.66), (175.12, -38.62), (175.22, -38.64), (175.32, -38.55), (175.34, -38.58), (175.38, -38.57),
    (175.44, -38.49), (175.54, -38.47), (175.61, -38.49), (175.64, -38.55), (175.52, -38.75), (175.58, -38.83),
    (175.54, -38.86), (175.58, -38.91), (175.56, -38.99), (175.68, -38.98), (175.62, -39.08), (175.63, -39.16),
    (175.56, -39.28), (175.81, -39.3), (175.89, -39.21), (175.96, -39.18), (176.03, -39.08), (176.09, -39.13),
    (176.07, -39.21), (176.12, -39.22), (176.08, -39.26), (176.12, -39.33), (176.04, -39.38), (176.11, -39.38),
    (176.14, -39.48), (176.19, -39.51), (176.14, -39.58), (176.2, -39.67), (176.09, -40), (176.14, -40.03),
    (176.24, -40.03), (176.38, -40.16), (176.39, -40.38), (176.89, -40.49), (176.83, -40.62), (176.69, -40.69),
    (176.56, -40.81), (176.21, -40.66), (176.09, -40.67), (176.08, -40.72), (176.02, -40.71), (175.87, -40.78),
    (175.76, -40.77), (175.77, -40.7), (175.69, -40.7), (175.63, -40.75),
)
SLACK = 3000  # metres, wider than the simplification
# Every layer expected, with the fields that hold the council's notes on each shape.
KNOWN = {
    "1976 Observed Flooding Extent": (),
    "1988 Observed Flooding Extent": (),
    "1990/2004 Observed Flooding Extent - Whanganui": ("Event", "Source"),
    "1990 Observed Flooding Extent - Whanganui": ("Name_2",),
    "20001000 Observed Flooding Extent - Mangatainoka": (),
    "20040216 Observed Flooding Extent": ("Type_2", "Catchmt_1", "Catchmt_2"),
    "20050106 Observed Flooding Extent - Mana": (),
    "20051004 Observed Flooding Extent - SH57a": (),
    "20080108 Observed Flooding Extent - WaikawaManukau": (),
    "20100906 Observed Flooding Extent - MangahaoSH2": (),
    "20100918 Observed Flooding Extent - MakowhaiStream": (),
    "20131015 Observed Flooding Extent - Whangaehu": ("Catchment",),
    "20150620 Observed Flooding Extent": ("method", "Name"),
    "20230214 Observed Flooding Extent": ("status", "Type"),
    "20241014 Observed Flooding Extent - Feilding": (),
    "20251014 Observed Flooding Extent - Taumarunui": (),
    "20260216 Observed Flooding Extent - TeArakura": (),
    "Indicative Flooding Extents": ("TYPE", "SOURCE", "CREATED"),
    "20240216 Breach": (),
    "2024 Photo Data Limit": (),
}
PLACES = ("Catchmt_1", "Catchmt_2", "Catchment", "Name")
DOUBTFUL = re.compile(r"indicative|verified|proxy|in channel|slip|silt", re.I)
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
BREACH = ("The breach layer's name says 16 February 2024, but its points lie along the area flooded on "
          "16 February 2004. The year may be a typing error in the source.")
LIMITS = "Extents only: no depth, no building damage and no rating of future risk."


def in_region(lat: float, lon: float) -> bool:
    """Whether a point is inside the regional boundary, or close enough that the simple outline cannot say."""
    east, inside = math.cos(math.radians(lat)) * 111_320, False
    for (x1, y1), (x2, y2) in zip(REGION, REGION[1:] + REGION[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
        ax, ay, bx, by = (x1 - lon) * east, (y1 - lat) * 111_320, (x2 - lon) * east, (y2 - lat) * 111_320
        along = -(ax * (bx - ax) + ay * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
        along = min(1.0, max(0.0, along))
        if math.hypot(ax + along * (bx - ax), ay + along * (by - ay)) <= SLACK:
            return True
    return inside


def kind_of(name: str) -> str | None:
    """What a layer shows, or None when its name does not say."""
    for words, kind in (("Observed Flooding Extent", "observed"), ("Indicative Flooding", "indicative"),
                        ("Breach", "breach"), ("Photo Data Limit", "photo limit")):
        if words.lower() in name.lower():
            return kind
    return None


def layer_date(name: str) -> str | None:
    """The event date at the front of a layer name, no more exact than it is written."""
    found = re.match(r"(\d{4})(\d\d)(\d\d)\b", name)
    if found:
        year, month, day = map(int, found.groups())
        if day == 0 and 1 <= month <= 12:
            return f"{year}-{month:02}"
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    found = re.match(r"(\d{4})\b(?!/)", name)
    return found[1] if found else None


def label_date(label: str) -> str | None:
    """'17 Feb 2004' as a date and '10-11 March 1990' as an ISO interval."""
    found = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))? ([A-Za-z]+) (\d{4})", label)
    if not found or found[3][:3].lower() not in MONTHS:
        return None
    month = MONTHS.index(found[3][:3].lower()) + 1
    try:
        return "/".join(date(int(found[4]), month, int(day)).isoformat() for day in found.group(1, 2) if day)
    except ValueError:
        return None


class Map:
    """The layers as published now, and which of them can be searched."""

    def __init__(self):
        listed = arcgis.call(SERVICE + "/layers").get("layers")
        if not isinstance(listed, list) or not listed:
            raise SourceError("the service lists no layers")
        self.layers, self.unread, edits, names = {}, [], [], set()
        for info in listed:
            if info.get("serviceItemId") != ITEM:
                raise SourceError("the map now belongs to a different published item")
            name = " ".join(str(info.get("name")).split())
            names.add(name)
            kinds = {field.get("name"): str(field.get("type", "")).removeprefix("esriFieldType")
                     for field in info.get("fields") or []}
            oid = next((field for field, kind in kinds.items() if kind == "OID"), None)
            notes = KNOWN.get(name, ())
            missing = [field for field in notes if kinds.get(field) != ("Date" if field == "CREATED" else "String")]
            if kind_of(name) is None or oid is None or missing:
                self.unread.append(f"{name} ({'its fields changed' if kind_of(name) else 'purpose not known'})")
                continue
            edits.append(arcgis.moment((info.get("editingInfo") or {}).get("dataLastEditDate")))
            self.layers[info["id"]] = {"name": name, "kind": kind_of(name), "oid": oid, "notes": notes}
        self.unread += [f"{name} (no longer listed)" for name in KNOWN if name not in names]
        if not any(layer["kind"] == "observed" for layer in self.layers.values()):
            raise SourceError("no observed flooding layer could be read: " + ", ".join(self.unread)[:300])
        if None in edits or max(edits) > arcgis.now() + arcgis.timedelta(days=1):
            raise SourceError("the map states no usable edit time")
        self.edited = max(edits)

    def query(self, **params) -> dict:
        """Ask every readable layer at once. A layer the service leaves out joins ``unread``."""
        asked = [{"layerId": number, "where": "1=1", "outFields": ",".join((layer["oid"], *layer["notes"]))}
                 for number, layer in self.layers.items()]
        reply = []
        # All twenty layers in one address is longer than the server takes, and it answers HTTP 404.
        for start in range(0, len(asked), PER_CALL):
            some = json.dumps(asked[start:start + PER_CALL], separators=(",", ":"))
            part = arcgis.call(SERVICE + "/query", layerDefs=some, returnGeometry="false", **params).get("layers")
            if not isinstance(part, list):
                raise SourceError("the map service sent no layers")
            reply += part
        part = "count" if "returnCountOnly" in params else "features"
        kind = int if part == "count" else list
        answers = {entry.get("id"): entry for entry in reply if isinstance(entry.get(part), kind)}
        if not any(number in answers for number in self.layers):
            raise SourceError("the map service answered for none of the layers")
        for number, layer in self.layers.items():
            note = f"{layer['name']} (no answer)"
            if number not in answers and note not in self.unread:
                self.unread.append(note)
        return {number: answers[number] for number in self.layers if number in answers}


def parse(feature, layer) -> dict:
    row = feature["attributes"]
    if row.get(layer["oid"]) is None:
        raise ValueError("no record number")
    values = {name: arcgis.nz_date(row[name]) if name == "CREATED" else arcgis.text(row[name]) for name in layer["notes"]}
    when, event = layer_date(layer["name"]), None
    if "Event" in values:
        event = arcgis.required(values["Event"])
        when = label_date(event)
    evidence = [value for name, value in values.items() if value and name not in ("Event", "CREATED", *PLACES)]
    place = " / ".join(values[name] for name in PLACES if values.get(name)) or None
    return {"kind": layer["kind"], "event_date": when, "event_label": event, "layer": layer["name"],
            "place_label": place, "evidence": evidence, "source_created": values.get("CREATED")}


def point(chart: Map, args) -> list:
    """(layer, records, whether it was cut short) for the shapes that hold the point."""
    found = chart.query(**arcgis.near(args.lat, args.lon))
    return [(chart.layers[number], entry["features"], bool(entry.get("exceededTransferLimit")))
            for number, entry in found.items() if chart.layers[number]["kind"] != "photo limit"]


def around(chart: Map, args) -> list:
    """The same within a distance, asked layer by layer: the search across layers ignores a distance."""
    found = []
    stopped = None
    for number, layer in chart.layers.items():
        if layer["kind"] == "photo limit":
            continue
        try:
            if stopped:
                raise stopped
            rows = arcgis.read(f"{SERVICE}/{number}", layer["notes"], oid=layer["oid"], order=layer["oid"],
                               **arcgis.near(args.lat, args.lon, args.within))
            found.append((layer, rows.features, rows.partial))
        except (arcgis.nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            if isinstance(exc, arcgis.nzfetch.Blocked):  # do not keep asking a host that says no
                stopped = exc
            chart.unread.append(f"{layer['name']} (nearby search failed)")
    return found


def collect(found, relation: str, seen=frozenset()):
    """Grouped results, with the records met, the odd ones and the layers cut short."""
    totals, met, skipped = {}, set(), []
    for layer, features, _ in found:
        for feature in features:
            key = (layer["name"], feature["attributes"].get(layer["oid"]))
            if key in seen:
                continue
            met.add(key)
            try:
                record = parse(feature, layer)
            except arcgis.ODD_RECORD as exc:
                skipped.append({"record": key[1], "name": layer["name"], "reason": f"{type(exc).__name__}: {exc}"[:160]})
                continue
            same = json.dumps(record, sort_keys=True)
            totals.setdefault(same, {"relation": relation, **record, "mapped_shapes": 0})
            totals[same]["mapped_shapes"] += 1
    order = ["observed", "breach", "indicative"]
    results = sorted(totals.values(), key=lambda row: (row["layer"], row["source_created"] or "", str(row["evidence"])))
    results.sort(key=lambda row: row["event_date"] or "", reverse=True)
    return sorted(results, key=lambda row: order.index(row["kind"])), met, skipped, [layer["name"] for layer, _, cut in found if cut]


def answer(chart: Map, results, warnings, skipped=(), partial=False, **extra) -> Answer:
    if chart.unread:
        warnings = ["NOT read, so flooding shown there is missing from this answer: " + "; ".join(chart.unread) + ".", *warnings]
    return Answer(source_url=SERVICE, publisher=PUBLISHER, licence=LICENCE, results=results, edited=chart.edited,
                  edited_means="last change to the council's map, not a flood date", skipped=list(skipped),
                  partial=partial or bool(chart.unread), warnings=[*warnings, LIMITS], extra=extra)


def at(args) -> Answer:
    chart = Map()
    results, met, skipped, cut = collect(point(chart, args), "inside")
    if args.within:
        more, _, odd, short = collect(around(chart, args), "nearby", met)
        results, skipped, cut = results + more, skipped + odd, cut + short
    warnings = []
    if cut:
        warnings.append("The service cut these layers short: " + ", ".join(sorted(set(cut))) + ".")
    if skipped and not results:
        warnings.append("Flooding is mapped here, but its records could not be read. Look at the council's own map.")
    elif not results:
        if not in_region(args.lat, args.lon):
            raise InputError("that point is outside the Horizons (Manawatū-Whanganui) region, which is all this map covers")
        if not sum(entry["count"] for entry in chart.query(returnCountOnly="true").values()):
            raise SourceError("the map holds no flood records")
        where = f"within {args.within} m of" if args.within else "at"
        warnings.append(f"Horizons has no flooding mapped {where} this point. That is not proof it stayed dry.")
    if any(DOUBTFUL.search(note) for row in results for note in row["evidence"]):
        warnings.append("Some shapes carry notes that they are unverified, indicative or not ordinary flooding. See evidence.")
    if any(row["kind"] == "breach" for row in results):
        warnings.append(BREACH)
    return answer(chart, results, warnings, skipped, bool(cut),
                  location={"lat": args.lat, "lon": args.lon, "within_m": args.within or 0})


def layers(args) -> Answer:
    chart = Map()
    results = [{"layer": chart.layers[number]["name"], "kind": chart.layers[number]["kind"],
                "event_date": layer_date(chart.layers[number]["name"]) if chart.layers[number]["kind"] != "photo limit" else None,
                "searched": chart.layers[number]["kind"] != "photo limit", "shapes": entry["count"],
                "url": f"{SERVICE}/{number}"}
               for number, entry in chart.query(returnCountOnly="true").items()]
    if not sum(row["shapes"] for row in results):
        raise SourceError("the map holds no flood records")
    results.sort(key=lambda row: (row["event_date"] is None, row["event_date"] or row["layer"]))
    return answer(chart, results, [BREACH] if any(row["kind"] == "breach" for row in results) else [])


def line(row) -> str:
    if "searched" in row:
        return (f"{row['event_date'] or 'see layer name'} | {row['kind']} | {row['layer']} | {row['shapes']} shape(s)"
                + ("" if row["searched"] else " | not searched, shows only where photographs stop"))
    when = row["event_label"] or row["event_date"] or f"no flood date (record made {row['source_created'] or 'unknown'})"
    return (f"{row['relation']} | {row['kind']} | {when} | {row['layer']} | {row['place_label'] or 'no place label'} | "
            f"{'; '.join(row['evidence']) or 'no notes on evidence'} | {row['mapped_shapes']} shape(s)")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("at", help="past flooding mapped at one point")
    arcgis.add_point(one)
    one.add_argument("--within", type=arcgis.whole(1, 2000), metavar="METRES",
                     help="also report flooding and breaches this close to the point")
    one.set_defaults(run=at)
    two = sub.add_parser("layers", help="every map layer, with its event date")
    two.set_defaults(run=layers)
    for command in (one, two):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (SERVICE, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
