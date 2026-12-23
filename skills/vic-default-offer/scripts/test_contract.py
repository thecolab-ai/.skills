#!/usr/bin/env python3
"""VDO price table, filter and date tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/tariffs.html").read_text()


def run(code, *args, page=PAGE, when="2026-12-23T00:00:00+00:00", error=None):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=datetime.fromisoformat(when)), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error) as get:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        get.assert_not_called()
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["latest_data"] == "2026-07-01" and data["meta"]["effective_through"] == "2027-06-30"
    assert data["meta"]["complete"] and len(data["results"]) == 20
    flat, tou = run(0, "--customer", "domestic", "--zone", "AUSNET")["results"]
    assert flat["daily_supply_aud"] == "0.1111" and flat["controlled_load_aud_per_kwh"] == "0.1114"
    assert [r["aud_per_kwh"] for r in flat["usage"]] == ["0.1112", "0.1113"]
    assert tou["usage"][2]["period"].startswith("Solar soak") and tou["usage"][2]["aud_per_kwh"] == "0.1114"
    business = run(0, "--customer", "small-business", "--zone", "united")
    assert business["meta"]["returned"] == 2
    assert "controlled_load_aud_per_kwh" not in business["results"][0]
    for bad in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("including GST", "excluding GST"),
                PAGE.replace("Anytime", "Weekend", 1), PAGE.replace("$0.1111", "$0.11.11"),
                PAGE.replace("4 pm", "5 pm"), PAGE.replace("Jemena", "CitiPower", 1)):
        run(6, "--zone", "ausnet", page=bad)
    for stamp in ("2026-06-30T13:59:00+00:00", "2027-06-30T14:00:00+00:00"):
        run(6, when=stamp)
    run(2, "--zone", "unknown")
    run(2, "--customer", "commercial")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture VDO tariff blocks, times, filters and failures")
