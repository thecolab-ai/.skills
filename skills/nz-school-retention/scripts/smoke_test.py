#!/usr/bin/env python3
"""Offline fixture checks, then one live question."""
import contextlib
import io
import json

import cli
from test_contract import check_fixture

QUESTION = ["figures", "--region", "New Zealand", "--json"]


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
    share = next(r["value"] for r in reply["results"] if r["show"] == "Percentage")
    people = next(r["value"] for r in reply["results"] if r["show"] == "Number")
    assert 50 < share < 100 and people > 20_000 and not reply["meta"]["partial"], reply
    print("[PASS] live figure.nz, latest period ends", reply["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
