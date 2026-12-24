#!/usr/bin/env python3
"""Check published trip counts, coverage gaps and source failures."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    rows = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                attributions=["© Brisbane City Council 2026"], timezone="Australia/Brisbane")
    custom = {"last-updated-custom": "2025-04-04", "update-due-custom": "2025-05-25",
              "update-frequency-custom": "monthly", "data-temporal-coverage-from-custom": "2024-12-01",
              "data-temporal-coverage-to-custom": "2025-03-31"}
    dataset = dict(dataset_id="e-mobility-trip-numbers", metas=dict(default=info, custom=custom))

    def run(*args, expected=0, source=rows):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[dataset, source]):
            data = cli.lookup([*args, "--json"])
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE_URL
        assert data.get("error", {}).get("code", 0) == expected, data
        if expected:
            assert not data["results"]
        return data

    data = run(source=rows[::-1])
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == 4 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2025-03-31" and "stale" in meta["warning"]
    assert run("--period", "2025")["results"] == data["results"][:3]
    march = run("--period", "2025-03")
    assert "differs" in march["meta"]["warning"]
    assert march["results"] == [dict(date="2025-03", trips_e_scooters=250137, trips_e_bikes=6819,
                                     trips_e_mobility=256952, counts_agree=False)]
    assert all(r["counts_agree"] for r in data["results"][1:])
    zero = dict(rows[0], trips_e_bikes="0", trips_e_mobility="250137")
    assert run(source=[zero] + rows[1:])["results"][0]["trips_e_bikes"] == 0
    for period in ("", "2025-13", "2025-3", "unknown", "2023", "2025-04"):
        run("--period", period, expected=2)
    run("--page", "2", expected=2)
    for bad in ([], rows[:-1], {"results": rows}, [None] * 4):
        run(expected=6, source=bad)
    for bad in (None, {}, dict(rows[0], trips_e_bikes=""), dict(rows[0], trips_e_mobility="-1"),
                dict(rows[0], trips_e_scooters=None), {"date": "2025-03", "new_name": "1"}):
        altered = [bad] + rows[1:]
        meta = run(source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 3
        assert meta["skipped"][0]["row"] == 1
        run("--period", "2025-03", source=altered, expected=6)
    repeated = run(source=rows[:-1] + rows[:1])
    assert repeated["results"] == data["results"][1:-1] and repeated["meta"]["skipped_count"] == 2
    assert repeated["meta"]["missing_months"] == ["2024-12"]
    run(expected=4, source=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    assert run(expected=4, source=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    custom["last-updated-custom"] = "2099-01-01"
    run(expected=6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
