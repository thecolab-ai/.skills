#!/usr/bin/env python3
"""Offline TFS daily observation bulletin and failure tests."""
import json

from smoke_test import SAMPLE, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for value in (" ", "Missing"):
        assert invoke("--station", value)[0] == 2
    assert invoke("--bad")[0] == 2
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("DF", "FD"), SAMPLE.replace("9am", "4pm"),
                SAMPLE.replace("12.4", "    "), SAMPLE.replace("45.1", "451"), SAMPLE.replace("45.1", " NaN"),
                SAMPLE.replace("  Example City", "   Example City"), SAMPLE + '<a rel="next">Next</a>'):
        assert invoke(sample=bad)[0] == 6
    for day, hour in ((9, 12), (10, 7)):
        assert "Stale" in invoke(day=day, hour=hour)[1]["meta"]["warning"]
    for day, hour in ((8, 8), (7, 18)):
        assert invoke(day=day, hour=hour)[0] == 6
    assert invoke(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("soil_dryness")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
