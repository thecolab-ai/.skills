#!/usr/bin/env python3
"""Audit the skill and exercise NT traffic penalties without network access."""
import io
import json
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import nzfetch  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        output = io.StringIO()
        with patch.object(nzfetch, "fetch_text", side_effect=nzfetch.Blocked("HTTP 403")), redirect_stdout(output):
            runpy.run_path(str(Path(__file__).with_name("smoke_test.py")), run_name="__main__")
        lines = output.getvalue().splitlines()
        assert lines[0].startswith("[PASS] fixture")
        assert lines[1].startswith("[SKIP]") and "HTTP 403" in lines[1] and len(lines) == 2
        result["checks"].append("blocked_smoke")
        result["checks"].append("penalty_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
