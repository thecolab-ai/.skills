#!/usr/bin/env python3
"""Find preserved specimens at Te Papa and Auckland Museum."""
from __future__ import annotations

import sys

import gbif
from provenance import provenance, result_envelope

PUBLISHER = "Te Papa and Auckland Museum, through GBIF"
# Each museum as GBIF knows it: the holder of the specimen, and the publisher of the record.
# Other publishers list a few of the same specimens under numbers that are not the museum's own.
MUSEUMS = {
    "Te Papa": ("2749cf1e-60d9-4b03-9c71-3763632b8f78", "afae4f45-b85e-4a0e-9d93-f30f044e8140"),
    "Auckland Museum": ("0436dd49-160f-4a02-9df1-cdcfe3aab497", "32e82a64-c9b4-4b2f-9fbd-d446309b973f"),
}


def base(*museums):
    return [("institutionKey", MUSEUMS[m][0]) for m in museums] + [("publishingOrg", MUSEUMS[m][1]) for m in museums] + [("basisOfRecord", "PRESERVED_SPECIMEN")]


def specimen(record, museum):
    if (record.get("institutionKey"), record.get("publishingOrgKey")) != MUSEUMS[museum]:
        raise ValueError("The record belongs to another institution")
    number = record.get("catalogNumber")
    if not number:
        raise ValueError("The record has no catalogue number")
    return {
        "museum": museum, "catalogue_number": number, "scientific_name": record.get("scientificName"),
        "accepted_name": record.get("acceptedScientificName"), "rank": (record.get("taxonRank") or "").lower() or None,
        "family": record.get("family"), "type_status": [t.strip() for t in (record.get("typeStatus") or "").split("|") if t.strip()],
        "collected": record.get("eventDate"), "country": record.get("country"), "collection_code": record.get("collectionCode"),
        "preparation": record.get("preparations"), "museum_page": record.get("references"),
        "record_changed": (record.get("modified") or "")[:10] or None, "indexed": (record.get("lastCrawled") or "")[:10] or None,
        "licence": gbif.licence(record.get("license")), "dataset_key": record["datasetKey"], "gbif_record": gbif.address(f"occurrence/{record['key']}"),
    }


def selected(museum):
    return list(MUSEUMS) if museum == "both" else [{"tepapa": "Te Papa", "auckland": "Auckland Museum"}[museum]]


def answer(args, params, extra):
    """Ask each museum separately, so that one museum's many records do not hide the other's."""
    chosen = selected(args.museum)
    results, museums, skipped, warnings, failure = [], [], [], [], None
    for museum in chosen:
        try:
            rows, total, _ = gbif.search(base(museum) + params, args.limit, args.offset)
        except (gbif.nzfetch.FetchError, ValueError) as exc:
            failure = exc
            museums.append({"museum": museum, "matching": None, "returned": 0, "next_offset": None})
            warnings.append(f"{museum} could not be searched: {exc}")
            continue
        good = []
        for row in rows:
            try:
                good.append(specimen(row, museum))
            except (ValueError, KeyError, AttributeError) as exc:
                skipped.append({"museum": museum, "gbif_id": row.get("key"), "reason": str(exc)[:120]})
        end = args.offset + args.limit
        museums.append({"museum": museum, "matching": total, "returned": len(good), "next_offset": end if end < total else None})
        results += good
    if skipped and not results:
        raise ValueError("None of the specimen records could be read")
    if failure and len(warnings) == len(chosen):
        raise failure
    counts = [m["matching"] for m in museums if m["matching"] is not None]
    if args.offset and not results and all(args.offset >= c for c in counts) and any(counts):
        raise gbif.InputError(f"--offset {args.offset} is past the last matching specimen")
    datasets = []
    for key in dict.fromkeys(r["dataset_key"] for r in results):
        try:
            datasets.append({"dataset_key": key, **gbif.dataset(key)})
        except (gbif.nzfetch.FetchError, ValueError) as exc:
            warnings.append(f"The citation of dataset {key} could not be read: {exc}")
    if skipped:
        warnings.append(f"{len(skipped)} records could not be read")
    source = gbif.address("occurrence/search", [*base(*chosen), *params, ("limit", args.limit), ("offset", args.offset)])
    meta = provenance(source, PUBLISHER, latest_data=max((d["published"] for d in datasets if d.get("published")), default=None))
    meta.update(museums=museums, **extra, partial=bool(warnings), warnings=warnings, skipped=len(skipped), skipped_records=skipped, datasets=datasets,
                notice="Only specimens the museums have put on GBIF are listed. A museum can hold specimens that are not here."
                + ("" if results or warnings else " No listed specimen matches."))
    return result_envelope(results, meta)


def named(text, museum="both"):
    keys, read = gbif.taxon(text, base(*selected(museum)))
    return [("taxonKey", k) for k in keys], read


def search(args):
    gbif.check_page(args)
    params, read = named(args.name, args.museum)
    return answer(args, params, {"name": read})


def accession(args):
    gbif.check_page(args)
    number = "".join(args.number.split()).upper()
    return answer(args, [("catalogNumber", number)], {"catalogue_number": number})


def types(args):
    gbif.check_page(args)
    kinds = gbif.search(base(*MUSEUMS), facets=("typeStatus",))[2]["typeStatus"]
    kind = [k for k in kinds if gbif.plain(k) == gbif.plain(args.kind)]
    if not kind:
        raise gbif.InputError(f"No type status fits {args.kind!r}. Use one of: {'; '.join(kinds)}")
    params, read = named(args.name, args.museum) if args.name else ([], None)
    return answer(args, [("typeStatus", kind[0]), *params], {"type_status": kind[0], "name": read})


def collections(_args):
    rows, warnings, failure = [], [], None
    for museum in MUSEUMS:
        try:
            _, total, facets = gbif.search(base(museum), facets=("datasetKey",))
            if sum(facets["datasetKey"].values()) != total:
                raise ValueError("Dataset counts disagree with the museum total")
        except (gbif.nzfetch.FetchError, ValueError) as exc:
            failure = exc
            warnings.append(f"{museum} could not be searched: {exc}")
            continue
        for key, count in facets["datasetKey"].items():
            try:
                rows.append({"museum": museum, "specimens_on_gbif": count, "dataset_key": key, **gbif.dataset(key)})
            except (gbif.nzfetch.FetchError, ValueError) as exc:
                failure = exc
                warnings.append(f"Dataset {key} at {museum} could not be read: {exc}")
    if not rows and failure:
        raise failure
    meta = provenance(gbif.address("occurrence/search", [*base(*MUSEUMS), ("facet", "datasetKey"), ("limit", 0)]), PUBLISHER,
                      latest_data=max((r["published"] for r in rows if r["published"]), default=None))
    meta.update(partial=bool(warnings), warnings=warnings,
                notice="Counts are records on GBIF, not everything a museum holds.")
    return result_envelope(rows, meta)


def build_parser():
    parser = gbif.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=gbif.Parser)
    item = sub.add_parser("search", help="specimens of a species, genus or family", allow_abbrev=False)
    item.add_argument("name", help="scientific or common name")
    gbif.options(item, search)
    item = sub.add_parser("accession", help="the specimen with this catalogue number", allow_abbrev=False)
    item.add_argument("number")
    gbif.options(item, accession)
    item = sub.add_parser("types", help="type specimens", allow_abbrev=False)
    item.add_argument("name", nargs="?", help="scientific or common name")
    item.add_argument("--kind", default="Holotype", help="Holotype (default), Paratype, Lectotype and so on")
    gbif.options(item, types)
    for item in sub.choices.values():
        item.add_argument("--museum", choices=("tepapa", "auckland", "both"), default="both")
    item = sub.add_parser("collections", help="the collections each museum has on GBIF", allow_abbrev=False)
    item.set_defaults(run=collections)
    for item in sub.choices.values():
        item.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def run(argv):
    return gbif.run(build_parser, argv, PUBLISHER)


def show(result):
    info = result["meta"]
    print(f"{PUBLISHER} | {info['source_url']} | retrieved {info['retrieved_at']}")
    for line in info["warnings"]:
        print("PARTIAL:", line)
    print(info["notice"])
    if info.get("name"):
        print(f"{info['name']['asked']} read as a {info['name']['read_as']}: {'; '.join(info['name']['names'])}")
    for row in info.get("museums", []):
        more = f", more with --offset {row['next_offset']}" if row["next_offset"] else ""
        print(f"{row['museum']}: {'not known' if row['matching'] is None else row['matching']} matching, {row['returned']} shown{more}")
    for row in result["results"]:
        if "catalogue_number" in row:
            parts = [row["museum"], row["catalogue_number"], row["scientific_name"] or "name not matched by GBIF", ", ".join(row["type_status"]),
                     f"collected {row['collected']}" if row["collected"] else "no collection date", row["country"], row["museum_page"] or row["gbif_record"]]
        else:
            parts = [row["museum"], row["title"], f"{row['specimens_on_gbif']} on GBIF", f"published {row['published']}", row["licence"], f"DOI {row['doi']}"]
        print(" | ".join(filter(None, parts)))
    for row in info.get("datasets", []):
        print(f"Cite: {row['citation']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return gbif.main(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
