#!/usr/bin/env python3
"""Search Environment Canterbury's current gravel extraction consents."""
from datetime import datetime
import re

import arcgis
from arcgis import BadRecord, Parser, SkillError, fold, text

SERVICE = "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer"
OWNER = "Environment Canterbury"
LICENCE = "CC BY 3.0 NZ. Credit Environment Canterbury and Canterbury Maps."
OID = "OBJECTID"
# Older sites are points and newer ones areas. ECan says to use both together.
LAYERS = {"area": 41, "point": 7}
# Holder names, their contact numbers and free-text comments are in these layers too. They are never requested.
VOLUMES = {"max_site_volume_per_year": "MaxSiteVolumePerYear", "max_consent_volume_per_year": "MaxConsentVolumePerYear",
           "max_volume_over_consent_life": "MaxVolumeOverConsentLife"}
DATES = {"commenced": "fmDate", "expires": "Expires", "cease_excavation": "CeaseExcavationDate"}
FIELDS = [OID, "ConsentNo", "ConsentType", "ConsentStatus", "Location", "RiverLocationDesc", *DATES.values(), *VOLUMES.values(),
          "GIS_TerritorialAuthority", "GIS_Catchment", "LINK"]
STATUSES = {"active": "Issued - Active", "inactive": "Issued - Inactive", "application": "Application in Process"}
NEAR_KM = 5
VOLUME_NOTE = ("The register gives no unit for the volumes. They are limits, not amounts taken. Sites of one consent can share a volume, "
               "so never add them up. Values of 0 and -1 are treated as missing, an interpretation the register does not confirm.")


def volume(value):
    """Treat 0 and -1 as apparent placeholders."""
    if value is None or value in (0, -1):
        return None
    if value < 0:
        raise BadRecord("a volume is below zero")
    return arcgis.number(value)


def words(value):
    value = text(value)
    return None if value in ("0", "-1") else value


def site(shape):
    def read(row):
        a = row["attributes"]
        number = text(a["ConsentNo"])
        if not number:
            raise BadRecord("no consent number")
        status = text(a["ConsentStatus"])
        if status not in STATUSES.values():
            raise BadRecord("the consent status is not one this skill knows")
        link = text(a["LINK"])
        where = arcgis.point(row) if shape == "point" else None
        return {"consent": number, "consent_status": status, "consent_type": text(a["ConsentType"]), "site": words(a["RiverLocationDesc"]),
                "location": words(a["Location"]), "catchments": split(a["GIS_Catchment"]), "districts": split(a["GIS_TerritorialAuthority"]),
                **{key: arcgis.written(a[field]) for key, field in DATES.items()}, **{key: volume(a[field]) for key, field in VOLUMES.items()},
                "consent_url": re.sub(r"^http:", "https:", link) if link else None,
                "latitude": round(where[1], 6) if where else None, "longitude": round(where[0], 6) if where else None}
    return read


def split(value):
    return [re.sub(r"^\d+ - ", "", part.strip()) for part in (text(value) or "").split(",") if part.strip()]


def label(row):
    a = row["attributes"]
    return f"{text(a.get('ConsentNo')) or 'no number'} (OBJECTID {a.get(OID)})"


def merge(records):
    """One record per site. The same site is often mapped twice, as a point and an area or as several shapes."""
    sites = {}
    for shape, r in records:
        key = tuple(str(r[k]) for k in ("consent", "consent_status", "site", "location", *DATES, *VOLUMES))
        kept = sites.setdefault(key, {**r, "mapped_as": [], "mapped_shapes": 0})
        kept["mapped_shapes"] += 1
        if shape not in kept["mapped_as"]:
            kept["mapped_as"].append(shape)
        for name in ("catchments", "districts"):
            kept[name] = kept[name] + [v for v in r[name] if v not in kept[name]]
        if kept["latitude"] is None:
            kept["latitude"], kept["longitude"] = r["latitude"], r["longitude"]
    return list(sites.values())


def today():
    return datetime.now(arcgis.NZ).date().isoformat()


def names(records):
    found = list(dict.fromkeys(r["consent"] for r in records))
    return ", ".join(found[:12]) + (f" and {len(found) - 12} more" if len(found) > 12 else "")


def date_notes(records):
    now = today()
    active = [r for r in records if r["consent_status"] == STATUSES["active"]]
    stopped = [r for r in active if r["cease_excavation"] and r["cease_excavation"] < now]
    odd = [r for r in records if r["cease_excavation"] and r["commenced"] and r["cease_excavation"] < r["commenced"]]
    over = [r for r in active if r["expires"] and r["expires"] < now]
    other = [r for r in records if r["consent_status"] != STATUSES["active"]]
    return [f"Not active, so not a current right to dig: {names(other)}. See consent_status." if other else None,
            f"Marked active, but the date to stop digging has passed: {names(stopped)}." if stopped else None,
            f"Marked active, but the expiry date has passed: {names(over)}." if over else None,
            f"The date to stop digging is before the start date, so one of them is wrong: {names(odd)}." if odd else None]


def consents(args):
    arcgis.check_limit(args)
    centre, radius = arcgis.spot(args, NEAR_KM)
    if centre and args.district is not None:
        raise SkillError(2, "use --district or a point, not both")
    if args.river is not None:
        arcgis.search_words(args.river, "--river")
    if args.consent is not None and not re.fullmatch(r"(CRC)?\d{6}[A-Z]?(\.\d+)?", args.consent.strip().upper()):
        raise SkillError(2, "--consent must look like CRC231354")
    records, skipped, shorts = [], [], []
    for shape, layer in LAYERS.items():
        address = f"{SERVICE}/{layer}"
        arcgis.describe(address, FIELDS)
        rows, short = arcgis.read_all(address, FIELDS, OID, geometry=shape == "point", spatial=arcgis.around(centre, radius) if centre else None)
        good, bad = arcgis.parse_rows(rows, site(shape), label, allow_all_bad=True)
        records += [(shape, r) for r in good]
        skipped += bad
        shorts += [short] if short else []
    if skipped and not records:
        raise SkillError(6, "none of the returned gravel records could be read")
    known = merge(records)
    newest = max((r["commenced"] for r in known if r["commenced"] and r["commenced"] <= today()), default=None)
    found, notes = known, []
    if args.district is not None and known:
        wanted = arcgis.choose(args.district, [d for r in known for d in r["districts"]], "district")
        found = [r for r in found if wanted & set(r["districts"])]
    if args.river is not None:
        found = [r for r in found if arcgis.has_words(args.river, r["site"], r["location"], *r["catchments"])]
        for r in found:
            r["matched_by_catchment_only"] = not arcgis.has_words(args.river, r["site"], r["location"])
    if args.consent is not None:
        number = args.consent.strip().upper().removeprefix("CRC")
        found = [r for r in found if re.fullmatch(r"(CRC)?" + re.escape(number) + r"([A-Z]|\.\d+)?", r["consent"].upper())]
    if args.consent_status:
        found = [r for r in found if r["consent_status"] == STATUSES[args.consent_status]]
    if not found:
        notes.append("No gravel consent matches. That does not show that nobody may take gravel there.")
    if centre:
        notes.append(f"Searched within {radius:g} km of the point given.")
    found = sorted(found, key=lambda r: (not r.get("matched_by_catchment_only"), r["commenced"] or "", r["consent"], fold(r["site"])), reverse=True)
    wider = sum(bool(r.get("matched_by_catchment_only")) for r in found)
    if wider:
        notes.append(f"{wider} of the {len(found)} matching sites do not name it, and match only by their catchment. They come last.")
    shown, note = arcgis.cut(found, args)
    return arcgis.answer(shown, source=SERVICE, publisher=OWNER, licence=LICENCE, latest=newest, matched=len(found), skipped=skipped,
                         latest_data_means="newest start date among the consents read. The register has no update date",
                         short=" ".join(shorts) or None, consents_matched=len({r["consent"] for r in found}),
                         notes=(note, *notes, *date_notes(shown), VOLUME_NOTE if shown else None))


def line(r):
    amounts = [f"{words} {r[key]:,}" for key, words in (("max_site_volume_per_year", "site per year"), ("max_consent_volume_per_year", "consent per year"),
                                                        ("max_volume_over_consent_life", "consent life")) if r[key] is not None]
    wider = f" (matches by catchment: {', '.join(r['catchments'])})" if r.get("matched_by_catchment_only") else ""
    return (f"{r['consent']} | {r['site'] or r['location'] or 'site not described'}{wider} | {', '.join(r['districts']) or 'no district'} | {r['consent_status']} | "
            f"{r['consent_type'] or 'type not given'}\n  from {r['commenced'] or 'no date'}, stop digging {r['cease_excavation'] or 'no date'}, "
            f"expires {r['expires'] or 'no date'} | volume limits: {', '.join(amounts) or 'not given'}\n  {r['consent_url'] or 'no link'}")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p = sub.add_parser("consents", help="gravel consent sites, newest start date first", allow_abbrev=False)
    p.add_argument("--river", help="words in the site, location or catchment, such as 'Waimakariri'")
    p.add_argument("--district", help="district or city, such as Timaru or Selwyn")
    p.add_argument("--consent", help="consent number, such as CRC231354")
    p.add_argument("--status", dest="consent_status", choices=list(STATUSES), help="only this status (default: all three)")
    arcgis.spot_arguments(p, NEAR_KM)
    arcgis.limit_argument(p, 20)
    p.add_argument("--json", action="store_true", help="print JSON")
    p.set_defaults(ask=consents)
    return arcgis.run(parser, argv, source=SERVICE, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
