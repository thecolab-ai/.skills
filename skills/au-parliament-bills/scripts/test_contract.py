"""Offline parliamentary bill listing checks."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
TODAY = cli.datetime.now(cli.ZoneInfo(cli.ZONE)).strftime("%d/%m/%Y")
PAGE = (SKILL / "tests/fixtures/source.html").read_text().replace("15/11/2026", TODAY)


def check(*responses, args=()):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=responses):
        return cli.run([*args, "--json"])


def fixtures():
    assert "Stale" in check(PAGE.replace(TODAY, "01/01/2025"))["meta"]["warning"]
    data = check(PAGE)
    first, second = data["results"]
    assert data["meta"]["matches"] == 2 and not data["meta"]["partial"]
    assert first["title"] == "Sample & Example Bill 2026" and first["introduced"] == "2020-06-23"
    assert first["originating_chamber"] == "Senate"
    assert first["parliamentary_status"] == "Before House of Representatives"
    assert first["sponsors"] == ["Member A", "Member B"] and second["portfolio"] == "Sample portfolio"
    for term in ("S123", "sample"):
        assert check(PAGE, args=["--search", term])["results"] == [first]
    assert check(PAGE, args=["--search", "absent"])["meta"]["matches"] == 0
    for change in (("Status", "Stage"), ("23 Jun", "32 Jun"), ("<dd>Senate", "<dd>")):
        result = check(PAGE.replace(*change, 1))
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["id"] == "s123"
        assert result["results"] == [second]
    empty = PAGE.split("<ul")[0].replace("RESULTS: 2", "RESULTS: 0") + "</html>"
    assert check(empty)["meta"]["total_listed"] == 0
    with patch.object(cli, "SIZE", 2):
        a = PAGE.replace("RESULTS: 2", "RESULTS: 4").replace("<ul", "<li><strong>1</strong></li><ul")
        b = a.replace(">1</strong>", ">2</strong>").replace("s123", "s555").replace("r456", "r666")
        assert check(a, b)["meta"]["matches"] == 4
        assert check(a, a)["error"]["code"] == 6
        assert check(a, a.replace(">1</strong>", ">2</strong>"))["meta"]["skipped_count"] == 2


def hostile():
    for value in ("", PAGE[:-10], PAGE.replace("RESULTS: 2", "RESULTS: 3"),
                  PAGE.replace("Chamber", "Other"), PAGE.replace(TODAY, "01/01/2099")):
        assert check(value)["error"]["code"] == 6
    for args in (["--search", " "], ["--unknown"]):
        assert check(args=args)["error"]["code"] == 2
    assert check("WAF Block Page")["error"]["code"] == 4
    assert check(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
