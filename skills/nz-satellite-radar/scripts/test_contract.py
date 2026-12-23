#!/usr/bin/env python3
"""Deterministic repository contract, error envelope and fixture checks."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import fixture_checks  # noqa: E402

BAD_INPUT = ((), ("--no-such-option",))


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    try:
        for extra in BAD_INPUT:
            done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "latest", *extra, "--json"],
                                  capture_output=True, text=True, timeout=20, check=False)
            payload = json.loads(done.stdout)
            assert done.returncode == 2 and not done.stderr and payload["results"] == []
            assert payload["error"]["code"] == 2 and payload["error"]["type"] == "invalid_input"
            assert {"source_url", "publisher", "retrieved_at"} <= payload["meta"].keys()
        result["fixture_assertions"] += len(fixture_checks())
        result["checks"] += ["json_errors", "source_fixtures"]
    except Exception as exc:  # any failure here is a contract failure
        result["errors"].append(f"fixture failure: {type(exc).__name__}: {exc}")
        result["ok"] = False
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
