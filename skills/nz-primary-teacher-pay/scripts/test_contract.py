#!/usr/bin/env python3
"""Offline checks for edition, dates, salary cells and transport errors."""
from copy import deepcopy
import json
import subprocess
import sys
from unittest.mock import patch

import cli
from smoke_test import CELLS, INDEX, ROOT, fixtures, pdf, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    for arg in ("0", "11", "Q3", "U1", "-1"):
        assert sample("--step", arg)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", INDEX[:-8], INDEX.replace("2026-08", "2027-01"), INDEX + INDEX.replace("2028", "2029")):
        assert sample(index=bad)["error"]["code"] == 6
    for bad in (b"", b"challenge", pdf(CELLS)[:-6], pdf(CELLS).replace(b"38 0 obj", b"39 0 obj")):
        assert sample(blob=bad)["error"]["code"] == 6
    assert sample(day="2028-10-03")["error"]["code"] == 6
    assert sample(cells=CELLS[1:])["error"]["code"] == 6
    changed = deepcopy(CELLS)
    changed[0][-1] = changed[1][-1]
    assert sample(cells=changed)["error"]["code"] == 6
    for idx, field, value in [(5, 1, "327.48"), (7, 2, "498.12"), (6, 3, "($32)"),
                              (3, 3, "(10)"), (5, 3, ""), (4, 3, "(X3M)")]:
        broken = deepcopy(CELLS)
        broken[idx][field] = value
        result = sample(cells=broken)
        assert [r["step"] for r in result["results"]] == [10]
        assert "Step 1" in result["meta"]["skipped"]
    assert sample("--step", "1", cells=CELLS + [CELLS[5]])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", return_value=INDEX), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.lookup([], "2026-12-24")
            assert failure["error"]["code"] == code and not failure["results"]
            if exc.retry_after:
                assert failure["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(ROOT))
