"""Questions to one Department of Conservation dataset on GBIF. The DOC skills in this set each carry the same copy."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import gbif
from provenance import provenance, result_envelope

PUBLISHER = "Department of Conservation, through GBIF"
STATUS = {"DETECTED": "detected", "NOT_DETECTED": "not detected"}


def filters(item, species=True):
    item.add_argument("--place", help="reserve, park or conservation area, or the start of its name")
    item.add_argument("--region", help="DOC region, such as Eastern South Island")
    if species:
        item.add_argument("--species", help="scientific or common name")
    item.add_argument("--year", help="a year, or a range such as 2020-2026")


def years(text):
    found = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", text)
    first, last = (int(found[1]), int(found[2] or found[1])) if found else (0, 0)
    if not 2000 <= first <= last <= date.today().year + 1:
        raise gbif.InputError("--year is a year such as 2026, or a range such as 2020-2026, up to now")
    return f"{first},{last}" if first != last else str(first)


def question(args, base, kingdom):
    """The filters as GBIF takes them, and how each one was read."""
    params, read = list(base), {}
    for name, field, more in (("place", "locality", " Use the places command to list them."), ("region", "stateProvince", "")):
        if getattr(args, name):
            read[name + "s"] = gbif.choose(getattr(args, name), gbif.values(base, field), name, more)
            params += [(field, value) for value in read[name + "s"]]
    if getattr(args, "species", None):
        keys, read["species"] = gbif.taxon(args.species, (kingdom,), base=base,
                                          more=" Use the species command to list the names in this dataset.")
        params += [("taxonKey", key) for key in keys]
    if args.year:
        params.append(("year", years(args.year)))
        read["years"] = args.year
    return params, read


def common(record, key):
    """The parts every DOC record shares. Coordinates and people are left out."""
    if record.get("datasetKey") != key:
        raise ValueError("The record belongs to another dataset")
    taken = record.get("eventDate") or ""
    moment = datetime.fromisoformat(taken)
    if moment.tzinfo is not None:
        import nztime
        moment = moment.astimezone(nztime.NZ)
    offset = re.search(r"([+-]\d\d):?(\d\d)$", record.get("eventTime") or "")
    if moment.hour or moment.minute or moment.second:
        observed = moment.isoformat() + (f"{offset[1]}:{offset[2]}" if offset and moment.tzinfo is None else "")
    else:
        observed = moment.date().isoformat()  # DOC gives midnight when it has no time
    # GBIF turns a status it cannot read into "detected". This issue marks those records.
    unread = "OCCURRENCE_STATUS_UNPARSABLE" in (record.get("issues") or [])
    return {"observed": observed, "place": record.get("locality"), "region": record.get("stateProvince"), "doc_district": record.get("county"),
            "island": record.get("island"), "recorded_as": None if unread else STATUS.get(record.get("occurrenceStatus")),
            "gbif_record": gbif.address(f"occurrence/{record['key']}")}


def newest(params, by_year):
    """The date of the newest matching record."""
    if not by_year:
        return None
    year = max(by_year)
    days = gbif.search([p for p in params if p[0] != "year"] + [("year", year)], facets=("startDayOfYear",))[2]["startDayOfYear"]
    return (date(int(year), 1, 1) + timedelta(days=max(map(int, days)) - 1)).isoformat() if days else year


def about(url, key, warnings, **facts):
    """Meta with the dataset's own licence, version and citation."""
    try:
        source = gbif.dataset(key)
    except (gbif.nzfetch.FetchError, ValueError) as exc:
        source = None
        warnings.append(f"The dataset's licence and citation could not be read: {exc}")
    meta = provenance(url, PUBLISHER, licence=(source or {}).get("licence"), latest_data=facts.pop("latest", None))
    meta.update(facts, dataset=source, partial=bool(warnings), warnings=warnings)
    return meta


def records(args, key, base, kingdom, build, counts=(), count_extra=None, notice=""):
    """Matching records, newest first, with totals for everything that matches."""
    gbif.check_page(args)
    params, read = question(args, base, kingdom)
    _, total, facets = gbif.search(params, facets=("year", "occurrenceStatus", *counts))
    if args.offset and args.offset >= total:
        raise gbif.InputError(f"--offset {args.offset} is past the {total} matching records")
    warnings, skipped, rows = [], [], []
    small = total <= gbif.MOST  # few enough to read them all and put the newest first
    wanted, start = (gbif.MOST, 0) if small else (args.limit, args.offset)
    found = []
    if total:
        found, current_total, _ = gbif.search(params, wanted, start)
        if current_total != total:
            raise ValueError("GBIF's total changed between the count and the records. Try again.")
    for record in found:
        try:
            rows.append(build(record))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append({"gbif_id": record.get("key"), "reason": str(exc)[:120]})
    if found and not rows:
        raise ValueError("None of the matching records could be read")
    end = args.offset + args.limit
    latest = None
    available = len(rows) if small else total
    if small and rows:
        rows.sort(key=lambda r: r["observed"], reverse=True)
        latest = rows[0]["observed"][:10]
        rows = rows[args.offset:end]
    if skipped:
        warnings.append(f"{len(skipped)} records could not be read")
    try:
        latest = latest or newest(params, facets["year"])
    except (gbif.nzfetch.FetchError, ValueError) as exc:
        warnings.append(f"The newest date could not be read: {exc}")
    tally = {STATUS.get(k, k): v for k, v in facets["occurrenceStatus"].items()}
    if small and not count_extra:
        for record in found:
            if "OCCURRENCE_STATUS_UNPARSABLE" in (record.get("issues") or []):
                label = STATUS.get(record.get("occurrenceStatus"))
                if tally.get(label):
                    tally[label] -= 1
                    if not tally[label]:
                        del tally[label]
                    tally["unknown"] = tally.get("unknown", 0) + 1
    extra = count_extra(params, tally, facets) if count_extra and total else {}
    meta = about(gbif.address("occurrence/search", [*params, ("limit", wanted), ("offset", start)]), key, warnings, latest=latest, read_as=read,
                 matching=total, returned=len(rows), next_offset=end if end < available else None, order="newest first" if small else "newest year first",
                 records_by_year=dict(sorted(facets["year"].items(), reverse=True)), records_by_status=tally, **extra,
                 time_zone="Pacific/Auckland", skipped=len(skipped), skipped_records=skipped,
                 notice=notice + ("" if total else " No records match. That does not mean nothing is there, only that this dataset has no record."))
    return result_envelope(rows, meta)


def names(args, key, base, kingdom, field, label, text=None):
    """The values in use for one field, with their numbers of records."""
    params, read = question(args, base, kingdom)
    found = gbif.values(params, field)
    if text:
        want = f" {gbif.plain(text)}"
        found = {n: c for n, c in found.items() if want in f" {gbif.plain(n)}"}
    rows = [{label: name, "records": count} for name, count in found.items()]
    return result_envelope(rows, about(gbif.address("occurrence/search", [*params, ("facet", field), ("limit", 0)]), key, [], read_as=read,
                                       notice="records is the number of DOC records, not of plants, animals or visits."
                                       + ("" if rows else f" No {label.replace('_', ' ')} in this dataset fits.")))


def header(info):
    print(f"{PUBLISHER} | {info['source_url']} | retrieved {info['retrieved_at']}")
    for line in info["warnings"]:
        print("PARTIAL:", line)
    print(info["notice"])
    for name, value in info["read_as"].items():
        print(f"{name}: " + (f"{value['asked']}, read as {'; '.join(value['names'])} ({value['read_as']})" if isinstance(value, dict) else value if isinstance(value, str) else "; ".join(value)))
    if "matching" in info:
        tally = ", ".join(f"{count} {name}" for name, count in info["records_by_status"].items())
        print(f"{info['matching']} records ({tally or 'none'}), newest {info.get('latest_data') or 'not known'}. {info['returned']} shown, {info['order']}")
        if info["records_by_year"]:
            print("By year: " + ", ".join(f"{year} {count}" for year, count in info["records_by_year"].items()))


def footer(info):
    if info.get("next_offset"):
        print(f"More: --offset {info['next_offset']}")
    if info["dataset"]:
        print("Cite:", info["dataset"]["citation"])
