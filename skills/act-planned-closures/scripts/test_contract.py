#!/usr/bin/env python3
"""Audit the skill and exercise ACT plans without network access."""
import io
from unittest.mock import patch
from contextlib import redirect_stdout
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("plan_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_redirects():
    from unittest import TestCase
    import cli

    url = cli.query("road")
    path, query = url.split("?")
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("%24", "$")
    invalid = (path, url + "&page=2", path + "/other?" + query)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"[]", "application/json", canonical)
        assert cli.fetch_json(url) == []
        for final in invalid:
            fetch.return_value = (b"[]", "application/json", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)


def check_optional_title():
    from copy import deepcopy
    from smoke_test import SAMPLE, run

    for kind, data in SAMPLE.items():
        legacy = deepcopy(data)
        legacy["fields"] = [f for f in legacy["fields"] if f["name"] != "projectTitle"]
        for feature in legacy["features"]:
            del feature["attributes"]["projectTitle"]
        rows = run(0, kind, "--json", data=legacy)["results"]
        assert rows == [dict(row, project_title=None) for row in run(0, kind, "--json")["results"]]
        legacy["fields"].pop()
        run(6, kind, "--json", data=legacy)
        miss = run(2, kind, "--street", "Nōsuch Way", "--json")
        assert miss["meta"]["total"] == 2 and miss["meta"]["returned"] == 0
        assert miss["meta"]["kind"] == kind and miss["meta"]["skipped_count"] == 0


def check_plan_details():
    from copy import deepcopy
    from smoke_test import SAMPLE, run
    import cli

    for kind in cli.LAYERS:
        assert "projectTitle" in cli.query(kind)
        sample = deepcopy(SAMPLE[kind])
        first, second = sample["features"]
        location = cli.fields(kind)[3]
        first["attributes"][location] = "Example Street.<br.> Weekends only.<b>"
        result = run(0, kind, "--json", data=sample)
        a, b = result["results"]
        assert a["project_title"] == "Sample works" and b["project_title"] is None
        assert a["closure_text"] == "Example Street. | Weekends only."
        with redirect_stdout(io.StringIO()) as out:
            cli.display(result)
        assert "Sample works" in out.getvalue()
        geo = run(0, kind, "--format=geojson", data=sample)
        assert geo["features"][0]["properties"]["project_title"] == "Sample works"
        for bad in (None, {}, {"attributes": None}, {"attributes": {"objectid": []}}):
            damaged = dict(sample, features=[first, bad])
            result = run(0, kind, "--json", data=damaged)
            assert result["results"] == [a] and result["meta"]["skipped_count"] == 1
            assert result["meta"]["skipped"] == ["feature 2"]
            miss = run(6, kind, "--street", "absent", "--json", data=damaged)
            assert miss["meta"]["skipped"] == ["feature 2"] and "Cannot confirm" in miss["error"]["message"]
        repeated = dict(sample, features=[first, second, second])
        result = run(0, kind, "--json", data=repeated, count=3)
        assert result["results"] == [a] and result["meta"]["skipped_count"] == 2
        assert all(str(b["object_id"]) in issue for issue in result["meta"]["skipped"])
        first["attributes"][location] = "<br.>"
        result = run(0, kind, "--json", data=sample)
        assert result["results"] == [b] and result["meta"]["skipped"] == [str(a["object_id"])]


if __name__ == "__main__":
    check_optional_title()
    check_redirects()
    check_plan_details()
    from smoke_test import SAMPLE, run
    import cli
    summary, blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for kind in cli.LAYERS:
        empty = run(0, kind, "--format=json", data=blank, count=summary["count"])
        assert empty["results"] == [] and "No plans listed" in empty["meta"]["warning"]
        # Earlier responses included the full layer schema even with zero plans.
        full = dict(SAMPLE[kind], features=[])
        assert run(0, kind, "--json", data=full, count=0)["results"] == []
        run(6, kind, "--json", data=dict(full, fields=[]), count=0)
        run(6, kind, "--json", data=dict(full, objectIdFieldName="other"), count=0)
        run(6, kind, "--json", data=dict(full, fields=full["fields"] * 2), count=0)
        for bad in ({"features": []}, dict(blank, next=2), dict(blank, objectIdFieldName="other")):
            run(6, kind, "--json", data=bad, count=0)
    run(6, "road", "--json", data=blank, count=1)
    for status, expected in ((429, 4), (503, 5), (400, 6)):
        run(expected, "road", "--json", data={"error": {"code": status}})
    for flags in (["--json"], []):
        args = ["road"] + flags
        with patch.object(cli, "fetch_json", side_effect=[summary, blank]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No plans listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    broken = dict(SAMPLE["road"], features=[*SAMPLE["road"]["features"][:1], {"attributes": {"objectid": -1}}])
    run(6, "road", "--street", "absent", "--json", data=broken)
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
