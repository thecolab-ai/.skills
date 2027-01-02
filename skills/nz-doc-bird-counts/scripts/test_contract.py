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
TUI = ["counts", "--species", "tūī", "--year", "2026", "--limit", "4"]
PARK = ["counts", "--place", "tongariro", "--year", "2026"]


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
        params, _ = cli.doc_records.question(args, cli.BASE, "Animalia")
        assert params == [*cli.BASE, ("taxonKey", 1)]
        count.assert_called_once_with(params)


def untagged_names():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Moa", "rank": "GENUS"}
    for name in ("Moa", "latora moa"):
        row = {"speciesKey": 2, "species": "Other species", "vernacularNames": [{"vernacularName": name}]}
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row]), \
                patch.object(gbif, "search", return_value=([], 0, {})), patch.object(gbif, "values", return_value={"2": 1}):
            args = Namespace(species="moa", year=None, place=None, region=None)
            params, _ = cli.doc_records.question(args, cli.BASE, "Animalia")
            assert params == [*cli.BASE, ("taxonKey", 1)]


def dataset_name():
    match = {"matchType": "EXACT", "usageKey": 1, "scientificName": "Example genus", "rank": "GENUS"}
    row = {"speciesKey": 2, "species": "Example species", "vernacularNames": [{"vernacularName": "Mōhua (Yellowhead)", "language": "eng"}]}
    for count, species, expected in [(0, {"2"}, 2), (0, {"3"}, 1), (1, {"1", "2"}, 1)]:
        with patch.object(gbif, "get", return_value=match), patch.object(gbif, "common_name_rows", return_value=[row]), \
                patch.object(gbif, "search", return_value=([], count, {})), patch.object(gbif, "values", return_value=species):
            assert gbif.taxon("mohua", base=cli.BASE)[0] == [expected]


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
    out = read(TUI)
    row, info = out["results"][0], out["meta"]
    assert row["species"].startswith("Prosthemadera novaeseelandiae") and row["observed"] == "2026-02-18T10:39:00+13:00"
    assert (row["outcome"], row["heard"], row["seen"], row["minutes"], row["plot"], row["station"]) == ("recorded", 1, None, 5, "CJ68", "X")
    assert info["matching"] == 11 and info["next_offset"] == 4 and info["latest_data"] == "2026-02-18" and not info["partial"]
    assert info["read_as"]["species"]["read_as"] == "common name" and info["dataset"]["doi"] == "10.15468/ymrkzu"
    dates = [r["observed"] for r in out["results"]]
    assert dates == sorted(dates, reverse=True)


def zero_is_not_missing():
    """A count of nothing, a station nobody measured and a missing number are three different answers."""
    out = read(PARK)
    empty = out["results"][0]
    assert (empty["species"], empty["outcome"], empty["birds_counted"]) == (None, "counted, no species recorded", 0)
    assert (out["meta"]["rows_with_a_bird"], out["meta"]["counts_of_zero"], out["meta"]["stations_not_measured"]) == (5, 1, 0)

    def abandon(_number, row):
        if row["occurrenceStatus"] == "NOT_DETECTED":
            row.update(eventRemarks="station not measured: Y | reason not measured: [Not Measured - plot abandoned]")
            row.pop("organismQuantity")
    row = read(PARK, rows_of(abandon))["results"][0]
    assert row["outcome"] == "station not measured" and row["not_measured_reason"] == "[Not Measured - plot abandoned]" and row["birds_counted"] is None

    def silent(_number, row):
        if row["occurrenceStatus"] == "NOT_DETECTED":
            row.pop("organismQuantity"), row.pop("eventRemarks")
    assert read(PARK, rows_of(silent))["results"][0]["outcome"] is None
    bare = read(TUI, rows_of(lambda _n, row: row.update(extensions={})))["results"][0]
    assert bare["heard"] is None and bare["seen"] is None and bare["conditions"] == {}


def lists_and_pages():
    assert [r["place"] for r in read(["places", "tongariro"])["results"]] == ["Tongariro National Park", "Tongariro Conservation Area"]
    assert read(["species", "--place", "tongariro"])["results"]
    many = read(["counts", "--place", "tongariro", "--limit", "2"])
    assert many["meta"]["order"] == "newest year first" and many["meta"]["latest_data"] == "2026-01-13"
    assert read([*TUI, "--offset", "8"])["meta"]["next_offset"] is None
    assert read([*TUI, "--offset", "11"])["error"]["code"] == 2


def genuinely_empty():
    out = read(["counts", "--species", "Eleusine indica"])
    assert "error" not in out and out["results"] == [] and not out["meta"]["partial"] and "No records match" in out["meta"]["notice"]


def odd_records():
    out = read(TUI, rows_of(lambda n, row: row.update(eventDate="unknown") if n == 0 else None))
    assert len(out["results"]) == 4 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
    assert read(TUI, rows_of(lambda _n, row: row.pop("eventDate")))["error"]["code"] == 6
    unnamed = read(TUI, rows_of(lambda _n, row: row.pop("scientificName")))["results"][0]
    assert unnamed["species"] is None and "could not match" in unnamed["note"]


def private_parts_left_out():
    text = json.dumps(read(TUI, rows_of(lambda _n, row: row.update(recordedBy="Example Ranger", fieldNotes="Example note", decimalLatitude=-41.123))))
    assert "Example" not in text and "41.123" not in text


def failures():
    assert read(TUI, lambda url, data: {**data, "error": "backend unavailable"})["error"]["code"] == 6
    lost = read([*TUI[:-1], "5", "--offset", "5"], rows_of(lambda n, r: r.update(eventDate=None) if not n else None))
    assert lost["meta"]["partial"] and lost["meta"]["next_offset"] is None
    def drift(url, data):
        if "occurrence/search" in url and "facet=occurrenceStatus" in url:
            data["count"] += 1
    assert read(TUI, drift)["error"]["code"] == 6
    row = cli.doc_records.common({"datasetKey": "test", "key": 1, "eventDate": "2026-09-27T00:15:00+00:00",
                                  "eventTime": "13:15:00 +1300"}, "test")
    assert row["observed"] == "2026-09-27T13:15:00+13:00"
    def unknown(_number, row):
        if row["occurrenceStatus"] == "NOT_DETECTED":
            row.pop("organismQuantity"), row.pop("eventRemarks")
    out = read(PARK, rows_of(unknown))
    assert out["meta"]["partial"] and out["meta"]["stations_not_measured"] == out["meta"]["counts_of_zero"] == 0
    assert gbif.number("NaN") is None
    assert read(TUI, fail=lambda _u: gbif.nzfetch.Blocked("HTTP 403"))["error"]["code"] == 4
    assert read(TUI, fail=lambda _u: gbif.nzfetch.FetchError("timed out"))["error"]["code"] == 5
    assert read(TUI, lambda url, data: {"results": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(TUI, lambda url, data: {**data, "facets": []} if "occurrence" in url else None)["error"]["code"] == 6
    uncited = read(TUI, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if "/dataset/" in url else None)
    assert uncited["meta"]["partial"] and uncited["meta"]["dataset"] is None and len(uncited["results"]) == 4
    for args in (["counts", "--species", "zzqq"], ["counts", "--region", "Otago"], ["counts", "--place", "Atlantis"], ["counts", "--offset", "90000"],
                 ["counts", "--year", "1999"], ["counts", "--limit", "0"], ["counts", "--species", ""], ["nope"], []):
        out = read(args)
        assert out["error"]["code"] == 2 and out["results"] == [], args


def printed():
    for args, text in ((TUI, "heard 1"), (PARK, "counted, no species recorded"), (["places", "tongariro"], "Tongariro National Park | ")):
        with patch.object(cli, "run", return_value=read(args)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert text in out.getvalue() and "Cite: " in out.getvalue()
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        assert cli.main(["counts", "--nope", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2


def main():
    scientific_subtree()
    untagged_names()
    dataset_name()
    common_name_pages()
    result = run_contract_test(SKILL)
    for check in (fixtures, zero_is_not_missing, lists_and_pages, genuinely_empty, odd_records, private_parts_left_out, failures, printed):
        check()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
