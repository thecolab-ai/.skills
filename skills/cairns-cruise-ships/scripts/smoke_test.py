#!/usr/bin/env python3
"""Check the Cairns table layout offline followed by one live request."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import zlib

import cli

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def sample():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    return json.loads(path.read_text(encoding="utf-8"))["stream"]


def fixture(*pages):
    # Wrap the trimmed stream(s) with the relevant Crystal Reports references.
    data = b"%PDF-1.7\n/Title (Cruise Liner Schedule)\n"
    data += f"/Count {len(pages)}\n/ToUnicode 1 0 R\n/ToUnicode 2 0 R\n".encode()
    for number in range(3, len(pages) + 3):
        data += f"/Type /Page\n/Contents [ {number} 0 R  ]\n".encode()
    mapping = "1 beginbfrange\n<57> <57> <0057>\nendbfrange"
    for i, body in enumerate((mapping, mapping, *pages), 1):
        packed = zlib.compress(body.encode())
        data += f"{i} 0 obj\n<<\n/Filter [ /FlateDecode ]\n/Length {len(packed)}\n>>\nstream\n".encode()
        data += packed + b"\nendstream\nendobj\n"
    return data + b"%%EOF"


def check():
    rows, stamp, age, pages = cli.parse(fixture(sample()), NOW)
    assert len(rows) == pages == 1 and age == 90
    assert stamp.isoformat(timespec="minutes") == "2026-09-24T08:16"
    assert rows[0]["arrival"] == "2026-01-09T23:30" and rows[0]["departure"] == "2026-01-10T06:30"
    assert not rows[0]["issues"]


def main():
    check()
    print("[PASS] fixture overnight call")
    result = subprocess.run([sys.executable, cli.__file__, "--json"], text=True, capture_output=True, timeout=30)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if result.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == data["meta"]["total"]
    print("[PASS] live cruise calls", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
