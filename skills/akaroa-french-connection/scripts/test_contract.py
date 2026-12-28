#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from unittest.mock import patch

import cli
from smoke_test import check_fixture, HOME, SAMPLE, invoke, replies

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_answers():
    tour = (SAMPLE.replace("Sample 1", "Barry's Bay").replace("Sample 2", "Haslwell Pools")
            .replace("Sample 3", "Duvachelle").replace(" - ", " – ")
            .replace("daily shuttle", "daily shuttle with scenic stops on the return")
            .replace("</html>", '<div class="pathway__body"><h4>Hilltop Views</h4></div></html>')
            .replace("Akaroa)", "Ākaroa)", 1))
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for spelling, query in (("Duvauchelle", "Dūvac"), ("Halswell Pools", "Haslw")):
            fetch.side_effect = replies(SAMPLE.replace("Sample 1", spelling), HOME)
            code, data = invoke("to-christchurch", "--stop", query)
            assert code == 0 and data["results"] == [{"stop": spelling, "time": "4.10pm"}]
        fetch.side_effect = replies(SAMPLE.replace("10.50am", "10.50pm"), HOME)
        code, data = invoke()
        assert not code and data["results"][-1]["time"] == "11.00am"
        assert data["meta"]["skipped"] == ["stop 9 (Sample 8)"]
        fetch.side_effect = replies(SAMPLE.replace("11.00am", "1.00am"), HOME)
        code, data = invoke()
        assert not code and len(data["results"]) == 9 and data["results"][-1]["time"] == "10.50am"
        for query, clock in (("“Bārry’s–Bay”", "9.00am"), ("halswell", "9.30am"), ("Duvauchelle", "9.40am"), ("Duvac", "9.40am")):
            fetch.side_effect = replies(tour, HOME.replace(" - ", " — "))
            code, data = invoke("to-akaroa", "--stop", query)
            assert not code and data["meta"]["total"] == 1 and data["results"][0]["time"] == clock
            assert data["meta"]["scenic_stops"] == ["Hilltop Views"]
            assert "on the return" in data["meta"]["scenic_note"]
        for query in (" ", "Auckland"):
            fetch.side_effect = replies(tour, HOME)
            assert invoke("to-akaroa", "--stop", query)[0] == 2
        for bad in ("8.50am", "9.99am", "9.00pm", ""):
            damaged = SAMPLE.replace("9.00am", bad)
            fetch.side_effect = replies(damaged, HOME)
            code, data = invoke()
            assert not code and len(data["results"]) == 9
            assert data["meta"]["skipped_count"] == 1 and "Sample 1" in data["meta"]["skipped"][0]
            assert "Sample 1" in data["meta"]["scope"]
            fetch.side_effect = replies(damaged, HOME)
            assert invoke("to-akaroa", "--stop", "Sample 1")[0] == 6
        fetch.side_effect = replies(SAMPLE.replace("4.10pm", "4.99pm"), HOME)
        assert invoke()[1]["meta"]["total"] == 10
        fetch.side_effect = replies("<!--" + SAMPLE + "-->", HOME)
        assert invoke()[0] == 6
        for index in (0, 1):
            pages = replies(SAMPLE, HOME)
            pages[index] = (*pages[index][:2], cli.URL + "/maintenance")
            fetch.side_effect = pages
            assert invoke()[0] == 6


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_answers()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
