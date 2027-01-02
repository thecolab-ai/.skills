#!/usr/bin/env python3
"""Offline checks: contract, parser, filters, odd records and failures."""
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = SKILL / "tests" / "fixtures"

CSV = (FIXTURES / "prices.csv").read_text(encoding="utf-8")


def ask(*argv, reply=CSV):
    with patch.object(cli.nzfetch, "fetch_text", return_value=reply):
        return cli.run(list(argv))


def prices(*argv, **changed):
    payload = ask(*argv, **changed)
    assert "error" not in payload, payload
    return [(one["commodity"], one["year"], one["price"]) for one in payload["results"]]


def tests():
    missing = CSV.replace("CPC_EX_XE,Non MPS commodities", "OTHER,Other grain")
    assert ask(reply=missing)["meta"]["partial"]
    grain = ask("other grain", reply=missing)
    assert grain["results"] == [] and grain["meta"]["partial"] and "Other grain" in str(grain["meta"]["warnings"])
    assert ask(reply=CSV.replace("UNIT_MULT", "scale"))["error"]["code"] == 6
    data = ask()
    assert "error" not in data, data
    assert len(data["results"]) == 11 and data["meta"]["total"] == 44 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2025" and data["meta"]["years_available"] == "1986 to 2025"
    assert "not multiplied" in data["meta"]["unit_conflict_at_source"]
    assert "Non MPS" not in str(data)
    assert prices("wheat") == [("Wheat", 2025, 502.6127)]
    assert prices("beef", "--last", "2") == [("Beef and veal", 2025, 6628.7965), ("Beef and veal", 2024, 6091.4433)]
    assert prices("lamb") == prices("Sheepmeat") == [("Sheepmeat", 2025, 6934.5461)]
    assert prices("milk", "--year", "2024") == [("Raw milk", 2024, 891.8638)]
    assert len(prices("--year", "1986")) == 11 and prices("corn") == prices("maize")
    for bad in (["venison"], [""], ["--year", "1950"], ["--year", "2026"], ["--year", "last"], ["--last", "0"],
                ["--year", "2024", "--last", "2"]):
        assert ask(*bad)["error"]["code"] == 2, bad
    # A missing price is named and never a zero.
    for figure in ("", "0", "n/a"):
        gap = ask("--last", "1", reply=CSV.replace("502.6127", figure))
        assert gap["meta"]["partial"] and len(gap["results"]) == 10, gap
        assert gap["meta"]["warnings"] == ["Wheat: no price for 2025"], gap["meta"]["warnings"]
    assert "unit_conflict_at_source" not in ask(reply=CSV.replace(",6,Millions", ",0,Units"))["meta"]
    rows = CSV.splitlines()
    for broken in ("", rows[0] + "\n", "<html>Maintenance</html>", CSV.replace("OBS_VALUE", "VALUE"),
                   CSV.replace(",NZD,", ",USD,"), CSV.replace(",NZL,", ",AUS,"), CSV + rows[1] + "\n"):
        assert ask(reply=broken)["error"]["code"] == 6, broken[:80]
    failures()


def failures(*argv):
    """Every way a fetch can fail has its own exit code, and never an empty success."""
    nz = cli.nzfetch
    gone = nz.FetchError("HTTP 404")
    gone.status = 404
    cases = ((nz.Blocked("HTTP 403"), 4), (nz.RateLimited("HTTP 429", retry_after="30"), 4),
             (nz.FetchError("timed out"), 5), (gone, 6), (nz.WrongPage("redirected"), 6))
    for exc, code in cases:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            payload = cli.run(list(argv))
        assert payload["error"]["code"] == code and payload["results"] == [], (exc, payload)
        if code == 4 and exc.retry_after:
            assert payload["error"]["retry_after"] == "30"
    for bad in (["--nope"], ["--json", "extra", "words"]):
        assert cli.run(bad)["error"]["code"] == 2


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(SKILL))
