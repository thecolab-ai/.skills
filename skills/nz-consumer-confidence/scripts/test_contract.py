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

FILES = {"national-quarterly": "quarterly.csv", "harmonised-monthly": "monthly.csv"}
CSV = {name: (FIXTURES / file).read_text(encoding="utf-8") for name, file in FILES.items()}


def ask(*argv, **changed):
    """Run a command on the saved replies, with ``quarterly`` or ``monthly`` replaced on request."""
    asked = []

    def serve(url, **_):
        asked.append(url)
        reply = changed.get("quarterly", CSV["national-quarterly"]) if "DF_CS," in url else changed.get(
            "monthly", CSV["harmonised-monthly"])
        if isinstance(reply, Exception):
            raise reply
        return reply
    with patch.object(cli.nzfetch, "fetch_text", side_effect=serve):
        payload = cli.run(list(argv))
    payload["asked"] = asked
    return payload


def tests():
    other = CSV["harmonised-monthly"].replace("Amplitude adjusted,IX,Index", "Amplitude adjusted,GY,Growth")
    assert ask("--series", "harmonised-monthly", monthly=other)["error"]["code"] == 6
    data = ask("--periods", "3")
    assert "error" not in data, data
    quarterly, monthly = data["results"]
    assert quarterly["readings"][0] == {"period": "2026-Q4", "value": 91.4, "status": None}
    assert [one["period"] for one in quarterly["readings"]] == ["2026-Q4", "2026-Q3", "2026-Q2"]
    assert monthly["latest_period"] == "2026-09" and monthly["readings"][0]["value"] == 97.91557
    assert not data["meta"]["partial"] and "2026-Q4" in data["meta"]["latest_data"] and "2026-09" in data["meta"]["latest_data"]
    assert len(data["asked"]) == 2 and all("lastNObservations=3" in url for url in data["asked"])
    only = ask("--series", "harmonised-monthly", "--periods", "3")
    assert [one["series"] for one in only["results"]] == ["harmonised-monthly"] and len(only["asked"]) == 1
    for bad in (["--series", "anz"], ["--periods", "0"], ["--periods", "201"], ["--periods", "x"], ["--periods", "-3"]):
        assert ask(*bad)["error"]["code"] == 2, bad
    # One series down: the other is still answered, and the gap is named.
    down = cli.nzfetch.FetchError("timed out")
    part = ask("--periods", "3", monthly=down)
    assert part["meta"]["partial"] and part["meta"]["returned"] == 1 and "harmonised-monthly" in part["meta"]["warnings"][0]
    assert ask(quarterly=down, monthly=down)["error"]["code"] == 5
    # A blank or odd figure is never zero.
    whole = CSV["national-quarterly"]
    for figure in ("", "NaN", "n/a"):
        blank = ask("--periods", "3", "--series", "national-quarterly", quarterly=whole.replace("91.4", figure))
        assert blank["meta"]["partial"] and blank["results"][0]["latest_period"] == "2026-Q3", blank
    flagged = ask("--periods", "3", quarterly=whole.replace(",91.4,,A,Normal value,", ",91.4,,P,Provisional value,"))
    assert flagged["results"][0]["readings"][0]["status"] == "Provisional value"
    assert ask("--periods", "9", "--series", "national-quarterly")["meta"]["partial"]
    head = whole.splitlines()[0]
    for broken in ("", head + "\n", "<html>Maintenance</html>", whole.replace("OBS_VALUE", "VALUE"),
                   whole.replace(",PB,", ",IX,"), whole.replace(",NZL,", ",AUS,"), whole + whole.splitlines()[1] + "\n"):
        assert ask("--series", "national-quarterly", quarterly=broken)["error"]["code"] == 6, broken[:80]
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
