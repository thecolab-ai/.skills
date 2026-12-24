#!/usr/bin/env python3
"""One Queensland well lookup."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture well layers and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--well", "1503", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert len(rows) + data["meta"]["skipped_count"] == data["meta"]["total"] and data["meta"]["paging_complete"]
    assert len({r["objectid"] for r in rows}) == len(rows)
    assert all(r["well"] == 1503 for r in rows)
    print("[PASS] live CSG well", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
