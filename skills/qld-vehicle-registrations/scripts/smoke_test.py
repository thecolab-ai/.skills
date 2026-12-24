#!/usr/bin/env python3
"""Exercise split registration files and one live year."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(year):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([year, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text()
    package, first, second = json.loads(sample)
    assert package["num_resources"] == len(package["resources"])

    def simulate(*responses, year="2026"):
        replies = [r if isinstance(r, Exception) else dict(success=True, result=r) for r in responses]
        with patch.object(cli.nzfetch, "fetch_json", side_effect=replies):
            return run(year)

    code, data = simulate(package, first, second)
    assert code == 0 and [r["transactions"] for r in data["results"]] == [33805, 8246]
    assert data["meta"]["latest_data"] == "2026-09-04" and "Partial" in data["meta"]["scope"]
    assert data["meta"]["total_transactions"] == 42051 and len(set(data["meta"]["queries"])) == 2
    # Both 2020 file titles omit "st" in Registration. Keep grouped rows synthetic.
    legacy = sample.replace("Vehicle Registration", "Vehicle Regiration").replace("2026", "2020")
    code, data = simulate(*json.loads(legacy), year="2020")
    assert code == 0 and data["meta"]["total_transactions"] == 42051
    assert simulate(*json.loads(legacy.replace("Regiration", "Other", 1)), year="2020")[0] == 6
    assert simulate(year="2016")[0] == 2
    assert simulate(package, year="2099")[0] == 2
    for files in (package["resources"][:1], package["resources"] * 2, []):
        assert simulate(dict(package, resources=files))[0] == 6
        assert simulate(dict(package, resources=files, num_resources=len(files)))[0] == 6
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(success=True, error="x", result=package)):
        assert run("2026")[0] == 6
    for old, new in (("27560", "0"), ("6245", "6244"), ("FUEL_TYPE", "FUEL"),
                     ("2026-01", "2025-01"), ("File 2", "File 3"), ("Electric", "")):
        assert old in sample
        assert simulate(*json.loads(sample.replace(old, new, 1)))[0] == 6
    zero = {"TRANSACTION_TYPE": None, "FUEL_TYPE": None, "start": None, "finish": None,
            "transactions": 0, "total": 0}
    assert simulate(package, first, dict(records=[]))[0] == 6
    assert simulate(package, first, dict(records=[dict(zero, total=1)]))[0] == 6
    response = dict(records=[zero])
    code, empty = simulate(package, response, response)
    from contract_test import assert_empty_text
    replies = [dict(success=True, result=r) for r in (package, response, response)]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies):
        assert_empty_text(cli.main, ["2026"], "Calendar year coverage unknown")
    assert code == 0 and empty["results"] == [] and empty["meta"].get("latest_data") is None
    code, mixed = simulate(package, first, response)
    assert code == 0 and len(mixed["results"]) == 2
    for rows in (second["records"][:1], second["records"] * 2, second["records"] * 50):
        assert simulate(package, first, dict(records=rows))[0] == 6
    code, data = simulate(package, first, cli.nzfetch.RateLimited("HTTP 429", retry_after="40"))
    assert code == 4 and data["error"]["retry_after"] == "40"
    assert simulate(cli.nzfetch.Blocked("HTTP 403"))[0] == 4
    assert simulate(cli.nzfetch.FetchError("timeout"))[0] == 5


def main():
    with patch.object(cli.time, "sleep"):
        fixtures()
    print("[PASS] fixture registration dates, parts, totals and failures")
    code, data = run("2025")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["meta"]["latest_data"].startswith("2025-")
    assert {r["transaction_type"] for r in data["results"]} == cli.KINDS
    assert any(r["fuel_type"] == "Electric" for r in data["results"])
    print("[PASS] live 2025", data["meta"]["total_transactions"], "transactions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
