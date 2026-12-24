#!/usr/bin/env python3
"""Exercise victim directory filters and catalogue failures offline."""
import csv
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    rows = sample["rows"]

    def run(*args, expected=0, failure=None, change=None, truncate=False, split=False, final=None):
        resource = sample["resource"].copy()
        stream = io.StringIO(newline="")
        csv.writer(stream).writerows(rows)
        body = stream.getvalue().encode("cp1252")
        resource.update(hash=hashlib.md5(body, usedforsecurity=False).hexdigest())
        resource.update(change or {})
        dataset = dict(id=cli.PACKAGE, license_title=cli.LICENCE, resources=[resource] * (2 if split else 1))
        payload = (body[:-20] if truncate else body, "application/csv", final or resource["url"])
        with patch.object(cli.nzfetch, "fetch_json", return_value=dict(success=True, result=dataset)), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[failure or payload]):
            result = cli.lookup(list(args))
        assert result.get("error", {}).get("code", 0) == expected, result.get("error")
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"]
        return result

    complete = run()
    meta = complete["meta"]
    assert not meta["partial"] and meta["total"] == 6 and meta["paging_complete"]
    assert meta["skipped_count"] == 0
    assert len(run("--region", "Greater Brisbane")["results"]) == 4
    local, = run("--region", "Central Queensland", "--name", "LAUREL")["results"]
    assert local["phone"] is None and local["audience"] is None
    assert "Central Queensland" in local["service_regions"] and "Central Queensland" not in local["search_regions"]
    assert len(run("--region", "Far North Queensland")["results"]) == 2
    assert len(run("--support", "Victims of sexual offences")["results"]) == 2
    assert len(run("--region", "Statewide", "--support", "counselling")["results"]) == 1
    legal, = run("--category", "legal", "--audience", "disability")["results"]
    assert legal["name"].endswith("(QAI)") and legal["website"].endswith("org.au/")
    for args in [("--region", "Queensland"), ("--name", "Unknownville"), ("--audience", "nonsense")]:
        run(*args, expected=2 if not meta["warnings"] else 6)
    run("--support", " ", expected=2)
    run(split=True, expected=6)
    run(truncate=True, expected=6)
    run(change={"last_modified": "2099-01-01T10:00:00"}, expected=6)
    assert run(change={"last_modified": "2000-01-01T00:00:00"})["meta"]["warnings"]
    run(change={"url": "https://example.org/other.csv"}, expected=6)
    run(expected=4, failure=cli.nzfetch.Blocked("403"))
    run(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    # The portal redirects a download to its file store. Any other destination is refused.
    resource = sample["resource"]
    name = resource["id"] + "/" + resource["url"].rpartition("/")[2] + "?ETag=1"
    run(final=cli.HOST + "/ckan-opendata-attachments-prod/resources/" + name)
    for final in (cli.HOST + "/", cli.HOST + "/store/resources/other" + name, "https://example.org/a/resources/" + name):
        run(final=final, expected=6)
    error = run(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert error["error"]["retry_after"] == "40"
    rows[1][0] = ""
    rows[2][4] = "1800 123"
    rows[3].pop()
    rows[4][5] = "javascript:void"
    rows[5][3] = "Service – description"
    result = run()
    assert result["meta"]["partial"] and result["meta"]["skipped_rows"] == [1, 3]
    assert result["results"][0]["phone"] is None and result["results"][1]["website"] is None
    assert result["results"][2]["description"] == "Service – description"
    run("--name", "Anglicare", expected=6)
    rows[0][0] = "Other"
    run(expected=6)
    del rows[1:]
    rows[0] = cli.FIELDS
    empty = run()
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Current availability unknown")
    rows.clear()
    run(expected=6)


if __name__ == "__main__":
    with patch.object(cli.time, "sleep") as pause:
        assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
        assert not cli.plain(" ’ ")
        report = audit_skill(ROOT)
        check_fixtures()
        print(json.dumps(report))
        pause.assert_any_call(10)
    raise SystemExit(0 if report["ok"] else 1)
