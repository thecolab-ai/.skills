#!/usr/bin/env python3
"""Offline fixture checks, then one live question."""
import contextlib
import io
import json

import cli
from test_contract import check_fixture

QUESTION = ["figures", "--measure", "people", "--json"]


def main() -> int:
    check_fixture()
    print("[PASS] fixture figures, names, paging and failures")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(QUESTION)
    reply = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live figure.nz:", reply["error"]["message"])
        return 0
    assert code == 0, reply.get("error")
    row, = reply["results"]
    assert 100_000 < row["value"] < 500_000 and row["unit"] == "Number of people" and not reply["meta"]["partial"], reply
    print("[PASS] live figure.nz, latest period ends", reply["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
