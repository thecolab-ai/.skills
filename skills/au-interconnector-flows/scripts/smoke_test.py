#!/usr/bin/env python3
"""One complete NEM interconnector report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture dispatch reports and failure cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    assert data["meta"]["source_url"].endswith(".zip") and data["meta"]["complete"]
    assert [row["link"] for row in data["results"]] == list(cli.LINKS)
    assert all(isinstance(row["metered_mw"], float) and
               isinstance(row["cleared_mw"], float) for row in data["results"])
    print("[PASS] live NEM metered and cleared interconnector flows", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
