#!/usr/bin/env python3
"""Exercise the lookup with no live access."""
from datetime import datetime
import json
from pathlib import Path

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures, run

MAKE = ["--make", "EXAMPLE"]


def check():
    fixtures()
    result = run(*MAKE, "--model", "two")
    assert len(result["results"]) == 1 and len(result["meta"]["warnings"]) == 2
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.SOURCE
    done = run(*MAKE, "--model", "Three")
    assert not done["results"] and done["meta"]["completed_excluded"] == 1
    assert "Recall Complete" in done["meta"]["warnings"][-1]
    assert len(run(*MAKE, "--include-complete")["results"]) == 3
    for args in ([], ["--make", ""], ["--make", "NotListed"], ["--model", "one"],
                 [*MAKE, "--model", "missing"], ["--campaign", "absent"], [*MAKE, "--model", " "]):
        assert run(*args)["error"]["code"] == 2
    for raw in ([], SAMPLE[:-1], {"results": SAMPLE, "next": 2}, SAMPLE + [None],
                SAMPLE + [{k: v for k, v in SAMPLE[0].items() if k != "Models"}],
                SAMPLE + [dict(SAMPLE[0], CreatedDate="2030-01-01T00:00:00")],
                SAMPLE + [dict(SAMPLE[0], Status="Other")], SAMPLE + [dict(SAMPLE[0], Make=7)]):
        assert run(*MAKE, raw=raw)["error"]["code"] == 6
    assert run(*MAKE, now=datetime(2027, 4, 1))["error"]["code"] == 6
    assert run(*MAKE, error=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(*MAKE, error=limited)["error"]["retry_after"] == "60"
    assert run(*MAKE, error=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture status filters, history validation, dates and errors")
