#!/usr/bin/env python3
"""Offline checks of the list reader, the kinds of match and the errors."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

LIST = customs.SITE + "/media/15emzdgs/craftnames.txt"
SITE = {cli.URL: read("page.html"), LIST: read("craftnames.txt")}
STAMP = "Tue, 29 Dec 2026 15:00:13 GMT"


def check_fixtures() -> int:
    # The fixture is a short cut of the list, so the size check is lowered for it.
    with patch.object(cli, "FEWEST", 80), patch.object(cli, "written_at", lambda _url: STAMP), \
            patch.object(customs, "nz_now", lambda: customs.datetime(2026, 12, 30, 20, tzinfo=customs.NZ)):
        data = ask("find", "MAERSK WELLINGTON", site=SITE)
        assert data["results"] == [{"name": "MAERSK WELLINGTON", "match": "exact", "times_listed": 1}]
        assert data["meta"]["exact_match"] and data["meta"]["latest_data"] == "2026-12-30T04:00:13+13:00"
        assert data["meta"]["published"] == 89 and data["meta"]["notes"] == []

        def kinds(*args):
            return {row["name"]: row["match"] for row in ask("find", *args, site=SITE)["results"]}
        # Qualifiers, double spaces, punctuation and odd text come back untouched.
        assert kinds("maersk wind") == {"MAERSK WIND": "same letters", "MAERSK WIND (CURRENT)": "starts"}
        assert kinds("FRISIA  ALLER") == {"FRISIA  ALLER": "exact", "FRISIA ALLER": "same letters"}
        assert kinds("vhvwo") == {"VH-VWO": "same letters"}
        # The start of a name is found whatever its spaces and punctuation.
        assert kinds("P & O NEDLLOYD AUCK") == {"P&O NEDLLOYD AUCKLAND": "starts"} and "VH-VWO" in kinds("vhvw")
        assert "RESPONDER\\x0d" in kinds("responder")
        # Leading zeros make a different entry, and the padded form is pointed out.
        assert kinds("NZ6", "--match", "starts") == {"NZ006": "zeros differ"}
        assert kinds("NZ006", "--match", "exact") == {"NZ006": "exact"}
        assert "NZ007A" not in {n for n, k in kinds("NZ7").items() if k == "zeros differ"}
        assert kinds("NZ", "--match", "exact") == {"NZ": "exact"}
        assert "P&O NEDLLOYD AUCKLAND" in kinds("auckland") and not kinds("auckland", "--match", "starts")

        capped = ask("find", "nz0", "--limit", "3", site=SITE)
        assert capped["meta"]["truncated"] and capped["meta"]["total"] > 3 == len(capped["results"])
        twice = {**SITE, LIST: SITE[LIST] + b"NORFOLK\r\n"}
        assert ask("find", "NORFOLK", "--match", "exact", site=twice)["results"][0]["times_listed"] == 2

        empty = ask("find", "NOSUCH SHIP", site=SITE)
        assert empty["results"] == [] and empty["meta"]["exact_match"] is False and "exactly that form" in empty["meta"]["notes"][0]
        for args in (("NZ",), ("&&",), ("",), ("NZ1", "--match", "near"), ()):
            ask("find", *args, site=SITE, code=2)

        with patch.object(cli, "written_at", lambda _url: None):
            meta = ask("find", "NORFOLK", site=SITE)["meta"]
            assert "latest_data" not in meta and "age is unknown" in meta["notes"][0]
        with patch.object(cli, "written_at", lambda _url: "Tue, 01 Dec 2026 15:00:13 GMT"):
            assert "28 days old" in ask("find", "NORFOLK", site=SITE)["meta"]["notes"][0]
        # One accented name does not lose the other names, in either common encoding.
        for encoding in ("utf-8", "cp1252"):
            accented = {**SITE, LIST: SITE[LIST] + "SKÅNE\r\n".encode(encoding)}
            assert ask("find", "SKÅNE", "--match", "exact", site=accented)["results"][0]["name"] == "SKÅNE"
            assert ask("find", "NORFOLK", "--match", "exact", site=accented)["meta"]["exact_match"]
        ask("find", "NORFOLK", site={**SITE, LIST: b"PK\x03\x04\x00" + SITE[LIST]}, code=6)
        ask("find", "NORFOLK", site={**SITE, cli.URL: SITE[cli.URL].replace(b".txt", b".pdf")}, code=6)
        return check_failures("find", "NORFOLK", site=SITE, url=cli.URL) + check_failures("find", "NORFOLK", site=SITE, url=LIST)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
