#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        from smoke_test import cli, patch, LINKS, run, workbook, json
        sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
        with (patch.dict(cli.COUNTS, places=9), patch.object(cli.time, "sleep"),
              patch.object(cli.nzfetch, "fetch_text", return_value=LINKS.replace("July-2026", "July-2024")),
              patch.object(cli.nzfetch, "fetch_bytes", return_value=workbook(sample["places"], "Full list"))):
            code, data = run("--locality", "Woódside")
            assert code == 0 and len(data["results"]) == 2 and "366 days" in data["meta"]["warning"]
        result["checks"].append("sa_directory_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
