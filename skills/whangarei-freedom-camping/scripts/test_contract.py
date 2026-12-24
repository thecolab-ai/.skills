#!/usr/bin/env python3
"""Offline camping tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill
from smoke_test import fixtures

if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures("W&#65;HI")
    import re
    from smoke_test import PAGE, cli, patch
    page = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, count=1, flags=re.S)
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        data = cli.lookup([])
    assert "error" not in data and data["results"]
    assert 0 in data["meta"]["section_counts"].values()
    report["checks"].append("camping_lists")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
