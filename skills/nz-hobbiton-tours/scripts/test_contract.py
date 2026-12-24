#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from datetime import date
    from smoke_test import SAMPLE, cli
    rows, meta = cli.parse(SAMPLE.replace("2028", "2027", 1), "lunch", date(2028, 3, 31))
    assert len(rows) == 3 and "Expired fares for ADULT." in meta["notice"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
