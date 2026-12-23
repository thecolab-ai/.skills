#!/usr/bin/env python3
"""One complete trading day from AEMO."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture reference prices and error cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    assert len(data["results"]) == 48 and data["meta"]["complete"]
    assert data["results"][0]["interval_start"] == data["meta"]["trading_day"] + "T08:00:00+08:00"
    assert data["meta"]["latest_data"].endswith("T07:30:00+08:00")
    print("[PASS] live 48 WEM half-hours", data["meta"]["trading_day"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
