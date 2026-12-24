#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import cli, datetime, patch, NOW, SAMPLE, LINK, page, invoke
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=page(SAMPLE)), patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/csv", LINK)):
        clock.now.return_value = NOW + cli.timedelta(days=12)
        assert "Stale" in invoke()[1]["meta"]["note"]
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
