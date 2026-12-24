#!/usr/bin/env python3
"""Offline source and repository checks."""
import json

from smoke_test import ROOT, fixtures
from contract_test import audit_skill

if __name__ == "__main__":
    from smoke_test import cli, datetime, patch, invoke, PAGE
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        clock.now.return_value = datetime(2027, 2, 1)
        code, data = invoke()
        assert not code and "2027 thresholds unknown" in data["meta"]["notice"] and data["results"]
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
