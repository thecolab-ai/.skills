#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
from smoke_test import check_fixtures, offline
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from provenance import (  # noqa: E402
    error_envelope,
    provenance,
    result_envelope,
)

def check_provenance_contract() -> None:
    check_fixtures()

    # Synthetic metadata tests do not claim a live source or a verified licence.
    meta = provenance("https://example.invalid/data", "Fixture publisher")
    assert "licence" not in meta and "latest_data" not in meta
    cached = provenance(
        "https://example.invalid/data", "Fixture publisher",
        licence="Fixture terms", latest_data="2026-09", retrieved_at="2026-10-01T01:02:03Z",
    )
    assert cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09"
    assert cached["retrieved_at"] == "2026-10-01T01:02:03Z"
    normalised = provenance(
        "https://example.invalid/data", "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    assert normalised["retrieved_at"] == cached["retrieved_at"]
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    assert result_envelope([], cached)["results"] == []
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    assert failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60"



def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "reporting_periods"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_empty():
    import cli
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    count = (fixtures / "empty-count.json").read_bytes()
    rows = (fixtures / "empty-rows.json").read_bytes()
    canonical = cli.BASE + "?%24limit=1001&%24select=%2A%2C%3Aupdated_at"
    replies = [(count, "application/json", cli.TOTAL), (rows, "application/json", canonical)]
    for flags in (["--json"], []):
        args = ['infection'] + flags
        out = io.StringIO()
        with (patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No rates listed" in text

    null_max = (b'[{"count":"0","max_updated_at":null}]', "", cli.TOTAL)
    with patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[null_max, replies[1]]):
        assert cli.lookup(["infection"])["meta"]["total"] == 0

    sample = json.loads((fixtures / "source-sample.json").read_text())
    damaged = {"count": str(len(sample)), "max_updated_at": sample[0][":updated_at"], "error": "unavailable"}
    with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[damaged], sample]):
        assert cli.lookup(["infection"])["error"]["code"] == 6
    for first, last in [((count, "", cli.BASE), replies[1]),
                        (replies[0], (rows, "", cli.BASE)),
                        (replies[0], (rows, "", cli.URL + "&$where=1%3D0")),
                        ((b'[{"count":"0","error":"unavailable"}]', "", cli.TOTAL), replies[1]),
                        (replies[0], (b"<html>Maintenance</html>", "", cli.URL))]:
        with patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, last]):
            assert cli.lookup(["infection"])["error"]["code"] == 6


def check_filters_and_coverage():
    import cli
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch

    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    for name, key in (("‘Nōrth–Canberra Hospital’", "north"), ("North Canberra", "north"),
                      ("Canberra Hospital", "canberra"), ("University of Canberra Hospital", "university"),
                      ("ACT", "act")):
        result = offline(rows, "infection", "--location", name)
        assert [r["location"] for r in result["results"]] == [cli.LOCATIONS[key]]
    assert offline(rows, "hygiene", "--location", "North Canberra Hospital")["error"]["code"] == 2
    assert offline(rows, "infection", "--location", "’")["error"]["code"] == 2
    historical = offline(rows, "infection", "--month", "2025–10", "--location", "university")
    assert historical["results"][0]["monthly_outcome"] == 0
    audits = offline(rows, "‘Hygīene’", "--location", "ACT")
    assert audits["meta"]["audit_months"] == ["2023-10", "2025-10", "2026-03"]
    gap = offline(rows, "hygiene", "--month", "2026-08")
    assert gap["error"]["code"] == 2 and "2025-10" in gap["error"]["message"]
    damaged = [dict(r, monthly_outcome="?") if r["time_period"] == "Oct 2025"
               and r["unit_of_measure"] == "Percentage" else r for r in rows]
    partial = offline(damaged, "hygiene")
    assert partial["meta"]["audit_months"] == ["2023-10", "2026-03"]
    issue, = partial["meta"]["skipped"]
    assert issue["time_period"] == "Oct 2025" and issue["location"] == "ACT"
    assert issue["measure"] == cli.MEASURES["hygiene"]
    assert offline(damaged, "hygiene", "--month", "2025-10")["error"]["code"] == 6
    latest_bad = [dict(r, monthly_outcome="?") if r["time_period"] == "Mar 2026" else r for r in rows]
    historical = offline(latest_bad, "hygiene", "--month", "2023-10")
    assert historical["meta"]["partial"]
    assert historical["meta"]["latest_data"] == historical["meta"]["audit_months"][-1] == "2025-10"
    assert offline(latest_bad, "hygiene")["error"]["code"] == 6
    assert offline([], "hygiene", count=0)["error"]["code"] == 6  # non-null update on empty table
    with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[{"count": "0"}], []]):
        assert cli.lookup(["hygiene"])["meta"]["audit_months"] == []
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["hygiene"]) == 0
    assert "Published audits 2023-10, 2026-03" in out.getvalue() and "skipped 1" in out.getvalue()


if __name__ == "__main__":
    check_filters_and_coverage()
    check_empty()
    raise SystemExit(main())
