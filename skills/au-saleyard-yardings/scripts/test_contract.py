#!/usr/bin/env python3
"""Offline MLA yarding, directory and pagination checks."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DIR, REPORT = SAMPLE["directory"], SAMPLE["report"]
A, B, C = REPORT["data"]
TODAY = date(2026, 12, 24)


def report(*rows, count=None):
    return {**REPORT, "data": list(rows), "total number rows": len(rows) if count is None else count}


def run(*args, pages=None, directory=DIR, code=0):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[directory, *(pages or [REPORT])]):
        doc = cli.lookup(["Sheep", *args], TODAY)
        assert doc.get("error", {}).get("code", 0) == code, doc
        return doc


def checks():
    d = run("--json")
    assert [r["head_count"] for r in d["results"]] == [0, 8000, 2700]
    assert d["meta"]["start"] == "2026-12-17" and d["meta"]["end"] == "2026-12-23"
    assert d["meta"]["latest_data"] == "2026-12-18" and not d["meta"]["partial"]
    assert d["meta"]["credit"] == cli.CREDIT and d["meta"]["disclaimer"] == REPORT["Disclaimer"]
    assert run("--saleyard", "hamilTON")["results"] == [d["results"][-1]]
    assert run("--saleyard", "POW")["results"][0]["head_count"] == 0
    both = dict(DIR, data=[dict(r, saleyard_desc="Hámilton") if r["saleyard_id"] == "POW" else r
                           for r in DIR["data"]])
    assert len(run("--saleyard", "Hamilton", directory=both)["results"]) == 2
    for term in ["", "unknown", "hamilt"]:
        run("--saleyard", term, code=2)
    for end in ["2026-12-24", "2026-2-2", "2026-02-29", "0001-01-01", ""]:
        run("--end", end, code=2)
    empty = run(pages=[report()])
    assert empty["results"] == [] and "Actual yardings are unknown" in empty["meta"]["note"]
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[DIR, report()]):
        assert_empty_text(cli.main, ["Sheep"], "Actual yardings are unknown")
    nothing = report()
    for args in ((), ("--saleyard", "POW")):
        assert run(*args, directory=nothing, pages=[nothing])["results"] == []
        run(*args, directory=nothing, code=6)  # the report names yards the directory lacks
    run(pages=[dict(nothing, error={"message": "Service unavailable"})], code=6)
    run(directory=dict(DIR, data=[None, *DIR["data"][1:]]), pages=[nothing], code=6)
    assert cli.lookup(["goat"], TODAY)["error"]["code"] == 2
    for change in [dict(result_date="2026-12-16"), dict(category_desc="Lamb"), dict(state_id="NSW"),
                   dict(saleyard_id=[]), dict(tranx_type_id=""), dict(head_count=True), dict(head_count=-1),
                   dict(head_count=1.5), dict(head_count=None), dict(head_count=float("nan"))]:
        partial = run(pages=[report(dict(A, **change), B, C)])
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == d["results"][1:]
    run("--saleyard", "POW", pages=[report(None, B)], code=6)
    assert run(pages=[report(A, B, A)])["meta"]["skipped_count"] == 2
    assert run(pages=[report(A, dict(A, tranx_type_id="Prime"))])["meta"]["returned"] == 2
    directory = dict(DIR, data=[None, *DIR["data"][1:]])
    bad = run(directory=directory)
    assert bad["meta"]["directory_issues"] and bad["meta"]["returned"] == 2
    run(directory=report(A, count=2), code=6)
    run(pages=[report(A, count=2)], code=6)
    first = report(*[dict(A, tranx_type_id=f"Sale {i}") for i in range(100)], count=101)
    last = report(C, count=101)
    m = run(pages=[first, last])["meta"]
    assert m["returned"] == 101 and m["pages"] == 2 and m["report_urls"][1].endswith("page=2")
    run(pages=[first, report(C, count=102)], code=6)
    run(pages=[first, cli.nzfetch.FetchError("503")], code=5)
    run(directory=cli.nzfetch.Blocked("403"), code=4)
    limited = run(pages=[cli.nzfetch.RateLimited("429", retry_after="30")], code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report_doc = audit_skill(ROOT)
    checks()
    print(json.dumps(report_doc))
    raise SystemExit(0 if report_doc["ok"] else 1)
