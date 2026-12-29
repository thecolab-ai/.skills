#!/usr/bin/env python3
"""Audit the skill and exercise Moreton Bay closures without network access."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    import cli
    from smoke_test import run, SAMPLE
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "fetch_json", return_value=error), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == expected
    fixtures = Path(__file__).parents[1] / "tests/fixtures"
    blank = json.loads((fixtures / "empty.json").read_text())
    count = (fixtures / "empty-count.json").read_bytes()
    empty = run(0, "--json", data=blank, count=0)
    assert empty["results"] == [] and "No reports listed" in empty["meta"]["warning"]
    full_schema = dict(SAMPLE, features=[])
    assert run(0, "--json", data=full_schema, count=0)["results"] == []
    duplicate = [*SAMPLE["fields"], SAMPLE["fields"][0]]
    run(6, "--json", data=dict(SAMPLE, fields=duplicate))
    for bad in (dict(full_schema, fields=duplicate), dict(full_schema, fields=[]), dict(blank, next=2), dict(blank, error="maintenance"),
                dict(blank, uniqueIdField=None), dict(blank, features=[{}])):
        run(6, "--json", data=bad, count=0)
    run(6, "--json", data=blank, count=1)
    for count_url, target, code in ((cli.COUNT, cli.QUERY.replace(",", "%2C"), 0),
                                    (cli.COUNT, cli.QUERY.split("?")[0], 6),
                                    (cli.COUNT.split("?")[0], cli.QUERY, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (count, "", count_url), (json.dumps(blank).encode(), "", target)]), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == code
    check_roads()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("closure_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_roads():
    from copy import deepcopy
    import cli
    from smoke_test import run, SAMPLE
    layer = deepcopy(SAMPLE)
    attrs = layer["features"][0]["attributes"]
    attrs["ROAD"] = "Arthur Drewett Drive Overpass"
    assert run(0, "--road", "Arthur Dr", "--json", data=layer)["meta"]["returned"] == 1
    attrs.update(ROAD="O'Brien Road", LOCATION="O'Brien Road at Creek Bridge")
    row, = run(0, "--road", "O’Brien Rd.", "--json", data=layer)["results"]
    assert row["location"] == attrs["LOCATION"]
    attrs["DESCRIPTION"] = " "
    with redirect_stdout(io.StringIO()) as out:
        cli.display(run(0, "--road", "O’Brien Rd", "--json", data=layer))
    assert attrs["LOCATION"] in out.getvalue()
    for short, full in (("Ave", "Avenue"), ("St", "Street"), ("Dr", "Drive")):
        attrs["ROAD"] = "Sample " + full
        assert run(0, "--road", "Sample " + short, "--json", data=layer)["meta"]["returned"] == 1
    attrs["ROAD"] = "D'Aguilar Highway"
    assert run(0, "--road", "D’Aguilar Hwy", "--json", data=layer)["meta"]["returned"] == 1
    attrs["STATUS"] = ""
    doc = run(0, "--format=geojson", data=layer)
    assert len(doc["features"]) == 4 and doc["meta"]["total"] == 5
    assert doc["meta"]["skipped_count"] == 1 and "D'Aguilar" in doc["meta"]["skipped"][0]
    assert "D'Aguilar" in doc["meta"]["warning"]
    run(6, "--road", "D’Aguilar", "--json", data=layer)
    run(6, "--json", data=dict(layer, features=[None] * 5))
    # A bad status must not conceal a duplicate point ID.
    attrs["OBJECTID"] = layer["features"][-1]["attributes"]["OBJECTID"]
    run(6, "--json", data=layer)


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
