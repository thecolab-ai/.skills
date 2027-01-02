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
PARK = ["devices", "--place", "hakatere", "--year", "2026", "--limit", "80"]
TRAPS = ["devices", "--device", "trap", "--place", "fiordland", "--year", "2012", "--limit", "4"]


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


def fixtures():
    out = read(PARK)
    info = out["meta"]
    assert info["records_by_status"] == {"possum sign": 2, "no possum sign": 38, "no reading": 40} and info["matching"] == 80
    marked = [r for r in out["results"] if r["outcome"] == "possum sign"]
    assert len(marked) == 2 and all((r["result"], r["device"], r["observed"], r["night"]) == ("Possum bite marks", "chewcard", "2026-01-28", 1) for r in marked)
    assert info["records_by_device"] == {"chewcard": 80, "waxtag": 0, "trap": 0} and info["latest_data"] == "2026-01-28"
    assert info["dataset"]["doi"] == "10.15468/rs2z69" and info["licence"] == "CC BY 4.0" and not info["partial"]


def unset_devices_are_not_possums():
    """GBIF files DOC's unset devices as DETECTED. The totals and the rows must both take them out."""
    unset = [r for r in read(PARK)["results"] if r["outcome"] == "no reading"]
    assert len(unset) == 40 and {r["result"] for r in unset} == {"Device not set"}
    assert all(r["line_measured"] is False and "plot abandoned" in r["line_not_measured_reason"] for r in unset)

    def unmarked(_number, row):  # should GBIF stop marking them, the remark still tells
        row.update(issues=[], occurrenceStatus="DETECTED") if "not set" in row["occurrenceRemarks"] else None
    assert sum(r["outcome"] == "possum sign" for r in read(PARK, rows_of(unmarked))["results"]) == 2

    def fewer(url, data):
        for facet in data.get("facets", []):
            if facet["field"] == "OCCURRENCE_STATUS":
                facet["counts"] = [{"name": "NOT_DETECTED", "count": 80}]
    assert read(PARK, fewer)["error"]["code"] == 6


def traps():
    out = read(TRAPS)
    assert {r["device"] for r in out["results"]} == {"trap"} and out["meta"]["order"] == "newest year first" and out["meta"]["next_offset"] == 4
    assert out["meta"]["latest_data"] == "2012-12-18" and any(r["result"] == "Still set" and r["outcome"] == "no possum sign" for r in out["results"])

    def weigh(_number, row):
        row.update(occurrenceStatus="DETECTED", issues=[], occurrenceRemarks="night 2 result: Male adult")
        items = next(iter(row["extensions"].values()))
        term = next(k for k in items[0] if k.endswith("measurementType")).removesuffix("Type")
        items.append({term + "Type": "night 2 weight", term + "Value": "2850", term + "Unit": "g"})
    row = read(TRAPS, rows_of(weigh))["results"][0]
    assert (row["outcome"], row["result"], row["night"], row["possum_weight_g"]) == ("possum sign", "Male adult", 2, 2850)
    assert all(r["possum_weight_g"] is None for r in out["results"])


def lists_and_pages():
    assert read(["places", "arthur"])["results"] == [{"place": "Arthur's Pass National Park", "records": 1920}]
    page = read(["devices", "--place", "hakatere", "--year", "2026"])
    assert page["meta"]["returned"] == 20 and page["meta"]["next_offset"] == 20
    assert read([*PARK, "--offset", "80"])["error"]["code"] == 2


def genuinely_empty():
    out = read(["devices", "--device", "waxtag", "--year", "2026"])
    assert "error" not in out and out["results"] == [] and not out["meta"]["partial"] and "No records match" in out["meta"]["notice"]


def odd_records():
    out = read(PARK, rows_of(lambda n, row: row.pop("occurrenceRemarks") if n == 0 else None))
    assert len(out["results"]) == 79 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
    assert read(PARK, rows_of(lambda _n, row: row.pop("occurrenceRemarks")))["error"]["code"] == 6
    bare = read(PARK, rows_of(lambda _n, row: (row.pop("fieldNotes"), row.pop("eventRemarks"), row.update(extensions={}))))["results"][0]
    assert bare["device_number"] is None and bare["line_measured"] is None and bare["rain_overnight"] is None
    text = json.dumps(read(PARK, rows_of(lambda _n, row: row.update(recordedBy="Example Ranger", fieldNotes="transect notes: Example farm", decimalLatitude=-41.123))))
    assert "Example" not in text and "41.123" not in text


def failures():
    out = read(PARK, rows_of(lambda n, r: r.pop("occurrenceStatus") if "Possum" in r["occurrenceRemarks"] else None))
    assert out["meta"]["partial"] and out["meta"]["skipped"] == 2
    def drift(url, data):
        if "occurrence/search" in url and "facet=occurrenceStatus" in url:
            data["count"] += 1
    assert read(PARK, drift)["error"]["code"] == 6
    row = cli.doc_records.common({"datasetKey": "test", "key": 1, "eventDate": "2026-09-27T00:15:00+00:00",
                                  "eventTime": "13:15:00 +1300"}, "test")
    assert row["observed"] == "2026-09-27T13:15:00+13:00"
    lost = read([*PARK[:-1], "39", "--offset", "40"], rows_of(lambda n, r: r.update(eventDate=None) if not n else None))
    assert lost["meta"]["partial"] and lost["meta"]["next_offset"] is None
    assert read(PARK, lambda url, data: {**data, "error": "backend unavailable"})["error"]["code"] == 6
    def unflagged(url, data):
        for facet in data.get("facets", []):
            if facet["field"] == "ISSUE":
                facet["counts"] = []
        for r in data.get("results", []):
            r["issues"] = []
    out = read(PARK, unflagged)
    assert out["meta"]["records_by_status"]["no reading"] == 40
    assert out["meta"]["records_by_status"]["possum sign"] == 2
    assert gbif.number("NaN") is None
    assert read(PARK, fail=lambda _u: gbif.nzfetch.Blocked("HTTP 403"))["error"]["code"] == 4
    assert read(PARK, fail=lambda _u: gbif.nzfetch.FetchError("timed out"))["error"]["code"] == 5
    assert read(PARK, lambda url, data: {"results": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(PARK, lambda url, data: {**data, "facets": []} if "occurrence" in url else None)["error"]["code"] == 6
    uncited = read(PARK, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if "/dataset/" in url else None)
    assert uncited["meta"]["partial"] and uncited["meta"]["dataset"] is None and uncited["results"]
    for args in (["devices", "--region", "Otago"], ["devices", "--place", "Atlantis"], ["devices", "--offset", "200000"], ["devices", "--year", "1999"],
                 ["devices", "--limit", "0"], ["devices", "--place", ""], ["devices", "--device", "camera"], ["nope"], []):
        out = read(args)
        assert out["error"]["code"] == 2 and out["results"] == [], args


def printed():
    for args, text in ((PARK, "possum sign | night 1: Possum bite marks"), (TRAPS, "By device: chewcard 0, waxtag 0, trap 1600"), (["places", "arthur"], "National Park | 1920")):
        with patch.object(cli, "run", return_value=read(args)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert text in out.getvalue() and "Cite: " in out.getvalue()
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        assert cli.main(["devices", "--nope", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2


def main():
    result = run_contract_test(SKILL)
    for check in (fixtures, unset_devices_are_not_possums, traps, lists_and_pages, genuinely_empty, odd_records, failures, printed):
        check()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
