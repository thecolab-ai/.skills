#!/usr/bin/env python3
"""Run the CLI audit and offline export checks."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402

def check_empty():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import cli
    info = {"dataset_id": "animal-related-complaints", "data_visible": True,
            "metas": {"default": {"data_processed": "2026-10-15T06:34:16Z", "records_count": 0}}}
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    for wrong in (dict(info, data_visible=False), dict(info, dataset_id="other")):
        with patch.object(cli, "fetch_json", side_effect=[wrong, empty]):
            assert smoke_test.run()[0] == 6
    for bad in (dict(empty, next="page2"), dict(empty, error="Maintenance")):
        with patch.object(cli, "fetch_json", side_effect=[info, bad]):
            assert smoke_test.run()[0] == 6
    for wrong in (False, 1):
        with patch.object(cli, "fetch_json", side_effect=[info, dict(empty, total_count=wrong)]):
            assert smoke_test.run()[0] == 6
    with patch.object(cli, "fetch_json", side_effect=[info, empty]):
        assert smoke_test.run("--quarter", "2026-Q3")[0] == 0
    url = cli.COUNTS
    base, query = url.split("?")
    equivalent = base + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    first = (json.dumps(info).encode(), "application/json", cli.DATASET)
    for final in [equivalent, base, url + "&page=2", url.replace(base, base + "/other")]:
        reply = (json.dumps(empty).encode(), "application/json", final)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, reply]):
            assert smoke_test.run()[0] == (0 if final == equivalent else 6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=[info, empty]), redirect_stdout(io.StringIO()) as out:
            status = cli.main(flags)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_queries():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    rows = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    info = {"dataset_id": "animal-related-complaints", "data_visible": True,
            "metas": {"default": {"data_processed": "2026-10-15T06:34:16Z", "records_count": 8}}}
    periods = {"total_count": 1, "results": [{"quarter": "2026-q3", "reports": 8}]}

    def query(*args, sample=rows, code=0):
        with patch.object(cli, "fetch_json", side_effect=[info, periods, sample]):
            status, data = smoke_test.run(*args)
        assert status == code, data
        return data

    assert query("--quarter", "2026–Q3")["meta"]["quarter"] == "2026-q3"
    # A recognisable foreign quarter invalidates the entire export, even
    # when written in one of the alternate spellings accepted by the CLI.
    for other in ("2025-Q4", " 2025–Q4 "):
        query(sample=[dict(rows[0], quarter=other), *rows[1:]], code=6)
    assert query("--type", "“Unregistered–dōg”", "--suburb", "Albion")["meta"]["matched_reports"] == 4
    sample = [dict(rows[0], category_nature="Attack by Dog", category_type="On Dog",
                   category_reporting_level="Dog off-leash"), *rows[1:]]
    m = query("--nature", "Attack by Dog", "--reporting-level", "Dog off–leash", sample=sample)["meta"]
    assert m["matched_reports"] == 1 and m["quarter_reports"] == 8 and m["reports_without_suburb"] == 1
    assert m["filters"] == {"category_nature": "Attack by Dog", "category_reporting_level": "Dog off–leash"}
    query("--nature", "Attack", sample=sample, code=2)
    query("--type", "Attack by Dog", sample=sample, code=2)
    for flag in ("--type", "--nature", "--reporting-level"):
        query(flag, "’", code=2)

    for bad in (None, {}, dict(rows[0], category_type=None), dict(rows[0], location_suburb=[]),
                dict(rows[0], quarter="malformed"), dict(rows[0], quarter_index="7²")):
        broken = [bad, *rows[1:]]
        m = query(sample=broken)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "row 1" in m["skipped"][0]
        assert m["matched_reports"] == 7 and m["reports_without_suburb"] == 1
        assert "Partial" in m["warning"]
        query("--suburb", "Missing", sample=broken, code=6)
    duplicated = [rows[1], *rows[1:]]
    m = query(sample=duplicated)["meta"]
    assert m["skipped_count"] == 2 and m["matched_reports"] == 6
    assert all("index 102" in item for item in m["skipped"])
    with redirect_stdout(io.StringIO()) as out:
        cli.display(query("--nature", "Animal", sample=duplicated))
    assert "Nature | Animal" in out.getvalue()
    assert "Skipped row 2 (index 102)" in out.getvalue()
    query(sample=[{}] * 8, code=6)


if __name__ == "__main__":
    check_queries()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
    report["checks"].append("complaint_groups")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
