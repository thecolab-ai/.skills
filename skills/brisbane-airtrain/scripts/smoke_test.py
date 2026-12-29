#!/usr/bin/env python3
"""Offline coverage of both pages, then one live request per smoke run."""
import io
import json
from contextlib import redirect_stdout

import cli
from fixture_checks import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture departure tables, date and station pairs, errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["hours", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert code == 0 and data["meta"]["total"] == 6, data
    assert {cli.plain(r["route"]) for r in data["results"]} == set(map(cli.plain, cli.ROUTES))
    print("[PASS] live weekday and weekend/public holiday departures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
