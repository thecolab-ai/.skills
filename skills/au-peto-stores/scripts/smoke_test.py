#!/usr/bin/env python3
"""Check a trimmed directory card and one live store list."""
from pathlib import Path
from unittest.mock import patch

import cli

CARD = (Path(__file__).resolve().parents[1] / "tests/fixtures/store.html").read_text(encoding="utf-8")
PAGE = (cli.LIST + CARD) * 2 + "</html>"
ONE_STATE = {"New South Wales": cli.STATES["New South Wales"]}


def fixtures():
    with patch.object(cli, "STATES", ONE_STATE):
        store, = cli.parse(PAGE)
        assert store["postcode"] == "2015" and store["timezone"] == "Australia/Sydney"
        assert store["listed_services"][-1] == "DIY Dog Wash"
        assert store["weekly"]["Store"][1] == "Thu: 9:00am - 7:00pm"
        assert store["holiday"]["Store"][1] == "Fri Dec 25: CLOSED"
        repeated = "<h4>Grooming</h4>Mon: Closed" * 2
        store, = cli.parse(PAGE.replace(cli.HOLIDAYS, repeated + cli.HOLIDAYS))
        assert store["weekly"]["Grooming"] == ["Mon: Closed"]


def main():
    fixtures()
    print("[PASS] fixture weekly and holiday hours and repeated service headings")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["directory_total"] >= len(cli.STATES)
    assert all(r["weekly"]["Store"] and r["postcode"] for r in data["results"])
    print("[PASS] live directory", len(data["results"]), "stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
