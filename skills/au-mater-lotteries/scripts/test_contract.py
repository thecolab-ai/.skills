#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from smoke_test import FIXTURES, check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_open_draw():
    page = (FIXTURES / "open-draw.html").read_text()
    args = ["--game", "home", "--draw", "329"]
    with patch.object(cli, "fetch", return_value=page):
        reply = cli.lookup(args)
        assert reply["results"] == [] and reply["meta"]["total"] == 0
        assert "No prizes listed" in reply["meta"]["warning"]
        assert reply["meta"]["main_result"] == "not listed"
        assert reply["meta"]["draw_date"] == "2027-02-24"
    path = cli.BASE + "/mater-prize-home/draw/329"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", path)):
        assert cli.lookup(args)["error"]["code"] == 6
    hidden = page.replace("<body>", "<body><!--").replace("</body>", "-->Unavailable</body>")
    with patch.object(cli, "fetch", return_value=hidden):
        assert cli.lookup(args).get("error", {}).get("code") == 6
    paged = page.replace("</body>", "<a rel='next' href='?page=2'>Next</a></body>")
    with patch.object(cli, "fetch", return_value=paged):
        assert cli.lookup(args)["error"]["code"] == 6
    for old, new in (("DRAW_OPEN", "DRAW_CLOSED"), ('"totalPrizesSubDraws":0', '"totalPrizesSubDraws":1'),
                     ("No. 329", "No. 328"), ("2027-02-24", "2027-02-25"), ("raffleDrawPrizes", "missing"),
                     ("mater_prize_home:329", "mater_prize_home:330"), ("[]", "[{}]"), ("</script>", ""),
                     ('"totalWinners":0', '"totalWinners":1,"totalWinners":0'),
                     ('"mater_prize_home:329":[]', '"mater_prize_home:329":[{}],"mater_prize_home:329":[]'),
                     ('[]}}</script>', '[]}</script>'), ("10:00:48+1000", "23:00:48+0000")):
        assert old in page
        with patch.object(cli, "fetch", return_value=page.replace(old, new)):
            assert cli.lookup(args)["error"]["code"] == 6


def check_ticket_evidence():
    page = (FIXTURES / "draw.html").read_text()
    args = ["--game", "cars", "--draw", "21"]
    # A different span cannot confirm a conflicting title on the ticket itself.
    changed = page.replace('<span title="01234"', '<span title="01234">01234</span><span title="99999"')
    with patch.object(cli, "fetch", return_value=changed):
        data = cli.lookup(args)
        assert data["meta"]["main_result"] == "unverified"
        assert [r["kind"] for r in data["results"]] == ["bonus"]


def check_redirects():
    page = (FIXTURES / "draw.html").read_bytes()
    args = ["--game", "cars", "--draw", "21"]
    path = cli.BASE + "/mater-cars-for-cancer/draw/21"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "", path + "/?tab=winners")):
        assert len(cli.lookup(args)["results"]) == 2
    for final in (path, path + "?tab=prizes", path.replace("21", "20") + "?tab=winners"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "", final)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_ticket_evidence()
    check_open_draw()
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
