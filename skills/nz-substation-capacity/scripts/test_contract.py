#!/usr/bin/env python3
"""Deterministic repository contract and offline parser checks."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

from contract_test import audit_skill  # noqa: E402
import checks  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        output = io.StringIO()
        with redirect_stdout(output):
            checks.run()
        result["fixture_assertions"] += len(output.getvalue().splitlines())
        result["checks"].append("source_parser_fixtures")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
