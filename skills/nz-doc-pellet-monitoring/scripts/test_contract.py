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
DEER = ["ungulates", "--place", "fiordland", "--year", "2026", "--limit", "15"]
PISA = ["rabbits-hares", "--place", "pisa", "--year", "2026"]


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
    out = read(DEER)
    info = out["meta"]
    row = next(r for r in out["results"] if r["observed"] == "2026-01-27")
    assert (row["pellets"], row["plots_with_pellets"], row["plots_searched"], row["effort_pct"], row["plot_radius_m"]) == (268, 11, 120, 100, 1)
    assert row["animal"].startswith("ungulates") and row["recorded_as"] == "detected"
    assert info["matching"] == 15 and info["records_by_status"] == {"not detected": 8, "detected": 7} and info["latest_data"] == "2026-04-18"
    assert info["dataset"]["doi"] == "10.15468/hsem2r" and not info["partial"]


def rabbits_and_hares():
    out = read(PISA)
    rows = {(r["animal"], r["plot_radius_m"]): r for r in out["results"]}
    assert set(rows) == {("rabbit", 1), ("rabbit", 0.18), ("hare", 1), ("hare", 0.18)}
    hare = rows["hare", 0.18]
    assert (hare["pellets"], hare["plots_with_pellets"], hare["plots_searched"]) == (44, 15, 120)
    assert rows["hare", 1]["pellets"] is None and "found or not found" in rows["hare", 1]["note"]
    assert out["meta"]["rows_by_method"] == {"rabbit and hare pellet counts": 2, "ungulate pellet counts": 2}
    for animal in ("rabbit", "hare"):
        only = read([*PISA, "--animal", animal])["results"]
        assert len(only) == 2 and {r["animal"] for r in only} == {animal}
    swapped = read([*PISA, "--animal", "hare"], rows_of(lambda _n, row: row.update(species="Oryctolagus cuniculus")))
    assert swapped["error"]["code"] == 6


def missing_is_not_zero():
    """Nothing found on 120 plots, and a row with no plots at all, are different answers."""
    rows = read(DEER)["results"]
    searched = next(r for r in rows if r["recorded_as"] == "not detected" and r["plots_searched"])
    unknown = next(r for r in rows if r["recorded_as"] == "not detected" and not r["plots_searched"])
    assert searched["pellets"] is None and "note" not in searched
    assert unknown["plots_searched"] is None and "may not have been searched" in unknown["note"]


def lists_and_pages():
    assert read(["places", "pisa"])["results"][0]["place"] == "Pisa Conservation Area"
    assert read(["places", "pisa", "--survey", "rabbits-hares"])["results"] == [{"place": "Pisa Conservation Area", "records": 20}]
    page = read(DEER[:-1] + ["10"])
    assert page["meta"]["returned"] == 10 and page["meta"]["next_offset"] == 10
    assert read([*DEER, "--offset", "15"])["error"]["code"] == 2
    many = read(["ungulates", "--limit", "1"])
    assert many["meta"]["order"] == "newest year first" and many["meta"]["latest_data"] == "2026-04-18"


def genuinely_empty():
    out = read(["ungulates", "--place", "pisa", "--year", "2012"])
    assert "error" not in out and out["results"] == [] and not out["meta"]["partial"] and "No records match" in out["meta"]["notice"]


def odd_records():
    out = read(DEER, rows_of(lambda n, row: row.update(eventDate="unknown") if n == 0 else None))
    assert len(out["results"]) == 14 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
    assert read(DEER, rows_of(lambda _n, row: row.pop("eventDate")))["error"]["code"] == 6
    text = json.dumps(read(DEER, rows_of(lambda _n, row: row.update(recordedBy="Example Ranger", decimalLatitude=-41.123))))
    assert "Example" not in text and "41.123" not in text


def failures():
    assert read(DEER, lambda url, data: {**data, "error": "backend unavailable"})["error"]["code"] == 6
    def drift(url, data):
        if "occurrence/search" in url and "facet=occurrenceStatus" in url:
            data["count"] += 1
    assert read(DEER, drift)["error"]["code"] == 6
    row = cli.doc_records.common({"datasetKey": "test", "key": 1, "eventDate": "2026-09-27T00:15:00+00:00",
                                  "eventTime": "13:15:00 +1300"}, "test")
    assert row["observed"] == "2026-09-27T13:15:00+13:00"
    lost = read([*DEER[:-1], "7", "--offset", "7"], rows_of(lambda n, r: r.update(eventDate=None) if not n else None))
    assert lost["meta"]["partial"] and lost["meta"]["next_offset"] is None
    def no_effort(_n, row):
        for key, items in row.get("extensions", {}).items():
            if key.endswith("/MeasurementOrFact"):
                items[:] = [i for i in items if not any(v in ("hare plot number count", "hare plot effort pct") for v in i.values())]
    out = read(PISA, rows_of(no_effort))
    counted = next(r for r in out["results"] if r["pellets"] == 44)
    assert counted["plots_searched"] is None and "no pellet" not in counted["note"]
    with redirect_stdout(io.StringIO()) as text:
        cli.show(out)
    assert "44 pellets" in text.getvalue() and "None%" not in text.getvalue()
    assert gbif.number("NaN") is None
    assert read(DEER, fail=lambda _u: gbif.nzfetch.Blocked("HTTP 403"))["error"]["code"] == 4
    assert read(DEER, fail=lambda _u: gbif.nzfetch.FetchError("timed out"))["error"]["code"] == 5
    assert read(DEER, lambda url, data: {"results": []} if "occurrence" in url else None)["error"]["code"] == 6
    assert read(DEER, lambda url, data: {**data, "facets": []} if "occurrence" in url else None)["error"]["code"] == 6
    uncited = read(DEER, fail=lambda url: gbif.nzfetch.FetchError("HTTP 503") if "/dataset/" in url else None)
    assert uncited["meta"]["partial"] and uncited["meta"]["dataset"] is None and uncited["results"]
    for args in (["ungulates", "--region", "Otago"], ["ungulates", "--place", "Atlantis"], ["ungulates", "--offset", "9000"], ["ungulates", "--year", "1999"],
                 ["ungulates", "--limit", "0"], ["ungulates", "--place", ""], ["rabbits-hares", "--animal", "deer"], ["nope"], []):
        out = read(args)
        assert out["error"]["code"] == 2 and out["results"] == [], args


def printed():
    for args, text in ((DEER, "268 pellets, 11 plots with pellets"), (PISA, "44 pellets"), (["places", "pisa"], "Pisa Conservation Area | ")):
        with patch.object(cli, "run", return_value=read(args)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert text in out.getvalue() and "Cite: " in out.getvalue()
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        assert cli.main(["ungulates", "--nope", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2


def main():
    result = run_contract_test(SKILL)
    for check in (fixtures, rabbits_and_hares, missing_is_not_zero, lists_and_pages, genuinely_empty, odd_records, failures, printed):
        check()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
