"""Read-only access to GBIF's public API."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlencode

from provenance import error_envelope, provenance

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "api.gbif.org"
API = "https://api.gbif.org/v1/"
BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"  # GBIF's own list of names
LICENCES = {"by/4.0": "CC BY 4.0", "by-nc/4.0": "CC BY-NC 4.0", "zero/1.0": "CC0 1.0"}
MOST = 300  # GBIF's largest page of records


class InputError(ValueError):
    """The question cannot be asked as given."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    text = unicodedata.normalize("NFKD", text)
    text = re.sub("['\u2018\u2019\u02bb\u02bc]", "", "".join(c for c in text if not unicodedata.combining(c)))
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def address(path, params=()):
    return API + path + ("?" + urlencode(list(params), quote_via=quote) if params else "")


def get(path, params=()):
    # GBIF stalls when it is sent a full set of browser headers, so send the short set.
    body, _, _ = nzfetch.fetch_bytes(address(path, params), accept="application/json", expect_json=True, browser_headers=False, same_page=True,
                                     timeout=15, allowed_hosts={HOST}, max_bytes=20_000_000)
    data = empty_page.no_error(json.loads(body))
    if not isinstance(data, dict):
        raise ValueError("GBIF's reply has changed")
    return data


def page(path, params, limit=0, offset=0):
    """One page of any GBIF list, with its total."""
    data = get(path, [*params, ("limit", limit), ("offset", offset)])
    rows, total = data.get("results"), data.get("count")
    if type(total) is not int or not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("GBIF's list reply has changed")
    if len(rows) < min(limit, total - offset):
        raise ValueError("GBIF sent fewer records than its own total")
    return rows, total, data


def search(params, limit=0, offset=0, facets=(), facet_offset=0):
    """Records, their total, and the count for each value of the facet fields."""
    extra = [("facet", f) for f in facets] + ([("facetLimit", 1000), ("facetOffset", facet_offset)] if facets else [])
    rows, total, data = page("occurrence/search", [*params, *extra], limit, offset)
    found = {}
    for facet in data.get("facets") or []:
        found[facet["field"].replace("_", "").lower()] = {c["name"]: c["count"] for c in facet["counts"]}
    if any(f.lower() not in found for f in facets):
        raise ValueError("GBIF left out a count that was asked for")
    return rows, total, {f: found[f.lower()] for f in facets}


def values(params, field):
    """Every value of one field, with its number of records."""
    out = {}
    while True:
        _, _, facets = search(params, facets=(field,), facet_offset=len(out))
        out.update(facets[field])
        if len(facets[field]) < 1000:
            return out


def choose(text, names, label, more=""):
    """The names that equal the text, or else hold it as whole starting words."""
    want = plain(text)
    found = [n for n in names if plain(n) == want] or [n for n in names if want and f" {want}" in f" {plain(n)}"]
    if not found:
        near = difflib.get_close_matches(want, {plain(n): n for n in names}, 5, 0.6)
        near = [n for n in names if plain(n) in near] or (list(names) if len(names) <= 25 else [])
        raise InputError(f"No {label} fits {text!r}." + (f" Close: {'; '.join(near)}." if near else "") + more)
    if len(found) > 40:
        raise InputError(f"{text!r} fits {len(found)} {label}s. Give more of the name.{more}")
    return found


def common_name_rows(text):
    params = [("q", text), ("qField", "VERNACULAR"), ("datasetKey", BACKBONE), ("rank", "SPECIES")]
    offset, expected = 0, None
    while True:
        rows, total, _ = page("species/search", params, 100, offset)
        if expected is not None and total != expected:
            raise ValueError("GBIF changed its common-name result count during the lookup")
        expected = total
        yield from rows
        offset += len(rows)
        if offset >= total:
            return


def held_species(text, holdings):
    # The same binomial can refer to unrelated taxa. Keep exact spellings
    # represented in the collections, including duplicate keys within a family.
    detail = get("species/match", [("name", text), ("strict", "true"), ("verbose", "true")])
    candidates = {}
    for row in detail.get("alternatives", []):
        if row["matchType"] == "EXACT" and row["rank"] == "SPECIES" and plain(row["canonicalName"]) == plain(text):
            candidates.setdefault(row.get("acceptedUsageKey") or row["usageKey"], row)
    held = {k: r for k, r in candidates.items() if search([*holdings, ("taxonKey", k)])[1]}
    families = {r.get("familyKey") for r in held.values()}
    if len(held) == 1 or (len(families) == 1 and None not in families):
        return list(held), {"asked": text, "read_as": "scientific name", "names": [r["scientificName"] for r in held.values()]}


def ambiguous_common_name(text, names):
    candidates = ", ".join(sorted(set(names.values())))
    raise InputError(f"{text!r} is ambiguous. Use a scientific name. Candidates: {candidates}.")


def taxon(text, holdings=None):
    """GBIF's keys for a scientific or common name in the selected collections."""
    match = get("species/match", [("name", text), ("strict", "true")])
    kind = match.get("matchType")
    ambiguous = kind == "NONE" and "multiple" in (match.get("note") or "").casefold()
    scientific = None
    if kind == "EXACT" or (kind == "HIGHERRANK" and plain(match.get("canonicalName") or "") == plain(text)):
        key = match.get("acceptedUsageKey") or match["usageKey"]
        accepted = match.get("species" if kind == "EXACT" else match["rank"].lower()) if match.get("acceptedUsageKey") else None
        scientific = [key], {"asked": text, "read_as": "scientific name", "names": [match["scientificName"]],
                             **({"accepted_name": accepted} if accepted else {})}
        # A single word can also be the name of an unrelated genus.
        if holdings is None or " " in plain(text) or search([*holdings, ("taxonKey", key)])[1]:
            return scientific
    want, found, loose = plain(text), {}, {}
    orders, descriptive = set(), set()
    untagged = False
    for row in common_name_rows(text):
        key = row.get("speciesKey")
        if not key:
            continue
        for entry in row.get("vernacularNames", []):
            name = entry["vernacularName"]
            if entry.get("language") not in ("eng", "mri"):
                if not entry.get("language") and plain(name) == want:
                    untagged = True
                continue
            if plain(name) == want:
                found[key] = row["species"]
            elif scientific and want in plain(name).split():
                loose[key] = row["species"]
                orders.add(row.get("order"))
                # "Tree wētā" and "Mōhua (Yellowhead)" identify the animal.
                # A modifier alone, as in "moa tree", is insufficient.
                if plain(name.partition("(")[0]).split()[-1:] == [want]:
                    descriptive.add(key)
    if found or loose:
        names = found or loose
        # A group such as wētā can span several families within one order.
        mixed = len(loose) > 1 and (len(orders) != 1 or None in orders)
        if not found and (mixed or descriptive != loose.keys()):
            ambiguous_common_name(text, loose)
        if found and holdings is not None and len({n.split()[0] for n in found.values()}) > 1:
            # Several exact names can fit. Only the species in these collections count.
            held = values([*holdings, *(("taxonKey", k) for k in found)], "speciesKey")
            names = {k: n for k, n in found.items() if str(k) in held}
            if not names and scientific:
                return scientific
            if len({n.split()[0] for n in names.values()}) != 1:
                ambiguous_common_name(text, names or found)
        elif scientific and not search([*holdings, *(("taxonKey", k) for k in names)])[1]:
            return scientific  # Keep the original reading when both interpretations are empty.
        return list(names), {"asked": text, "read_as": "common name" if found else "part of a common name",
                             "names": sorted(set(names.values()))}
    if untagged:
        raise InputError(f"{text!r} is ambiguous. No English or Māori tag confirms the common name. Use a scientific name.")
    if scientific:
        return scientific
    if ambiguous:
        if holdings is not None and " " in want:
            resolved = held_species(text, holdings)
            if resolved:
                return resolved
        raise InputError(f"GBIF reports an ambiguous scientific name for {text!r}. Give a more specific name.")
    near = get("species/match", [("name", text)])
    more = f" Did you mean {near['scientificName']}?" if near.get("matchType") == "FUZZY" else ""
    raise InputError(f"GBIF does not know {text!r} as a scientific name, or as an exact common name.{more}")


def licence(url):
    return next((name for part, name in LICENCES.items() if part in (url or "")), url or None)


def dataset(key):
    data = get("dataset/" + key)
    if data.get("key") != key or not data.get("title"):
        raise ValueError("GBIF's dataset reply has changed")
    return {"title": data["title"], "doi": data.get("doi"), "licence": licence(data.get("license")),
            "version": data.get("version"), "published": (data.get("pubDate") or "")[:10] or None,
            "citation": (data.get("citation") or {}).get("text")}


def measurements(record):
    """The extra measurements in a record as {label: [(value, unit)]}."""
    out = {}
    for term, items in (record.get("extensions") or {}).items():
        for item in items if term.endswith("/MeasurementOrFact") else []:
            item = {key.rsplit("/", 1)[-1]: value for key, value in item.items()}  # the keys are full addresses
            if item.get("measurementType"):
                out.setdefault(item["measurementType"], []).append((item.get("measurementValue"), item.get("measurementUnit")))
    return out


def number(text):
    """A published number, or None when the record holds none. Never a zero in its place."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return int(value) if value.is_integer() else value


def options(item, run, limit=20):
    item.add_argument("--limit", type=int, default=limit)
    item.add_argument("--offset", type=int, default=0)
    item.set_defaults(run=run)


def check_page(args):
    if not 1 <= args.limit <= MOST or not 0 <= args.offset <= 100_000 - args.limit:
        raise InputError(f"--limit is 1 to {MOST}, and --offset is 0 or more. GBIF stops at record 100,000")


def run(build_parser, argv, publisher):
    try:
        args = cli_args.parse(build_parser(), argv)
        return args.run(args)
    except InputError as exc:
        code, message, wait = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, wait = f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message, wait = 6, str(exc) if type(exc) is ValueError else "GBIF's reply has changed", None
    return error_envelope(code, message, provenance(API, publisher), retry_after=wait)


def main(result, argv, show):
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"] + (f" (retry after: {error['retry_after']})" if error.get("retry_after") else ""), file=sys.stderr)
    else:
        show(result)
    return error["code"] if error else 0
