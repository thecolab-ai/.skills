#!/usr/bin/env python3
"""Fixture checks, then one live read of each IRD page."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_fixture


def live(*args):
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *args, "--json"],
                          capture_output=True, text=True, timeout=100)
    data = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {args[0]}: {data['error']['message']}")
        return None
    assert done.returncode == 0, data.get("error")
    return data


def main():
    check_fixture()
    print("[PASS] fixture numbers, examples and failures")
    numbers = live("numbers")
    if numbers:
        kinds = {row["type"] for row in numbers["results"]}
        assert kinds == {"text", "phone"} and numbers["meta"]["latest_data"] >= "2026-05-27"
        print(f"[PASS] live: {len(numbers['results'])} numbers, page updated {numbers['meta']['latest_data']}")
    examples = live("examples")
    if examples:
        assert all(row["title"] for row in examples["results"]) and examples["meta"]["latest_data"] >= "2026-05-27"
        print(f"[PASS] live: {len(examples['results'])} examples, page updated {examples['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
