#!/usr/bin/env python3
"""Offline contract, site and measurement names, dates, odd lines and failures."""
from datetime import date, datetime, timezone
from unittest.mock import patch
from pathlib import Path
import sys

import cli
import source
from smoke_test import check_fixtures, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_input():
    for bad in (("latest",), ("latest", ""), ("latest", "Lake Taupo"), ("latest", "SQ30541"), ("latest", "Creek"), ("latest", "Rangitai", "--measure", "lead"),
                ("history", "Rangitai"), ("history", "Rangitai", "--measure", "pH", "--from", "1/1/2020"),
                ("history", "Rangitai", "--measure", "pH", "--from", "2026-05-01", "--to", "2026-01-01"), ("results",)):
        invoke(*bad, code=2)
    assert "Choose one" in invoke("latest", "Creek", code=2)["error"]["message"]
    for name in ("Te Whanga Lagoon at Air Base Road", "sq34861", "te whānga airbase"):
        assert {r["site_id"] for r in invoke("latest", name)["results"]} == {"SQ34861"}, name
    ecoli = invoke("history", "Rangitai", "--measure", "ecoli")["results"]
    assert ecoli and {r["measurement"] for r in ecoli} == {"E. coli"}
    assert {r["measurement"] for r in invoke("latest", "airbase", "--measure", "ph")["results"]} == {"pH"}


def check_dates():
    for month, hour in ((1, 10), (7, 11)):
        with patch.object(cli, "datetime") as clock:
            clock.now.return_value = datetime(2026, month, 5, hour, 30, tzinfo=timezone.utc)
            assert cli.today() == date(2026, month, 6)
    assert invoke("history", "airbase", "--measure", "pH", "--from", "2026-12-01")["results"] == []
    future = invoke("latest", "Rangitai", change=lambda t: t.replace("14-Sep 2026", "31-Dec 2026"))
    assert future["meta"]["partial"]
    assert cli.TERMS in " ".join(future["meta"]["warnings"])
    assert cli.read_time("14-Sep 2026 15:10pm") == ("2026-09-14", "15:10")
    assert cli.read_time("15-Jun 2026 12:08pm") == ("2026-06-15", "12:08")
    assert cli.read_time("06-Sep 2012 00:00am") == ("2012-09-06", None)
    assert cli.read_time("31-Feb 2026 10:00am") == cli.read_time("01-Jan 2090 10:00am") == cli.read_time("") == (None, None)
    # An old measurement is named with its date and stays out of the latest results.
    data = invoke("latest", "airbase")
    assert not any(r["measurement"] == "Sulphate" for r in data["results"])
    assert {"site_id": "SQ34861", "measurement": "Sulphate", "last_measured": "2006-03-28"} in data["meta"]["not_measured_in_last_year"], data["meta"]
    assert invoke("latest", "airbase", "--measure", "sulphate")["results"][0]["sample_date"] == "2006-03-28"
    old = invoke("latest", "airbase", today=date(2027, 8, 1))
    assert any(w.startswith("OLD") for w in old["meta"]["warnings"])
    empty = invoke("history", "airbase", "--measure", "pH", "--from", "2019-01-01", "--to", "2019-01-02")
    assert empty["results"] == [] and not empty["meta"]["partial"]


def check_odd_lines():
    data = invoke("latest", "Rangitai", change=lambda t: t.replace('"14-Sep 2026 14:30pm","E. coli","3"', '"14-Sep 2026 14:30pm","E. coli","see note"'))
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1 and "E. coli" in data["meta"]["skipped"][0] and len(data["results"]) > 10
    cut = invoke("latest", "Rangitai", change=lambda t: t[:-12])
    assert cut["meta"]["partial"] and cut["results"]
    assert not invoke("latest", "Rangitai", change=lambda t: t + "\n\n")["meta"]["partial"]


def check_failures():
    invoke("sites", page=lambda t: t.replace("SQ34829", "bad"), code=6)
    invoke("sites", page=lambda t: t.replace("</html>", ""), code=6)
    invoke("sites", page=lambda t: t.replace("</body>", '<a href="?page=2" rel="next">Next</a></body>'), code=6)
    extra = "<table><tr><td>Other</td><td>SQ99999</td></tr></table>"
    assert len(invoke("sites", page=lambda t: t.replace("</body>", extra + "</body>"))["results"]) == 22
    head = "\n".join  # keeps the lines below short
    invoke("latest", "Rangitai", change=lambda t: head(t.splitlines()[:3]), code=6)
    invoke("latest", "Rangitai", change=lambda t: t.replace("Collection Date", "Date"), code=6)
    invoke("latest", "Rangitai", change=lambda t: "<html>Sorry</html>", code=6)
    invoke("latest", "Rangitai", change=lambda t: t.replace("SQ34846", "SQ34847"), code=6)
    invoke("sites", page=lambda t: "<html><body>moved</body></html>", code=6)
    invoke("latest", "Rangitai", fail={"ecan": source.nzfetch.FetchError("timeout")}, code=5)
    invoke("latest", "Te Whanga", fail={"SQ35082": source.nzfetch.FetchError("timeout")}, code=5)
    invoke("sites", fail={"cic": source.nzfetch.UnexpectedReply("HTTP 404")}, code=6)
    limited = invoke("latest", "Rangitai", fail={"ecan": source.nzfetch.RateLimited("429", retry_after="45")}, code=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    check_fixtures()
    check_input()
    check_dates()
    check_odd_lines()
    check_failures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
