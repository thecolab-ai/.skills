#!/usr/bin/env python3
"""Audit the skill and exercise toll searches without network access."""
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
        result["checks"].append("toll_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_answers():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import cli
    from smoke_test import SAMPLE, invoke

    doc = json.loads(SAMPLE.read_text())["html"]
    for query, name in (("North Ryde", "Hills M2 Motorway"), ("M2 – NCX", "Hills M2 Motorway"),
                        ("Military Road E–Ramp", "Lane Cove Tunnel"),
                        ("Sir John Young Crescent", "Cross City Tunnel"),
                        ("M5 SouthWest", "M5 South-West Motorway"), ("North Connex", "NorthConnex")):
        road, = invoke(doc, road=query)["results"]
        assert road["road"] == name
    invoke(doc, 2, "capped")
    for replacement in ("", "Another Ramp"):
        damaged = doc.replace("Military Road E-Ramp", replacement, 1)
        assert invoke(damaged)["meta"]["skipped_roads"] == ["Lane Cove Tunnel"]
        invoke(damaged, 6, "Military Road")
    invoke(doc.replace("<html>", "<html><link rel = 'next' href='?page=2'>"), 6)
    partial = doc.replace("$32.23", "\ufffd", 1)
    result = invoke(partial, road="NorthConnex")
    assert result["meta"]["skipped_roads"] == ["Hills M2 Motorway"]
    invoke(partial, 6, "North Ryde")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(doc.encode(), "", cli.URL + "/other")), \
            redirect_stdout(StringIO()):
        assert cli.main(["--json"]) == 6


if __name__ == "__main__":
    check_answers()
    import cli
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
