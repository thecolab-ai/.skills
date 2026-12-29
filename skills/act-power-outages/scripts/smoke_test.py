#!/usr/bin/env python3
"""One Evoenergy CSV request."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture CSV events, times and missing estimates")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data.get("error")
    rows = data["results"]
    if not rows:
        assert "No outages listed" in data["meta"]["notice"]
    assert len(rows) == data["meta"]["total_events"] - data["meta"]["skipped"]
    assert all(r["affected_suburbs"] and r["reported_status"] for r in rows)
    print("[PASS] live Evoenergy CSV events", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
