#!/usr/bin/env python3
"""Check reduced Cricsheet records and a live Big Bash archive."""
import io
import json
from pathlib import Path
import zipfile

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def archive(matches=None):
    if matches is None:
        matches = SAMPLE["matches"]
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        index = f"This archive contains {len(matches)} Big Bash League matches.\n"
        for line, match in matches:
            index += line + "\n"
            z.writestr(line.split(" - ")[4] + ".json", json.dumps(match))
        z.writestr("README.txt", index)
        z.writestr("LICENSE.txt", cli.LICENCE)
    return raw.getvalue()


def fixture():
    heat, derby, abandoned, tied = cli.parse(archive(), "bbl", [])
    assert heat["date"] == "2026-12-21" and heat["outcome"]["by"] == {"wickets": 5}
    assert derby["outcome"]["method"] == "D/L" and derby["outcome"]["by"] == {"runs": 5}
    assert abandoned["outcome"] == {"result": "no result"}
    assert tied["outcome"] == {"result": "tie", "eliminator": "Sydney Sixers"}


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture results")
    data = cli.lookup(["bbl"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    m, rows = data["meta"], data["results"]
    assert m["returned"] == m["total"] == len(rows) > 0
    assert m["latest_data"] == max(r["date"] for r in rows)
    print("[PASS] live BBL", m["total"], m["latest_data"])
