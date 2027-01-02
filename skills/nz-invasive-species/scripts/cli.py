#!/usr/bin/env python3
"""Read the New Zealand checklist of introduced and invasive species (GRIIS), published through GBIF."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
import zipfile

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

PAGE = "https://cloud.gbif.org/griis/resource?r=griis-new-zealand"
ARCHIVE = "https://cloud.gbif.org/griis/archive.do?r=griis-new-zealand"
NAMES = "https://api.gbif.org/v1/species/search"
BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"  # GBIF's own taxonomy, which holds the common names
HOSTS = {"cloud.gbif.org", "api.gbif.org"}
OWNER = "IUCN SSC Invasive Species Specialist Group (GRIIS), via GBIF"
LICENCE = "CC BY 4.0"
DOI = "10.48580/d3255"
TABLES = {
    "taxon.txt": ("id", "scientificName", "acceptedNameUsage", "kingdom", "phylum", "class", "order", "family",
                  "taxonRank", "taxonomicStatus", "taxonRemarks", "modified", "references"),
    "distribution.txt": ("id", "occurrenceStatus", "establishmentMeans", "pathway", "eventDate"),
    "speciesprofile.txt": ("id", "isInvasive", "habitat"),
}
RANKS = ("kingdom", "phylum", "class", "order", "family")
GROUPS = {"plants": "Plantae", "animals": "Animalia", "fungi": "Fungi", "birds": "Aves", "mammals": "Mammalia",
          "fish": "Actinopterygii", "insects": "Insecta", "frogs": "Amphibia", "reptiles": "Reptilia",
          "molluscs": "Mollusca", "crustaceans": "Malacostraca", "conifers": "Pinopsida"}
NAME_LIMIT, NAME_PAGES = 1000, 3
STALE_DAYS = 900
SCOPE = ("A scientific checklist, not a legal one. 'Invasive' is the checklist's own label. A species without it, or not listed, "
         "has not been shown to be harmless or absent. Biosecurity law and pest rules are set by MPI and regional councils.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def fold(text: str) -> str:
    """For comparing only: case, accents, apostrophes and punctuation no longer matter."""
    text = unicodedata.normalize("NFKD", re.sub("['`\u02bb\u02bc\u2018\u2019]", "", text or "")).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def species_key(name: str) -> str:
    """Genus plus epithet without its Latin ending, since sources differ on geminata and geminatum."""
    parts = fold(name).split()[:2]
    return parts[0] + " " + re.sub(r"(us|um|is|a|e)$", "", parts[1]) if len(parts) == 2 else ""


def known(value: str | None) -> str | None:
    value = " ".join(html.unescape(value or "").split())
    return None if value.casefold() in ("", "null") else value


def table(archive: zipfile.ZipFile, name: str) -> list[dict]:
    info = archive.getinfo(name)
    if info.file_size > 20_000_000:
        raise ValueError(f"{name} is unexpectedly large")
    text = archive.read(info).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE))
    missing = [c for c in TABLES[name] if not rows or c not in rows[0]]
    if missing:
        raise ValueError(f"{name} has no rows or lacks {', '.join(missing)}")
    return rows


def release(raw: bytes) -> dict:
    root = ET.fromstring(raw)
    version = re.search(r"/v([\d.]+)$", root.get("packageId") or "")
    published = " ".join((root.findtext("dataset/pubDate") or "").split())
    citation = next((" ".join(c.text.split()) for c in root.iter("citation") if c.text and "Global Register of Introduced" in c.text), None)
    if not version:
        raise ValueError("the release number is missing")
    return {"version": version[1], "published": date.fromisoformat(published).isoformat(), "citation": citation}


def read(raw: bytes) -> dict:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            tables = {name: table(archive, name) for name in TABLES}
            info = release(archive.read("eml.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError, UnicodeDecodeError, csv.Error) as exc:
        raise ValueError(f"the download is not the expected archive: {exc}") from exc
    where = {row["id"]: row for row in tables["distribution.txt"]}
    profile = {row["id"]: row for row in tables["speciesprofile.txt"]}
    repeated = {key for records in tables.values() for key, count in Counter(r["id"] for r in records).items() if count > 1}
    rows, skipped = [], []
    for number, taxon in enumerate(tables["taxon.txt"], 2):
        key, name = taxon["id"], known(taxon["scientificName"])
        # A row with too many or too few columns puts values under the wrong heading.
        partners = (taxon, where.get(key), profile.get(key))
        if not key or not name or key in repeated or any(not r or None in r or None in r.values() for r in partners):
            skipped.append(f"line {number} ({name or key})")
            continue
        habitat = known(profile[key]["habitat"])
        rows.append({
            "id": key,
            "scientific_name": name,
            "accepted_name": known(taxon["acceptedNameUsage"]),
            "name_status": known(taxon["taxonomicStatus"]),
            "invasive_label": known(profile[key]["isInvasive"]),
            "habitats": habitat.split("|") if habitat else [],
            "establishment": known(where[key]["establishmentMeans"]),
            "occurrence": known(where[key]["occurrenceStatus"]),
            "pathway": known(where[key]["pathway"]),
            "event_date": known(where[key]["eventDate"]),
            **{rank: known(taxon[rank]) for rank in RANKS},
            "rank": known(taxon["taxonRank"]),
            "remarks": known(taxon["taxonRemarks"]),
            "record_year": known(taxon["modified"]),
            "references": known(taxon["references"]),
        })
    if not rows:
        raise ValueError("no species record could be read")
    return {"rows": rows, "skipped": skipped, "release": info}


def common_names(term: str) -> tuple[list[dict], bool]:
    """GBIF's species whose common names contain the words asked for, and whether all of them were read."""
    found, offset, complete = [], 0, False
    while not complete and offset < NAME_LIMIT * NAME_PAGES:
        query = urlencode({"q": term, "qField": "VERNACULAR", "datasetKey": BACKBONE, "limit": NAME_LIMIT, "offset": offset})
        reply = nzfetch.fetch_json(f"{NAMES}?{query}", allowed_hosts=HOSTS, timeout=30)
        if not isinstance(reply, dict) or not isinstance(reply.get("results"), list) or not isinstance(reply.get("endOfRecords"), bool):
            raise ValueError("GBIF's common-name search changed")
        for item in reply["results"]:
            name = item.get("canonicalName") or ""
            labels = [v.get("vernacularName") or "" for v in item.get("vernacularNames") or []]
            exact = [v for v in labels if fold(v) == fold(term)]
            part = [v for v in labels if f" {fold(term)} " in f" {fold(v)} "]
            if len(name.split()) >= 2 and (exact or part):
                found.append({"name": name, "common": (exact or part)[0], "exact": bool(exact)})
        complete = reply["endOfRecords"]
        offset += NAME_LIMIT
    return sorted(found, key=lambda f: not f["exact"]), complete


def without_author(name: str | None) -> str:
    """'Pinus nigra subsp. laricio Maire' without 'Maire': names are lower case after the genus, authors are not."""
    first, *rest = (name or "").split() or [""]
    kept = [first]
    for word in rest:
        if not re.match(r"[a-z\u00d7]", word):
            break
        kept.append(word)
    return " ".join(kept)


def search(term: str, rows: list[dict], meta: dict) -> list[dict]:
    asked = fold(term).split()
    if len("".join(asked)) < 3:
        raise InputError("give at least three letters of a name")
    chosen, whole = [], []
    for row in rows:
        names = fold(f"{row['scientific_name']} {without_author(row['accepted_name'])}").split()
        if all(any(n.startswith(w) for n in names) for w in asked):
            chosen.append(dict(row, matched_on="scientific name"))
            if all(w in fold(row["scientific_name"]).split() for w in asked):
                whole.append(chosen[-1])
    if whole:
        return chosen
    # Part of a scientific name may also be a common name: "rat" begins Rattus but "cat" begins no cat.
    meta["common_name_source"] = NAMES
    try:
        hits, complete = common_names(term)
    except (nzfetch.FetchError, ValueError) as exc:
        if not chosen:
            raise
        meta["partial"] = True
        meta["warnings"].append(f"Matched on part of a scientific name only. The common-name lookup at GBIF failed: {exc}")
        return chosen
    by_key: dict[str, list[dict]] = {}
    for row in rows:
        for key in {species_key(row["scientific_name"]), species_key(row["accepted_name"] or "")}:
            by_key.setdefault(key, []).append(row)
    common = {}
    for hit in hits:
        for row in by_key.get(species_key(hit["name"]), []):
            common.setdefault(row["id"], dict(row, matched_on=f"GBIF common name '{hit['common']}'", common_name_exact=hit["exact"]))
    chosen = list(common.values()) + [r for r in chosen if r["id"] not in common]
    if common:
        meta["warnings"].append("Some or all matches come from GBIF's common names, which can cover several species. Check the scientific name.")
    if not complete:
        meta["partial"] = True
        meta["warnings"].append(f"GBIF has over {NAME_LIMIT * NAME_PAGES} species with that common name and not all were checked, "
                                "so a listed species may be missing here. Search by scientific name.")
    elif not chosen:
        names = list(dict.fromkeys(h["name"] for h in hits))[:8]
        meta["warnings"].append("Not found on this checklist. "
                                + (f"GBIF uses that common name for: {'; '.join(names)}. None is listed." if names
                                   else "GBIF knows no species by that common name. Try the scientific name.")
                                + " Absence here does not show a species is harmless or not in New Zealand.")
    return chosen


def select(args: argparse.Namespace, rows: list[dict]) -> list[dict]:
    if args.taxon is not None:
        wanted = fold(GROUPS.get(fold(args.taxon), args.taxon))
        if not wanted or not any(fold(r[k] or "") == wanted for r in rows for k in RANKS):
            raise InputError(f"unknown group {args.taxon!r}. Use a kingdom, phylum, class, order or family on the checklist, or one of: {', '.join(GROUPS)}")
        rows = [r for r in rows if any(fold(r[k] or "") == wanted for k in RANKS)]
    if args.habitat is not None:
        habitats = sorted({h for r in rows for h in r["habitats"]} | {"terrestrial", "freshwater", "marine", "brackish", "host"})
        if fold(args.habitat) not in habitats:
            raise InputError(f"unknown habitat {args.habitat!r}. The checklist uses: {', '.join(habitats)}")
        rows = [r for r in rows if fold(args.habitat) in r["habitats"]]
    if args.label == "invasive":
        rows = [r for r in rows if r["invasive_label"] == "invasive"]
    elif args.label == "unlabelled":
        rows = [r for r in rows if r["invasive_label"] != "invasive"]
    return rows


def answer(args: argparse.Namespace, data: dict, today: date) -> dict:
    info, rows = data["release"], data["rows"]
    meta = provenance(PAGE, OWNER, licence=LICENCE, latest_data=info["published"])
    meta.update(download_url=ARCHIVE, checklist_version=info["version"], citation=info["citation"], doi=DOI, scope=SCOPE,
                timezone="Dates are calendar dates as published", total_on_checklist=len(rows) + len(data["skipped"]),
                partial=bool(data["skipped"]), skipped_count=len(data["skipped"]), skipped=data["skipped"][:20], warnings=[])
    age = (today - date.fromisoformat(info["published"])).days
    if age > STALE_DAYS:
        meta["warnings"].append(f"This release is {age} days old.")
    if data["skipped"]:
        meta["warnings"].append(f"{len(data['skipped'])} record(s) could not be read and are left out. See skipped.")
    if args.command == "summary":
        habitats = sorted({h for r in rows for h in r["habitats"]})
        results = [{
            "species_records": len(rows),
            "labelled_invasive": sum(r["invasive_label"] == "invasive" for r in rows),
            "no_label": sum(r["invasive_label"] is None for r in rows),
            "by_kingdom": {k: sum((r["kingdom"] or "not stated") == k for r in rows) for k in sorted({r["kingdom"] or "not stated" for r in rows})},
            "by_habitat": {h: sum(h in r["habitats"] for r in rows) for h in habitats},
            "habitat_note": "A species with several habitats counts under each.",
        }]
        return result_envelope(results, meta)
    chosen = search(args.name, rows, meta) if args.command == "search" else select(args, rows)
    chosen.sort(key=lambda r: ({True: 0, False: 1}.get(r.get("common_name_exact"), 2), r["scientific_name"].casefold()))
    page = chosen[args.offset:args.offset + args.limit]
    if args.offset and not page:
        raise InputError(f"--offset {args.offset} is past the last of {len(chosen)} matches")
    more = args.offset + len(page) < len(chosen)
    meta.update(matched=len(chosen), returned=len(page), offset=args.offset, next_offset=args.offset + len(page) if more else None)
    if more:
        meta["warnings"].append(f"Showing {len(page)} of {len(chosen)}. Continue with --offset {args.offset + len(page)}.")
    return result_envelope(page, meta)


def show(data: dict) -> None:
    meta = data["meta"]
    print(f"GRIIS New Zealand checklist v{meta['checklist_version']}, published {meta['latest_data']} | {LICENCE} | retrieved {meta['retrieved_at']}")
    print(PAGE)
    for row in data["results"]:
        if "species_records" in row:
            print(json.dumps(row, ensure_ascii=False, indent=2))
            continue
        label = row["invasive_label"] or "no invasive label"
        print(f"- {row['scientific_name']} ({row['family'] or row['kingdom']}): {label}, {row['establishment'] or 'origin not stated'}, "
              f"habitat {', '.join(row['habitats']) or 'not stated'}")
        extra = [f"accepted name {row['accepted_name']}" if row["name_status"] != "ACCEPTED" else "", f"name status {row['name_status']}"
                 if row["name_status"] != "ACCEPTED" else "", row["remarks"] or "", row.get("matched_on", "") if "GBIF" in row.get("matched_on", "") else ""]
        if any(extra):
            print("    " + ". ".join(e for e in extra if e))
    if "matched" in meta:
        print(f"{meta['returned']} shown of {meta['matched']} matching, {meta['total_on_checklist']} on the checklist")
    print("\n".join([*meta["warnings"], *meta["skipped"], SCOPE]))


def count(least: int, most: int):
    def convert(value: str) -> int:
        if not re.fullmatch(r"\d{1,6}", value) or not least <= int(value) <= most:
            raise argparse.ArgumentTypeError(f"use a whole number from {least} to {most}")
        return int(value)
    return convert


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    find = sub.add_parser("search", help="look one species up by scientific or common name", allow_abbrev=False)
    find.add_argument("name", help="scientific name or part of one, or an English common name")
    many = sub.add_parser("list", help="list species by label, habitat or group", allow_abbrev=False)
    many.add_argument("--label", choices=("invasive", "unlabelled", "any"), default="any", help="the checklist's invasive label")
    many.add_argument("--habitat", help="terrestrial, freshwater, marine, brackish or host")
    many.add_argument("--taxon", help="birds, fish, plants and so on, or any kingdom to family name")
    whole = sub.add_parser("summary", help="release details and counts", allow_abbrev=False)
    for command in (find, many):
        command.add_argument("--limit", type=count(1, 1000), default=50, help="records to return, 1 to 1000 (default 50)")
        command.add_argument("--offset", type=count(0, 100000), default=0, help="records to skip")
    for command in (find, many, whole):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        if args.command == "search" and len(fold(args.name)) < 3:
            raise InputError("give at least three letters of a name")
        raw, _, _ = nzfetch.fetch_bytes(ARCHIVE, allowed_hosts=HOSTS, timeout=30, max_bytes=20_000_000, expect_json=False, same_page=True)
        data = answer(args, read(raw), nztime.now().date())
    except (nzfetch.FetchError, ValueError) as exc:
        wait = None
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.Blocked):
            code, message, wait = 4, f"network error: {exc}", exc.retry_after
        elif isinstance(exc, nzfetch.UnexpectedReply):
            code, message = 6, f"The source has moved or changed: {exc}"
        elif isinstance(exc, nzfetch.FetchError):
            code, message, wait = 5, f"network error: {exc}", exc.retry_after
        else:
            code, message = 6, f"The checklist could not be read, so nothing is known about any species: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(PAGE, OWNER, licence=LICENCE), retry_after=wait), ensure_ascii=False, indent=2))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        show(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
