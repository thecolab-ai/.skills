#!/usr/bin/env python3
"""Read the NOPTA titles map."""
from contextlib import redirect_stdout
import io
import json

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture titles and dates")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert code == 0, data.get("error")
    rows, meta = data["results"], data["meta"]
    assert len(rows) + meta["skipped_count"] == meta["candidates"] and meta["paging_complete"]
    assert all(r["title"] for r in rows)
    assert all(r["geometry"] or "geometry" in r["unknown"] for r in rows)
    print("[PASS] live titles", len(rows), "partial", meta["partial"])


if __name__ == "__main__":
    main()
