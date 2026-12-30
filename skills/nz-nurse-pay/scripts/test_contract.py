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
    for args in ([], ["rn"], ["registered", "--step", "8"], ["enrolled", "--step", "6"],
                 ["registered", "--step", "0"], ["enrolled", "--step", "graduate"]):
        assert sample(*args)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "registered", "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", INDEX[:-8], INDEX.replace("2026", "2027"), INDEX + INDEX.replace("2027", "2029")):
        assert sample("registered", index=bad)["error"]["code"] == 6
    for bad in (b"", b"challenge", pdf(CELLS)[:-6], pdf(CELLS).replace(b"1270 0 obj", b"39 0 obj")):
        assert sample("registered", blob=bad)["error"]["code"] == 6
    assert sample("registered", day="2027-11-01")["error"]["code"] == 6
    changed = deepcopy(CELLS)
    changed[2][-1] = changed[3][-1]
    assert sample("registered", cells=changed)["error"]["code"] == 6
    for tag, field, value in [(60, 3, "(Step 6)"), (61, 1, "278.26"), (62, 3, "($50,062)"),
                              (63, 2, "343.56"), (63, 3, "($32)"), (86, 3, "")]:
        broken = deepcopy(CELLS)
        next(c for c in broken if c[0] == tag)[field] = value
        result = sample("enrolled", cells=broken)
        assert [r["step"] for r in result["results"]] == [1]
        assert "Step 5" in result["meta"]["skipped"]
        assert sample("enrolled", "--step", "5", cells=broken)["error"]["code"] == 6
    assert sample("registered", "--step", "7", cells=CELLS + [CELLS[5]])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", return_value=INDEX), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.lookup(["registered"], "2026-12-24")
            assert failure["error"]["code"] == code and not failure["results"]
            if exc.retry_after:
                assert failure["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(ROOT))
