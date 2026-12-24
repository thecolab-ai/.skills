#!/usr/bin/env python3
"""Exercise both catalogue resources offline."""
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

    def run(*args, expected=0, failure=None, change=None, truncate=False, final=None):
        key = "venues" if args[0] == "companion" else "offers"
        resource = sample[key]["resource"].copy()
        stream = io.StringIO(newline="")
        csv.writer(stream).writerows(sample[key]["rows"])
        body = stream.getvalue().encode()
        resource.update(hash=hashlib.md5(body, usedforsecurity=False).hexdigest())
        resource.update(change or {})
        dataset = dict(id=cli.PACKAGE, license_title=cli.LICENCE, resources=[resource])
        payload = (body[:-20] if truncate else body, "application/csv", final or resource["url"])
        with patch.object(cli.nzfetch, "fetch_json", return_value=dict(success=True, result=dataset)), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[failure or payload]):
            result = cli.lookup(list(args))
        assert result.get("error", {}).get("code", 0) == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"]
        return result

    zoo, = run("seniors", "--name", "australia zoo", "--suburb", "Beerwah")["results"]
    assert zoo["discount"].startswith("$64.95") and zoo["flags"]["Carer Scheme Flag"] == "No"
    run("carer", "--name", "Zoo", expected=2)
    dentist, = run("carer", "--category", "Health", "--postcode", "4870")["results"]
    assert "gap amount" in dentist["discount"]
    venues = run("companion", "--name", "EVENT")["results"]
    assert [v["address"] for v in venues] == ["Myer Centre", "Uptown Brisbane"]
    assert "discount" not in venues[0]
    assert run("companion")["results"][0]["category"] is None
    run("unknown", expected=2)
    run("companion", "--name", "  ", expected=2)
    run("carer", "--postcode", "123", expected=2)
    run("seniors", truncate=True, expected=6)
    run("carer", change={"last_modified": "2099-01-01T10:00:00"}, expected=6)
    assert run("carer", change={"last_modified": "2000-01-01T00:00:00"})["meta"]["warnings"]
    run("carer", change={"url": "https://example.org/other.csv"}, expected=6)
    run("carer", expected=4, failure=cli.nzfetch.Blocked("403"))
    run("seniors", expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    # The portal redirects a download to its file store. Any other destination is refused.
    resource = sample["venues"]["resource"]
    name = resource["id"] + "/" + resource["url"].rpartition("/")[2] + "?ETag=1"
    run("companion", final=cli.HOST + "/ckan-opendata-attachments-prod/resources/" + name)
    for final in (cli.HOST + "/", cli.HOST + "/store/resources/other" + name, "https://example.org/a/resources/" + name):
        run("companion", final=final, expected=6)
    error = run("companion", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert error["error"]["retry_after"] == "40"
    rows = sample["offers"]["rows"]
    rows[1][11] = "unknown"
    rows[2][13] += "\nSeniors week 2017"
    result = run("seniors")
    assert result["meta"]["partial"] and result["meta"]["skipped"][0]["data_row"] == 1
    assert len(result["results"]) == 2 and result["results"][0]["warning"]
    run("carer", expected=6)
    rows[0][13] = "Changed"
    run("seniors", expected=6)
    del rows[1:]
    rows[0] = cli.OFFERS
    empty = run("seniors")
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Current availability unknown")
    rows.clear()
    run("seniors", expected=6)


if __name__ == "__main__":
    with patch.object(cli.time, "sleep") as pause:
        assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
        assert not cli.plain(" ’ ")
        report = audit_skill(ROOT)
        check_fixtures()
        print(json.dumps(report))
        pause.assert_any_call(10)
    raise SystemExit(0 if report["ok"] else 1)
