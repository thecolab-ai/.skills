#!/usr/bin/env python3
"""One complete NEM ST PASA report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture ST PASA reports and failure cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    if not data["results"] and "error" not in data:
        assert data["meta"]["total"] == 0 and "listed" in data["meta"]["warning"]
        print("[PASS] live empty listing, coverage unknown")
        return 0
    assert data["meta"]["source_url"].endswith(".zip") and data["meta"]["complete"]
    assert [row["region"] for row in data["results"][:5]] == list(cli.REGIONS)
    assert all(isinstance(row["surplus_reserve_mw"], float) and
               isinstance(row["calculated_lor1_mw"], float) for row in data["results"])
    print("[PASS] live NEM reserve forecasts for five regions", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
