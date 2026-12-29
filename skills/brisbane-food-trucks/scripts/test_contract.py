#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
import io
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli
from contract_test import audit_skill  # noqa: E402
from fixture_checks import FIXTURES, check_fixtures, run  # noqa: E402


def check_bookings():
    info = json.loads((FIXTURES / "metadata.json").read_text())
    slots = json.loads((FIXTURES / "bookings.json").read_text())
    for row in slots:
        row["dietary_category"] = None
    slots[0]["dietary_category"] = ["Gluten Free", "Vegan"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 6, tzinfo=cli.AEST)
        fetch.side_effect = [info, slots] * 5
        for label in ("Gelato", "Ice–cream", "Ice cream / Gelato"):
            result = run("search", "--category", label, "--dietary", "glūten–free")
            assert result["results"][0]["dietary_category"] == ["Gluten Free", "Vegan"]
        run("search", "--dietary", "Gluten", expected=2)
        run("search", "--category", "Gel", expected=2)
        for flag, value in (("--dietary", "’"), ("--category", " / ")):
            run("search", flag, value, expected=2)

        # Another site for the same vehicle, across a filter boundary.
        slots[4] = dict(slots[2], location_id="second", suburb="Bardon", start="08:00")
        fetch.side_effect = [info, slots] * 2
        a, b = run("search", "--suburb", "Calamvale")["results"]
        assert a["overlapping_location"] and not b["overlapping_location"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search"]) == 0
        assert "Gluten Free, Vegan" in out.getvalue() and "another location" in out.getvalue()
        for bad in (None, dict(slots[0], finish="bad"), dict(slots[0], dietary_category="Vegan")):
            fetch.side_effect = [info, [bad, *slots[1:]]] * 3
            meta = run("search", "--format", "geojson")["meta"]
            assert meta["returned"] == 5 and not meta["complete"] and meta["partial"]
            assert meta["skipped_count"] == 1 and meta["skipped"][0]["row"] == 1
            failed = run("search", "--date", "tomorrow", expected=6)
            assert failed["meta"]["skipped"] == meta["skipped"]
            if bad:
                assert meta["skipped"][0]["vehicle_name"] == "Softy and Frosty"
            with redirect_stderr(io.StringIO()) as err:
                assert cli.main(["search", "--date", "tomorrow"]) == 6
            assert "row 1" in err.getvalue()
        fetch.side_effect = [info, [slots[1], *slots[1:]]]
        meta = run("search")["meta"]
        assert meta["skipped_count"] == 2 and meta["matched"] == 4
        # A bad coordinate does not make the other copy's key unique.
        conflict = dict(slots[0], longitude=None, start=" 10:00 ")
        fetch.side_effect = [info, [slots[0], conflict, *slots[2:]]] * 2
        meta = run("search")["meta"]
        assert {gap["row"] for gap in meta["skipped"]} == {1, 2}
        assert meta["matched"] == 4
        run("search", "--date", "tomorrow", expected=6)
        del slots[0]["dietary_category"]
        fetch.side_effect = [info, slots]
        run("search", "--dietary", "Vegan", expected=6)


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_bookings()
        info = json.loads((FIXTURES / "metadata.json").read_text())
        rows = (FIXTURES / "empty.json").read_bytes()
        info["metas"]["default"]["records_count"] = 0
        for final, body, code in ((cli.EXPORT + "/", rows, 0), (cli.SOURCE, rows, 6),
                                  (cli.EXPORT + "?offset=1", rows, 6), (cli.EXPORT, b'{"results":[]}', 6)):
            replies = [(json.dumps(info).encode(), "", cli.SOURCE), (body, "", final)]
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
                empty = run("search", "--date", "today", expected=code)
            if not code:
                assert empty["results"] == [] and "listed" in empty["meta"]["caveat"]
        assert "Stale" in check_fixtures()["meta"]["caveat"]
        result["checks"].extend(("provenance", "json_errors", "booking_slots", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_catalogue_flags():
    url = cli.SOURCE
    for flags in ({"links": {"next": "page2"}}, {"links": [{"rel": "next", "href": "page2"}]},
                  {"data_visible": "false"}):
        body = json.dumps(dict(flags, metas={"default": {"records_count": 0}})).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_catalogue_flags()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    raise SystemExit(main())
