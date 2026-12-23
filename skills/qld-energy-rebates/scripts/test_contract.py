#!/usr/bin/env python3
"""Check household rebate restrictions and dates without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/annual.html").read_text()


def run(code, *args, data=PAGE, now=date(2026, 12, 23), error=None):
    out = io.StringIO()
    with patch.object(cli, "today", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()[:300]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert payload["meta"]["source_url"] == fetch.call_args.args[0]
    return payload


def fixtures():
    out = run(0)
    assert out["meta"]["latest_data"] == "2026-07-10"
    assert out["meta"]["total"] == len(out["results"]) == 2
    assert [r["annual_aud"] for r in out["results"]] == ["399.47", "96.45"]
    assert "GST exclusive" in out["meta"]["billing_note"]
    rules = out["meta"]["eligibility_text"]
    assert rules.count("Electricity Rebate only") == 2 and "metered consumption" in rules
    assert "Commonwealth Seniors Health Card are not eligible" in rules
    run(2, "unknown")
    run(6, now=date(2027, 7, 15))
    run(6, now=date(2026, 1, 1))
    for bad in ("", PAGE[:-12], PAGE.replace("10 July", "11 July"), PAGE.replace("96.45", "x"),
                PAGE.replace("Electricity Rebate only", "Both"), PAGE.replace("not eligible", "eligible"),
                PAGE.replace("GST inclusive", "GST exclusive", 1), PAGE.replace("metered consumption", ""),
                PAGE.replace("per year", "per day"), PAGE.replace("Low Income", ""), '<a rel="next">' + PAGE):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture annual rates, dates and errors")
