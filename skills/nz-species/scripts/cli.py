#!/usr/bin/env python3
"""New Zealand threat status and nearby species records. Read-only: GET requests only."""
from __future__ import annotations

import argparse
import difflib
import gzip
import json
import math
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from datetime import date
from functools import lru_cache
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

NZTCS = "https://nztcs.org.nz"
GBIF = "https://api.gbif.org/v1/occurrence/search"
HOSTS = ("nztcs.org.nz", "api.gbif.org")
SNAPSHOT = HERE.parent / "data" / "nztcs-current.json.gz"
NZTCS_PUBLISHER = "Department of Conservation, New Zealand Threat Classification System"
NZTCS_LICENCE = "CC BY 4.0; attribute the Department of Conservation and give the retrieval date"
GBIF_PUBLISHER = "GBIF.org and its data publishers"
FACET_PAGE = 1000  # GBIF never returns more than this many facet values at once
MIN_RADIUS_KM = 5.0
VAGUE_METRES = 10_000  # iNaturalist hides threatened species behind a position error of about 27 km

# How a plain group name maps to NZTCS (report name or class) and to GBIF taxon keys.
GROUPS: dict[str, dict[str, Any]] = {
    "birds": {"class": ("Aves",), "gbif": (212,)},
    "reptiles": {"class": ("Reptilia",), "gbif": (11592253, 11569602)},
    "frogs": {"class": ("Amphibia",), "gbif": (131,)},
    "bats": {"report": "Bats", "gbif": (734,)},
    "marine-mammals": {"report": "Marine Mammals"},
    "freshwater-fish": {"report": "Freshwater fishes"},
    "sharks-rays": {"report": "Chondrichthyans"},
    "plants": {"report": "Vascular plants", "gbif": (7707728,)},
    "mosses": {"report": "Mosses", "gbif": (35,)},
    "liverworts": {"report": "Hornworts and liverworts", "gbif": (9,)},
    "lichens": {"report": "Lichens"},
    "fungi": {"kingdom": ("Fungi",), "gbif": (5,)},
    "seaweeds": {"report": "Macroalgae"},
    "insects": {"class": ("Insecta",), "gbif": (216,)},
    "spiders": {"report": "Spiders", "gbif": (1496,)},
    "land-snails": {"report": "Terrestrial Gastropoda"},
    "earthworms": {"report": "Earthworms"},
    "freshwater-invertebrates": {"report": "Freshwater invertebrates"},
    "marine-invertebrates": {"report": "Marine invertebrates"},
}


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def scientific(name: str) -> str | None:
    """'Petroica macrocephala macrocephala (Gmelin, 1789)' -> 'Petroica macrocephala macrocephala'."""
    match = re.match(r"([A-Z][a-zë]+)(?:\s+\([A-Z][a-z]+\))?((?:\s+(?:subsp\.|var\.|f\.|×|[a-zë-]{2,}(?=\s|$)))*)", name.strip())
    if not match:
        return None
    parts = [p for p in match.group(2).split() if p not in ("subsp.", "var.", "f.", "×", "sp", "aff", "cf", "ex", "de", "and")]
    return " ".join([match.group(1), *parts])


def fetch(url: str) -> Any:
    """Every request this skill makes. GET only: NZTCS mixes write calls into the same address family."""
    try:
        return json_reply.fetch_json(url, timeout=30, method="GET", allowed_hosts=HOSTS)
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: blocked: {exc}") from exc
    except (json_reply.UnreadableReply, nzfetch.ResponseTooLarge) as exc:
        raise SkillError(6, f"the source answered, but its reply could not be read: {exc}") from exc
    except nzfetch.FetchError as exc:
        # An encoding this client cannot decode is also an answer it could not read.
        raise SkillError(6 if "Content-Encoding" in str(exc) else 5, f"source unavailable: {exc}") from exc


# --- the bundled list of current assessments --------------------------------

@lru_cache(maxsize=1)
def snapshot() -> dict[str, Any]:
    with gzip.open(SNAPSHOT, "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    data["taxa"] = [dict(zip(data["fields"], row, strict=True)) for row in data["taxa"]]
    for taxon in data["taxa"]:
        taxon["report"] = data["reports"][str(taxon["report_id"])].strip()
    return data


def freshness(warnings: list[str]) -> bool:
    """True when NZTCS still lists exactly the reports this copy was made from."""
    copied = snapshot()["exported_at"][:10]
    try:
        live = fetch(f"{NZTCS}/rest/reports/reportNames?showArchived=false")
        if not isinstance(live, list) or not live or not all(isinstance(name, str) for name in live):
            raise SkillError(6, "unexpected report list")
    except SkillError as exc:
        warnings.append(f"Could not check NZTCS for newer reports ({exc}). Statuses are from the copy taken {copied}")
        return False
    known = {name.strip() for name in snapshot()["reports"].values()}
    new, gone = {name.strip() for name in live} - known, known - {name.strip() for name in live}
    if new or gone:
        warnings.append(
            f"OUT OF DATE: since the copy taken {copied}, NZTCS added {sorted(new) or 'nothing'} and withdrew {sorted(gone) or 'nothing'}. "
            "Use `status` for a live answer on species already in the copy. Names added since are not in it: look those up at https://nztcs.org.nz"
        )
        return False
    return True


def brief(taxon: dict[str, Any]) -> dict[str, Any]:
    keys = ("species_id", "name", "common_name", "maori_name", "category", "status", "qualifiers", "year_assessed", "report")
    return {key: taxon[key] or None for key in keys}


def names_of(taxon: dict[str, Any]) -> set[str]:
    parts = re.split(r"[,;/]", f"{taxon['common_name']};{taxon['maori_name']}")
    found = {fold(part) for part in parts} | {fold(taxon["species"]), fold(scientific(taxon["name"]))}
    return found - {""}


def resolve(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (best matches, other taxa that merely contain the words)."""
    query = fold(text)
    if len(query) < 3:
        raise SkillError(2, "give a common, Māori or scientific name of at least 3 letters")
    taxa = snapshot()["taxa"]
    words = set(query.split())
    exact = [t for t in taxa if query in names_of(t)]
    binomial = [t for t in taxa if len(words) > 1 and f"{fold(scientific(t['name']))} ".startswith(f"{query} ")]
    former = [t for t in taxa if any(fold(scientific(n)) == query for n in t["other_names"])]
    loose = [t for t in taxa if words <= set(fold(f"{t['common_name']} {t['maori_name']} {t['name']} {' '.join(t['other_names'])}").split())]
    best: dict[int, dict[str, Any]] = {t["species_id"]: t for t in [*exact, *binomial, *former]} or {t["species_id"]: t for t in loose}
    if not best:
        pool = sorted({n for t in taxa for n in names_of(t)})
        close = difflib.get_close_matches(query, pool, n=5, cutoff=0.8)
        # NZTCS has no name search this tool may use, so say what was searched and whether it is still current.
        notes: list[str] = []
        current = freshness(notes)
        raise SkillError(2, f"no taxon is named {text!r} in this skill's copy of NZTCS, taken {snapshot()['exported_at'][:10]}. "
                         + (f"Did you mean: {', '.join(close)}? " if close else "It may be introduced, not assessed, or listed under another name. ")
                         + ("NZTCS still lists the same reports" if current else notes[0]) + ". A name added since can be checked at https://nztcs.org.nz")
    return list(best.values()), [t for t in loose if t["species_id"] not in best]


def pick_category(value: str) -> set[str]:
    taxa = snapshot()["taxa"]
    statuses, categories = {t["status"] for t in taxa}, {t["category"] for t in taxa}
    found = {t["status"] for t in taxa if fold(t["category"]) == fold(value)} or {s for s in statuses if fold(s) == fold(value)}
    if not found:
        raise SkillError(2, f"unknown category {value!r}; use one of: {', '.join(sorted(categories | statuses))}")
    return found


def in_group(taxon: dict[str, Any], group: str) -> bool:
    rule = GROUPS[group]
    if "report" in rule:
        return taxon["report"].startswith(rule["report"])
    return any(taxon[key] in rule[key] for key in ("class", "kingdom") if key in rule)


# --- commands ---------------------------------------------------------------

def title(value: Any) -> str | None:
    return value.get("title") if isinstance(value, dict) else None


def live_history(species_id: int) -> list[dict[str, Any]]:
    """Assessment history. Copy only these fields."""
    payload = fetch(f"{NZTCS}/rest/all-assessments/{species_id}")
    if not isinstance(payload, list) or not payload:
        raise SkillError(6, f"NZTCS returned no assessments for taxon {species_id}")
    history = []
    for entry in payload:
        try:
            report, assessment = entry["report"]["model"], entry["assessment"]["model"]
            category = assessment["category"]
            history.append({
                "year_assessed": report["yearAssessed"],
                "year_published": report["yearPublished"],
                "report": report["name"],
                "report_status": report["publishedStatus"],
                "category": category["umbrellaCategory"],
                "status": category["title"],
                "qualifiers": [q["title"] for q in assessment.get("qualifiers") or []],
                "population_size": (assessment.get("populationSize") or {}).get("description"),
                "population_trend": (assessment.get("populationTrend") or {}).get("description"),
                "change_from_previous": title(assessment.get("statusChange")),
                "change_reason": title(assessment.get("changeReason")),
                "url": f"{NZTCS}/assessments/{assessment['assessmentId']}",
            })
        except (KeyError, TypeError, AttributeError) as exc:
            raise SkillError(6, f"NZTCS assessment format changed: {type(exc).__name__} {exc}") from exc
    for entry in history:
        blank = [key for key in ("category", "status", "report", "report_status") if not isinstance(entry[key], str) or not entry[key].strip()]
        blank += [key for key in ("year_assessed", "year_published") if type(entry[key]) is not int and (key == "year_assessed" or entry[key] is not None)]
        if blank:
            raise SkillError(6, f"NZTCS gives no usable {', '.join(blank)} for an assessment of taxon {species_id}")
    return sorted(history, key=lambda h: (h["year_assessed"], h["year_published"] or 0), reverse=True)


def cmd_status(args: argparse.Namespace) -> dict[str, Any]:
    best, others = resolve(args.name)
    best.sort(key=lambda t: t["name"])
    warnings: list[str] = []
    results = []
    unreadable: list[SkillError] = []
    copied = snapshot()["exported_at"][:10]
    for taxon in best[: args.limit]:
        record = brief(taxon)
        try:
            history = live_history(taxon["species_id"])
            current = [h for h in history if h["report_status"] == "CURRENT"]
            if len(current) != 1:
                raise SkillError(6, f"NZTCS lists {len(current)} current assessments for {taxon['name']}")
            now = current[0]
            record |= {key: now[key] for key in ("category", "status", "qualifiers", "year_assessed", "report", "population_size", "population_trend", "change_from_previous", "change_reason", "url")}
            record |= {"checked": "live", "history": history}
            if now["year_published"] is None:
                warnings.append(f"{taxon['name']}: NZTCS gives no publication year for its current assessment")
        except SkillError as exc:
            record["history"] = None
            if exc.code == 6:  # NZTCS answered, so the copy may be out of date: give no status rather than the copy's
                unreadable.append(exc)
                record |= dict.fromkeys(("category", "status", "qualifiers", "year_assessed", "report"))
                record["checked"] = "failed: NZTCS answered, but its reply could not be read"
                warnings.append(f"{taxon['name']}: NO STATUS GIVEN. NZTCS answered, but its reply could not be read ({exc}). See {NZTCS}")
            else:
                record["checked"] = f"copy taken {copied}"
                warnings.append(f"{taxon['name']}: live check failed ({exc}); status is from the copy taken {copied} and history is missing")
        results.append(record)
    if unreadable and len(unreadable) == len(results):
        raise unreadable[0]
    freshness(warnings)  # a subspecies added since the copy was taken would not be among these
    if len(best) > 1:
        warnings.append(f"{len(best)} taxa match. NZTCS often assesses subspecies separately, so their statuses can differ")
    if len(best) > len(results):
        warnings.append(f"Only {len(results)} of {len(best)} are shown; raise --limit or give a fuller name")
    meta = provenance(f"{NZTCS}/", NZTCS_PUBLISHER, licence=NZTCS_LICENCE, latest_data=str(max((r["year_assessed"] for r in results if r["year_assessed"]), default="")) or None)
    meta |= {
        "total_matches": len(best), "returned": len(results), "truncated": len(results) < len(best), "warnings": warnings,
        "other_names_containing_these_words": [f"{t['common_name'] or t['species']} ({t['species']}): {t['status']}" for t in others[:15]],
        "other_names_total": len(others),
    }
    return result_envelope(results, meta)


def cmd_list(args: argparse.Namespace) -> dict[str, Any]:
    wanted = pick_category(args.category)
    found = [t for t in snapshot()["taxa"] if t["status"] in wanted and (not args.group or in_group(t, args.group))]
    found.sort(key=lambda t: (t["report"], t["status"], t["name"]))
    warnings: list[str] = []
    fresh = freshness(warnings)
    shown = found[: args.limit]
    if len(shown) < len(found):
        warnings.append(f"Only {len(shown)} of {len(found)} are shown; raise --limit")
    counts: dict[str, int] = {}
    for taxon in found:
        counts[taxon["status"]] = counts.get(taxon["status"], 0) + 1
    meta = provenance(f"{NZTCS}/", NZTCS_PUBLISHER, licence=NZTCS_LICENCE, retrieved_at=snapshot()["exported_at"], latest_data=str(max((t["year_assessed"] for t in found), default="")) or None)
    meta |= {"total_matches": len(found), "returned": len(shown), "truncated": len(shown) < len(found), "counts": counts, "matches_live_report_list": fresh, "warnings": warnings}
    return result_envelope([brief(t) for t in shown], meta)


def cmd_reports(_args: argparse.Namespace) -> dict[str, Any]:
    warnings: list[str] = []
    fresh = freshness(warnings)
    rows: dict[str, dict[str, Any]] = {}
    for taxon in snapshot()["taxa"]:
        row = rows.setdefault(taxon["report"], {"report": taxon["report"], "year_assessed": taxon["year_assessed"], "taxa": 0, "threatened": 0, "at_risk": 0})
        row["taxa"] += 1
        row["threatened"] += taxon["category"] == "Threatened"
        row["at_risk"] += taxon["category"] == "At Risk"
    results = sorted(rows.values(), key=lambda r: (-r["year_assessed"], r["report"]))
    meta = provenance(f"{NZTCS}/", NZTCS_PUBLISHER, licence=NZTCS_LICENCE, retrieved_at=snapshot()["exported_at"], latest_data=str(results[0]["year_assessed"]))
    meta |= {"total_matches": len(results), "returned": len(results), "truncated": False, "matches_live_report_list": fresh, "warnings": warnings}
    return result_envelope(results, meta)


def facet(params: list[tuple[str, Any]], field: str) -> tuple[int, dict[str, int]]:
    """Read every value of one GBIF facet, page by page."""
    counts: dict[str, int] = {}
    total = 0
    for page in range(10):
        query = [*params, ("limit", 0), ("facet", field), ("facetLimit", FACET_PAGE), ("facetOffset", page * FACET_PAGE)]
        data = fetch(f"{GBIF}?{urllib.parse.urlencode(query)}")
        try:
            total = data["count"]
            values = data["facets"][0]["counts"] if data["facets"] else []
            counts |= {v["name"]: v["count"] for v in values}
        except (KeyError, TypeError, IndexError) as exc:
            raise SkillError(6, f"GBIF response format changed: missing {exc}") from exc
        if total and not counts:
            raise SkillError(6, f"GBIF counted {total} records but listed no {field} values")
        if len(values) < FACET_PAGE:
            return total, counts
    raise SkillError(6, "GBIF lists too many species for this search; use a smaller radius or a --group")


@lru_cache(maxsize=1)
def name_index() -> dict[str, list[dict[str, Any]]]:
    index: dict[str, dict[int, dict[str, Any]]] = {}
    for taxon in snapshot()["taxa"]:
        for name in [taxon["name"], *taxon["other_names"]]:
            key = scientific(name)
            if key and " " in key:
                index.setdefault(key, {})[taxon["species_id"]] = taxon
                index.setdefault(" ".join(key.split()[:2]), {})[taxon["species_id"]] = taxon
    return {key: list(found.values()) for key, found in index.items()}


def shared_name(taxa: list[dict[str, Any]]) -> str | None:
    """One name for a species whose subspecies differ: 'North Island tomtit' and 'Chatham Island tomtit' -> 'tomtit'."""
    names = [t["common_name"].split() for t in taxa if t["common_name"]]
    if not names:
        return None
    shared: list[str] = []
    for words in zip(*(reversed(name) for name in names)):
        if len({word.casefold() for word in words}) > 1:
            break
        shared.insert(0, words[0])
    if len(names) > 1 and shared and shared[0] == "Island":
        shared.pop(0)  # what is left of 'North Island' and 'Chatham Island'
    return " ".join(shared) or None


def cmd_near(args: argparse.Namespace) -> dict[str, Any]:
    if not (math.isfinite(args.lat) and math.isfinite(args.lon) and -55 <= args.lat <= -28 and (160 <= args.lon <= 180 or -180 <= args.lon <= -174)):
        raise SkillError(2, "--lat and --lon must be a point in New Zealand, for example --lat -42.94 --lon 171.56")
    if not (math.isfinite(args.radius_km) and MIN_RADIUS_KM <= args.radius_km <= 100):
        raise SkillError(2, f"--radius-km must be from {MIN_RADIUS_KM:g} to 100. Smaller circles are refused so counts cannot pinpoint threatened species")
    if args.group and "gbif" not in GROUPS[args.group]:
        raise SkillError(2, f"--group {args.group} is not available for near; use one of: {', '.join(g for g, r in GROUPS.items() if 'gbif' in r)}")
    this_year = date.today().year
    since = this_year - 5 if args.since is None else args.since
    if not 1800 <= since <= this_year:
        raise SkillError(2, f"--since must be a year from 1800 to {this_year}")
    wanted = pick_category(args.category) if args.category else None
    # Round the point too, so repeated searches cannot be stepped a few metres at a time.
    lat, lon = round(args.lat, 2), round(args.lon, 2)
    params: list[tuple[str, Any]] = [("country", "NZ"), ("occurrenceStatus", "PRESENT"), ("geoDistance", f"{lat},{lon},{args.radius_km:g}km"), ("year", f"{since},{this_year}")]
    params += [("taxonKey", key) for key in (GROUPS[args.group]["gbif"] if args.group else ())]
    if args.open_licence:
        params += [("license", "CC0_1_0"), ("license", "CC_BY_4_0")]
    total, species = facet(params, "scientificName")
    _, vague = facet([*params, ("coordinateUncertaintyInMeters", f"{VAGUE_METRES},*")], "scientificName")
    _, licences = facet(params, "license")

    merged: dict[str, dict[str, int]] = {}
    not_species = 0
    for name, count in species.items():
        key = scientific(name)
        if not key or " " not in key:
            not_species += count  # identified only to genus or higher
            continue
        row = merged.setdefault(key, {"records": 0, "vague": 0})
        row["records"] += count
        row["vague"] += vague.get(name, 0)
    results, unmatched = [], []
    for key, row in merged.items():
        taxa = name_index().get(key) or name_index().get(" ".join(key.split()[:2])) or []
        if not taxa:
            unmatched.append({"species": key, "records": row["records"]})
            continue
        if wanted and not any(t["status"] in wanted for t in taxa):
            continue
        results.append({
            "species": key,
            "common_name": shared_name(taxa),
            "records": row["records"],
            "records_with_vague_position": row["vague"],
            "position_note": "every record's position is hidden or vague, so this species may not be inside the circle" if row["vague"] >= row["records"] else None,
            "category_match": None if not wanted else "all" if all(t["status"] in wanted for t in taxa) else "some subspecies only",
            "threat_status": [{"taxon": t["name"], "common_name": t["common_name"] or None, "category": t["category"], "status": t["status"], "year_assessed": t["year_assessed"]} for t in taxa],
        })
    order = {"Threatened": 0, "At Risk": 1}
    results.sort(key=lambda r: (r["category_match"] == "some subspecies only", min(order.get(s["category"], 2) for s in r["threat_status"]), -r["records"], r["species"]))
    unmatched.sort(key=lambda r: -r["records"])
    shown = results[: args.limit]
    warnings = [
        "Counts show where people looked and reported, not how many animals or plants live there. No record does not mean the species is absent",
        "Some sources hide threatened species or blur their position by about 27 km. Exact places are not given, and should not be guessed",
    ]
    fresh = freshness(warnings)
    if any(len(r["threat_status"]) > 1 for r in shown):
        warnings.append("Where a species has several statuses, NZTCS assessed its subspecies separately. The records do not say which one was seen")
    if unmatched:
        warnings.append(f"{len(unmatched)} recorded species have no NZTCS match by name. Most are introduced or named differently; this does not mean 'not threatened'")
    if not total:
        warnings.append("GBIF has no records here for these filters")
    if len(shown) < len(results):
        warnings.append(f"Only {len(shown)} of {len(results)} species are shown; raise --limit")
    source = f"{GBIF}?{urllib.parse.urlencode([*params, ('limit', 0), ('facet', 'scientificName')])}"
    meta = provenance(source, f"{GBIF_PUBLISHER}; threat status from {NZTCS_PUBLISHER}", licence=f"Each GBIF record has its own licence, often non-commercial (counts below). Threat status: {NZTCS_LICENCE}")
    meta |= {
        "search": {"lat": lat, "lon": lon, "radius_km": args.radius_km, "years": f"{since}-{this_year}", "group": args.group or "all"},
        "records_total": total, "records_by_licence": licences, "records_not_identified_to_species": not_species,
        "threat_status_copied": snapshot()["exported_at"], "matches_live_report_list": fresh,
        "total_matches": len(results), "returned": len(shown), "truncated": len(shown) < len(results),
        "no_nztcs_name_match": unmatched[:20], "no_nztcs_name_match_total": len(unmatched), "warnings": warnings,
    }
    return result_envelope(shown, meta)


# --- output -----------------------------------------------------------------

def show(command: str, data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"{meta['returned']} of {meta['total_matches']} matches")
    for r in data["results"]:
        if command == "reports":
            print(f"{r['year_assessed']}  {r['report']}: {r['taxa']} taxa, {r['threatened']} threatened, {r['at_risk']} at risk")
        elif command == "near":
            statuses = "; ".join(dict.fromkeys(s["status"] for s in r["threat_status"]))
            print(f"{r['records']:>6}  {r['common_name'] or r['species']} ({r['species']}): {statuses}" + "".join(f" [{note}]" for note in (r["position_note"], r["category_match"] if r["category_match"] != "all" else None) if note))
        else:
            names = ", ".join(dict.fromkeys(n for n in (r["common_name"], r["maori_name"]) if n))
            print(f"{r['name']}{f' ({names})' if names else ''}: " + (f"{r['category']} - {r['status']}, assessed {r['year_assessed']}" if r["status"] else "status unknown"))
            if command == "status" and not r["status"]:
                print(f"  {r['checked']}")
            elif command == "status":
                print(f"  {r['checked']} | {r['report']} | {r.get('url') or ''}")
                for h in r["history"] or []:
                    print(f"  {h['year_assessed']}: {h['status']} ({h['report']})")
    if meta.get("other_names_total"):
        print(f"\nAlso contain these words ({meta['other_names_total']}): " + "; ".join(meta["other_names_containing_these_words"]))
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    print(f"Source: {meta['source_url']} | {meta['publisher']} | retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="New Zealand species threat status and nearby records")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("status", help="official threat status and its history for a named species")
    p.add_argument("name", help="common, Māori or scientific name")
    p.add_argument("--limit", type=int, default=5, help="maximum matching taxa to check live")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("list", help="taxa in one threat category")
    p.add_argument("--category", required=True, help="for example nationally-critical, threatened, at-risk")
    p.add_argument("--group", choices=sorted(GROUPS))
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("near", help="species recorded near a point, with threat status")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--radius-km", type=float, default=10.0, help=f"{MIN_RADIUS_KM:g} to 100 (default 10)")
    p.add_argument("--group", choices=sorted(g for g in GROUPS if "gbif" in GROUPS[g]))
    p.add_argument("--category", help="only species with this threat category, for example threatened")
    p.add_argument("--since", type=int, metavar="YEAR", help="earliest record year (default: five years ago)")
    p.add_argument("--open-licence", action="store_true", help="count only CC0 and CC BY records")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_near)
    p = sub.add_parser("reports", help="current NZTCS reports and their dates")
    p.set_defaults(func=cmd_reports)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        if getattr(args, "limit", 1) < 1:
            raise SkillError(2, "--limit must be at least 1")
        data = args.func(args)
    except SkillError as exc:
        if "--json" in argv:
            meta = provenance(f"{NZTCS}/", NZTCS_PUBLISHER)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-species: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(args.command, data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
