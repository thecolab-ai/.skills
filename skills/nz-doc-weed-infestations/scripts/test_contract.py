#!/usr/bin/env python3
"""Offline checks on trimmed GBIF replies, stored by address."""
import copy
import io
import json
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import gbif
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
STORED = json.loads((SKILL / "tests/fixtures/gbif.json").read_text(encoding="utf-8"))
HEATH = ["infestations", "--place", "victoria forest", "--year", "2026"]
GORSE = ["infestations", "--place", "mana island", "--species", "gorse", "--limit", "3"]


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
    """Apply a change to every record."""
    def edit(url, data):
        if "occurrence/search" in url:
            for number, row in enumerate(data["results"]):
                change(number, row)
    return edit


def scientific_subtree():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Example", "rank": "GENUS"}
    row = {"speciesKey": 2, "species": "Other species", "vernacularNames": [{"vernacularName": "Example", "language": "eng"}]}
    args = Namespace(species="Example", year=None, place=None, region=None)
    with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row]), \
            patch.object(gbif, "values", return_value={"2": 1, "3": 5}), patch.object(gbif, "search", return_value=([], 5, {})) as count:
        params, _ = cli.doc_records.question(args, cli.BASE, "Plantae")
        assert params == [*cli.BASE, ("taxonKey", 1)]
        count.assert_called_once_with(params)


def untagged_names():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Moa", "rank": "GENUS"}
    for name in ("Moa", "latora moa"):
        row = {"speciesKey": 2, "species": "Other species", "vernacularNames": [{"vernacularName": name}]}
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row]), \
                patch.object(gbif, "search", return_value=([], 0, {})), patch.object(gbif, "values", return_value={"2": 1}):
            args = Namespace(species="moa", year=None, place=None, region=None)
            params, _ = cli.doc_records.question(args, cli.BASE, "Plantae")
            assert params == [*cli.BASE, ("taxonKey", 1)]


def dataset_name():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Example genus", "rank": "GENUS"}
    row = {"speciesKey": 2, "species": "Example species", "vernacularNames": [{"vernacularName": "Elder", "language": "eng"}]}
    for count, species, expected in [(0, {"2"}, 2), (0, {"3"}, 1), (1, {"1", "2"}, 1)]:
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row]), \
                patch.object(gbif, "search", return_value=([], count, {})), patch.object(gbif, "values", return_value=species):
            assert gbif.taxon("elder", base=cli.BASE)[0] == [expected]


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
    out = read(HEATH)
    row, = out["results"]
    assert (row["species"], row["observed"], row["area_of_interest_m2"]) == ("Erica lusitanica Rudolphi", "2026-01-23T12:09:42+13:00", 2102)
    seen = {m["measure"]: (m["value"], m["unit"]) for m in row["measurements"]}
    assert seen == {"adult plants": (93, "count"), "flowering": (True, None), "fruiting": (True, None)}
    info = out["meta"]
    assert info["matching"] == 1 and info["latest_data"] == "2026-01-23" and not info["partial"]
    assert info["licence"] == "CC BY 4.0" and info["dataset"]["doi"] == "10.15468/swdz2j" and info["read_as"]["places"] == ["Victoria Forest Park"]


def newest_first_and_pages():
    out = read(GORSE)
    dates = [r["observed"] for r in out["results"]]
    assert len(dates) == 3 and dates == sorted(dates, reverse=True) and out["meta"]["matching"] == 7 and out["meta"]["next_offset"] == 3
    assert out["meta"]["latest_data"] == dates[0][:10] and out["meta"]["read_as"]["species"]["read_as"] == "common name"
    assert sum(out["meta"]["records_by_year"].values()) == sum(out["meta"]["records_by_status"].values()) == 7
    last = read([*GORSE, "--offset", "6"])
    assert len(last["results"]) == 1 and last["meta"]["next_offset"] is None and last["results"][0]["observed"] < dates[-1]
    many = read(["infestations", "--species", "Pinus", "--limit", "2"])
    assert many["meta"]["order"] == "newest year first" and many["meta"]["latest_data"][:4] == "2026"
    assert read([*GORSE, "--offset", "7"])["error"]["code"] == 2


def lists():
    assert read(["places", "rangi"])["results"][0] == {"place": "Rangitoto Island Scenic Reserve", "records": 387}
    assert {"species": "Ulex europaeus L.", "records": 7} in read(["species", "--place", "mana island"])["results"]
    assert read(["places", "zebra"])["results"] == []


def genuinely_empty():
    out = read(["infestations", "--species", "Eleusine indica"])
    assert "error" not in out and out["results"] == [] and out["meta"]["matching"] == 0 and not out["meta"]["partial"]
    assert "No records match" in out["meta"]["notice"]


def odd_records():
    out = read(GORSE, rows_of(lambda n, row: row.update(eventDate="unknown") if n == 0 else None))
    assert len(out["results"]) == 3 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
    assert read(GORSE, rows_of(lambda _n, row: row.update(eventDate=None)))["error"]["code"] == 6
    bare = read(HEATH, rows_of(lambda _n, row: row.update(extensions={})))["results"][0]
    assert bare["area_of_interest_m2"] is None and bare["measurements"] == []
    unread = read(HEATH, rows_of(lambda _n, row: row.update(issues=["OCCURRENCE_STATUS_UNPARSABLE"])))["results"][0]
    assert unread["recorded_as"] is None
    midnight = read(HEATH, rows_of(lambda _n, row: row.update(eventDate="2026-01-23T00:00", eventTime="00:00:00 +1300")))
    assert midnight["results"][0]["observed"] == "2026-01-23"
    other = read(HEATH, rows_of(lambda _n, row: row.update(datasetKey="another")))
    assert other["error"]["code"] == 6


def private_parts_left_out():
    def add(_number, row):
        row.update(recordedBy="Example Ranger", occurrenceRemarks="Example note", eventRemarks="Example farm", decimalLatitude=-41.123)
    text = json.dumps(read(HEATH, rows_of(add)))
    assert "Example" not in text and "41.123" not in text


def failures():
    assert read(HEATH, lambda url, data: {**data, "error": "backend unavailable"})["error"]["code"] == 6
    def drift(url, data):
        if "occurrence/search" in url and "facet=occurrenceStatus" in url:
            data["count"] += 1
    assert read(HEATH, drift)["error"]["code"] == 6
    row = cli.doc_records.common({"datasetKey": "test", "key": 1, "eventDate": "2026-09-27T00:15:00+00:00",
                                  "eventTime": "13:15:00 +1300"}, "test")
    assert row["observed"] == "2026-09-27T13:15:00+13:00"
    lost = read(GORSE + ["--offset", "3"], rows_of(lambda n, r: r.update(eventDate=None) if not n else None))
    assert lost["meta"]["next_offset"] is None
    unread = read(HEATH, rows_of(lambda n, r: r.update(issues=["OCCURRENCE_STATUS_UNPARSABLE"])))
    assert unread["meta"]["records_by_status"] == {"unknown": 1}
    assert gbif.number("NaN") is None
    assert read(HEATH, fail=lambda _u: gbif.nzfetch.Blocked("HTTP 403"))["error"]["code"] == 4
    assert read(HEATH, fail=lambda _u: gbif.nzfetch.FetchError("timed out"))["error"]["code"] == 5
    assert read(HEATH, lambda url, data: {"results": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(HEATH, lambda url, data: {**data, "facets": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(HEATH, lambda url, data: {**data, "results": []} if "occurrence" in url else None)["error"]["code"] == 6
    uncited = read(HEATH, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if "/dataset/" in url else None)
    assert uncited["meta"]["partial"] and uncited["meta"]["dataset"] is None and len(uncited["results"]) == 1
    assert "Eastern South Island" in read(["infestations", "--region", "Otago"])["error"]["message"]
    for args in (["infestations", "--place", "Atlantis"], ["infestations", "--species", "zzqq"], ["infestations", "--offset", "20000"],
                 ["infestations", "--year", "1999"], ["infestations", "--year", "2026-2020"], ["infestations", "--year", "soon"],
                 ["infestations", "--limit", "301"], ["infestations", "--place", ""], ["nope"], []):
        out = read(args)
        assert out["error"]["code"] == 2 and out["results"] == [], args


def printed():
    for args, text in ((HEATH, "area of interest 2102 m2"), (["places", "rangi"], "Rangitoto Island Scenic Reserve | 387")):
        with patch.object(cli, "run", return_value=read(args)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert text in out.getvalue() and "Cite: " in out.getvalue()
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        assert cli.main(["infestations", "--nope", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2


def main():
    scientific_subtree()
    untagged_names()
    dataset_name()
    common_name_pages()
    result = run_contract_test(SKILL)
    for check in (fixtures, newest_first_and_pages, lists, genuinely_empty, odd_records, private_parts_left_out, failures, printed):
        check()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
