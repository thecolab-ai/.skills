#!/usr/bin/env python3
"""Offline checks on trimmed GBIF replies, stored by address."""
import copy
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import gbif
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
STORED = json.loads((SKILL / "tests/fixtures/gbif.json").read_text(encoding="utf-8"))
PLANT = ["search", "Eleusine indica", "--limit", "2"]


def read(args, change=None, fail=None):
    """change edits a reply before it is read; fail(url) can return an error to raise."""
    def answer(url, **_kw):
        if fail and fail(url):
            raise fail(url)
        data = copy.deepcopy(STORED[url])
        if change:
            data = change(url, data) or data
        return json.dumps(data).encode(), "application/json", url
    with patch.object(gbif.nzfetch, "fetch_bytes", side_effect=answer):
        return cli.run(args)


def rows_of(change):
    """Apply a change to every specimen record."""
    def edit(url, data):
        if "occurrence/search" in url:
            for number, row in enumerate(data["results"]):
                change(number, row)
    return edit


def common_name_pages():
    def reply(path, params):
        if path == "species/match":
            return {"matchType": "NONE"}
        assert path == "species/search"
        offset = dict(params)["offset"]
        if offset == 0:
            rows = [{"speciesKey": 1, "species": "Example alpha", "vernacularNames": [
                {"vernacularName": "example bird", "language": "eng"}]}] * 100
        else:
            assert offset == 100
            rows = [{"speciesKey": 2, "species": "Example beta", "vernacularNames": [
                {"vernacularName": "example bird", "language": "eng"}]}]
        return {"count": 101, "results": rows, "endOfRecords": offset == 100}

    with patch.object(gbif, "get", side_effect=reply):
        keys, read_as = gbif.taxon("example bird")
    assert keys == [1, 2] and read_as["names"] == ["Example alpha", "Example beta"], keys


def fixtures():
    out = read(PLANT)
    assert [(m["museum"], m["matching"], m["returned"], m["next_offset"]) for m in out["meta"]["museums"]] == [("Te Papa", 29, 2, 2), ("Auckland Museum", 96, 2, 2)]
    first, other = out["results"][0], out["results"][2]
    assert (first["catalogue_number"], first["collected"], first["museum"]) == ("SP114277", "2022-01-12", "Te Papa")
    assert (other["catalogue_number"], other["collected"], other["licence"]) == ("AK392204", "2026-01-26", "CC BY 4.0")
    assert out["meta"]["name"]["read_as"] == "scientific name" and not out["meta"]["partial"]
    assert {d["doi"] for d in out["meta"]["datasets"]} == {"10.15468/5ensp7", "10.15468/mnjkvv"}


def numbers_names_and_types():
    row, = read(["accession", "sp 128584"])["results"]
    assert row["catalogue_number"] == "SP128584" and row["scientific_name"].startswith("Silene coronaria")
    kea = read(["search", "kea", "--limit", "1"])
    assert kea["meta"]["name"]["read_as"] == "common name" and "Nestor notabilis" in kea["meta"]["name"]["names"]
    assert kea["meta"]["museums"][0]["matching"] == 0 and kea["results"][0]["museum"] == "Auckland Museum"
    old = read(["search", "Lychnis coronaria", "--limit", "1", "--museum", "tepapa"])
    assert old["meta"]["name"]["accepted_name"] == "Silene coronaria" and len(old["meta"]["museums"]) == 1
    types = read(["types", "--limit", "1"])
    assert types["meta"]["type_status"] == "Holotype" and all("Holotype" in r["type_status"] for r in types["results"])
    listed = read(["collections"])
    assert len(listed["results"]) == 7 and listed["results"][0]["specimens_on_gbif"] == 278541


def scientific_names(query):
    replies = {
        "Examplegenus": {"matchType": "HIGHERRANK", "canonicalName": "Examplegenus", "scientificName": "Examplegenus",
                         "usageKey": 10, "rank": "GENUS"},
        "Examplegenus unknown": {"matchType": "HIGHERRANK", "canonicalName": "Examplegenus",
                                 "scientificName": "Examplegenus", "usageKey": 10, "rank": "GENUS"},
        "Examplehomonym": {"matchType": "NONE", "note": "Multiple equal matches for Examplehomonym"},
    }

    def reply(path, params):
        if path == "species/match":
            return replies[dict(params)["name"]]
        assert path == "species/search"
        return {"count": 1, "results": [{"speciesKey": 11, "species": "Example unrelated",
                                         "vernacularNames": [{"vernacularName": dict(params)["q"], "language": "eng"}]}]}

    with patch.object(gbif, "get", side_effect=reply):
        return gbif.taxon(query)


def higher_rank_name():
    keys, name = scientific_names("Examplegenus")
    assert keys == [10] and name["read_as"] == "scientific name", (keys, name)
    keys, _ = scientific_names("Examplegenus unknown")
    assert keys != [10]


def ambiguous_common():
    keys, name = scientific_names("Examplehomonym")
    assert keys == [11] and name["read_as"] == "common name"


def ambiguous_species():
    match = {"matchType": "NONE", "note": "Multiple equal matches", "alternatives": [
        {"matchType": "EXACT", "rank": "SPECIES", "usageKey": key, "canonicalName": "Example species",
         "scientificName": f"Example species Author{key}", "familyKey": 5} for key in (1, 2, 3)]}
    with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[]), \
            patch.object(gbif, "search", side_effect=lambda params: ([], int(dict(params)["taxonKey"] != 1), {})):
        keys, name = cli.named("Example species")
    assert keys == [("taxonKey", 2), ("taxonKey", 3)] and name["read_as"] == "scientific name"


def empty_genus():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Weta Example", "rank": "GENUS"}
    for query, common, how in (("weta", "Tree wētā", "part of a common name"), ("katipo", "Katipō", "common name")):
        row = {"speciesKey": 2, "species": "Example species", "vernacularNames": [{"vernacularName": common, "language": "eng"}]}
        unrelated = {"speciesKey": 3, "species": "Other species", "vernacularNames": [{"vernacularName": "Other | Wetá"}]}
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row, unrelated]), \
                patch.object(gbif, "search", side_effect=lambda params: ([], int(dict(params)["taxonKey"] == 2), {})):
            keys, name = cli.named(query)
            assert keys == [("taxonKey", 2)] and name["read_as"] == how
            with patch.object(gbif, "search", return_value=([], 0, {})):
                assert cli.named(query)[0] == [("taxonKey", 1)]


def conflicting_names():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Moa", "rank": "GENUS"}
    rows = [
        {"speciesKey": 2, "species": "Gallus gallus", "vernacularNames": [{"vernacularName": "Moa"}]},
        {"speciesKey": 3, "species": "Emeus crassus", "order": "Dinornithiformes",
         "vernacularNames": [{"vernacularName": "Eastern moa", "language": "eng"}]},
        {"speciesKey": 4, "species": "Madhuca longifolia", "order": "Ericales",
         "vernacularNames": [{"vernacularName": "Moa tree", "language": "eng"}]},
    ]
    for candidates in (rows, rows[:1], rows[2:]):
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=candidates), \
                patch.object(gbif, "search", side_effect=lambda params: ([], int(dict(params)["taxonKey"] != 1), {})):
            try:
                cli.named("moa")
            except gbif.InputError as exc:
                assert "ambiguous" in str(exc) and "Gallus" not in str(exc)
                if candidates == rows:
                    assert "Emeus crassus" in str(exc)
            else:
                raise AssertionError("unrelated names were accepted for moa")


def held_common_names():
    rows = [{"speciesKey": key, "species": name, "vernacularNames": [{"vernacularName": "Tūī", "language": "eng"}]}
            for key, name in [(1, "Prosthemadera novaeseelandiae"), (2, "Dolichandrone spathacea")]]
    with patch.object(gbif, "get", return_value={"matchType": "NONE"}), patch.object(gbif, "common_name_rows", return_value=rows), \
            patch.object(gbif, "values", side_effect=[{"1": 10}, {"1": 10, "2": 1}]):
        keys, read_as = cli.named("tui", "auckland")
        assert keys == [("taxonKey", 1)] and read_as["names"] == ["Prosthemadera novaeseelandiae"]
        try:
            cli.named("tui")
        except gbif.InputError as exc:
            assert "ambiguous" in str(exc) and all(row["species"] in str(exc) for row in rows)
        else:
            raise AssertionError("unrelated species in the collection were combined")


def ambiguous_name():
    try:
        with patch.object(gbif, "common_name_rows", return_value=[]):
            scientific_names("Examplehomonym")
    except gbif.InputError as exc:
        assert "ambiguous" in str(exc)
    else:
        raise AssertionError("unresolved ambiguity was silently accepted")


def no_people_or_places():
    def add(_number, row):
        row.update(recordedBy="Example Collector", identifiedBy="Example Expert", decimalLatitude=-41.123, locality="Example Farm", verbatimLocality="Example Farm")
    text = json.dumps(read(PLANT, rows_of(add)))
    assert "Example" not in text and "41.123" not in text


def genuinely_empty():
    empty = read(["collections"], lambda url, d: {**d, "count": 0, "facets": [{"field": "DATASET_KEY", "counts": []}]})
    assert "error" not in empty and not empty["results"] and not empty["meta"]["partial"]
    out = read(["accession", "XX99"])
    assert "error" not in out and out["results"] == [] and not out["meta"]["partial"] and "No listed specimen" in out["meta"]["notice"]


def one_odd_record():
    def lose(number, row):
        if number == 0 and row["catalogNumber"] == "SP114277":
            del row["catalogNumber"]
    out = read(PLANT, rows_of(lose))
    assert len(out["results"]) == 3 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
    assert out["meta"]["skipped_records"][0]["reason"] == "The record has no catalogue number"

    def undated(_number, row):
        row.pop("eventDate"), row.pop("scientificName")
    assert read(PLANT, rows_of(undated))["results"][0]["collected"] is None
    all_bad = read(PLANT, rows_of(lambda _n, row: row.pop("catalogNumber")))
    assert all_bad["error"]["code"] == 6
    stranger = read(PLANT, rows_of(lambda _n, row: row.update(institutionKey="another")))
    assert stranger["error"]["code"] == 6


def one_museum_down():
    te_papa = cli.MUSEUMS["Te Papa"][0]
    lost = read(PLANT, rows_of(lambda _n, r: r.pop("catalogNumber") if r["catalogNumber"].startswith("SP") else None))
    assert len(lost["results"]) == 2 and lost["meta"]["partial"]
    down = lambda url: gbif.nzfetch.FetchError("HTTP 503") if te_papa in url else None
    out = read(["collections"], fail=down)
    assert len(out["results"]) == 4 and out["meta"]["partial"]
    out = read(["accession", "XX99"], fail=down)
    assert out["meta"]["partial"] and "No listed specimen" not in out["meta"]["notice"]
    assert read(["collections"], fail=lambda url: gbif.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    assert "newest collected first" not in (SKILL / "SKILL.md").read_text()
    out = read(PLANT, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if te_papa in url else None)
    assert out["meta"]["partial"] and out["meta"]["museums"][0]["matching"] is None and len(out["results"]) == 2
    assert "Te Papa could not be searched" in out["meta"]["warnings"][0]
    no_citation = read(PLANT, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if "/dataset/" in url else None)
    assert len(no_citation["results"]) == 4 and no_citation["meta"]["partial"]


def failures():
    assert read(PLANT, lambda url, data: {**data, "error": "backend unavailable"})["error"]["code"] == 6
    assert read(PLANT, fail=lambda _u: gbif.nzfetch.Blocked("HTTP 403"))["error"]["code"] == 4
    assert read(PLANT, fail=lambda _u: gbif.nzfetch.FetchError("timed out"))["error"]["code"] == 5
    assert read(PLANT, fail=lambda _u: gbif.nzfetch.UnexpectedReply("HTTP 404"))["error"]["code"] == 6
    assert read(PLANT, lambda url, data: {"results": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(PLANT, lambda url, data: {**data, "results": data["results"][:1]} if "occurrence" in url else None)["error"]["code"] == 6
    typo = read(["search", "Eleusine indca"])["error"]
    assert typo["code"] == 2 and "Did you mean Eleusine indica" in typo["message"]
    assert "Holotype" in read(["types", "--kind", "foo"])["error"]["message"]
    for args in (["search", "Eleusine indica", "--offset", "5000"], ["search"], ["search", ""], ["search", "x", "--limit", "0"],
                 ["search", "x", "--limit", "301"], ["accession", "A1", "--museum", "otago"], ["nope"], []):
        out = read(args)
        assert out["error"]["code"] == 2 and out["results"] == [], args


def printed():
    with patch.object(cli, "run", return_value=read(PLANT)), redirect_stdout(io.StringIO()) as text:
        assert cli.main(PLANT) == 0
    assert "AK392204" in text.getvalue() and "Cite: " in text.getvalue()
    with redirect_stdout(io.StringIO()) as text, redirect_stderr(io.StringIO()):
        assert cli.main(["search", "--nope", "--json"]) == 2
    assert json.loads(text.getvalue())["error"]["code"] == 2


def main():
    common_name_pages()
    higher_rank_name()
    ambiguous_common()
    ambiguous_species()
    empty_genus()
    conflicting_names()
    held_common_names()
    ambiguous_name()
    result = run_contract_test(SKILL)
    for check in (fixtures, numbers_names_and_types, no_people_or_places, genuinely_empty, one_odd_record, one_museum_down, failures, printed):
        check()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
