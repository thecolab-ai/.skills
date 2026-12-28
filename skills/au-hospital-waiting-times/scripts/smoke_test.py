#!/usr/bin/env python3
"""Exercise AIHW directory, annual extracts, suppression and outages."""
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def fixture(name):
    path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / (name + ".json")
    return json.loads(path.read_text())


def check_fixtures():
    with patch.object(cli, "fetch") as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = fixture("hosp")
        assert cli.run(["search", "melbourne"])["results"][0]["code"] == "H0371"
        assert cli.run(["search", "missing"])["error"]["code"] == 2
        fetch.return_value = fixture("ed26")
        ed = ["emergency", "h0632", "--year", "2026"]
        assert cli.run(ed)["results"][0]["value"] == "16%"
        caution_ed = fixture("ed26")
        caution_ed["result"]["data"][0].update(
            formatted_value="81%*", suppression="*", caveat="* Interpret with caution")
        fetch.return_value = caution_ed
        caution_res = cli.run(ed)["results"][0]
        assert caution_res["value"] == "81%*" and caution_res["suppression"] == "*" and caution_res["caveat"]
        command = ["surgery", "H0371", "--year", "2026"]
        fetch.return_value = fixture("es26")
        result = cli.run(command)
        assert result["meta"]["latest_data"] == "2026-06-30"
        assert result["results"][0]["value"] == "244 days"
        suppressed = result["results"][1]
        assert suppressed["value"] is None and suppressed["suppression"] == "NP" and suppressed["caveat"]
        caution_es = fixture("es26")
        caution_es["result"]["data"][0].update(
            formatted_value="244 days*", suppression="*", caveat="* Interpret with caution")
        fetch.return_value = caution_es
        assert cli.run(command)["results"][0]["value"] == "244 days*"
        bad_caution = fixture("ed26")
        bad_caution["result"]["data"][0].update(formatted_value="101%*", suppression="*")
        fetch.return_value = bad_caution
        assert cli.run(ed)["error"]["code"] == 6
        fetch.return_value = fixture("es26")
        assert cli.run(command + ["--filter", "KNEE"])["meta"]["matches"] == 1
        assert cli.run(command + ["--filter", "missing"])["error"]["code"] == 2
        for key, value in (("reporting_end_date", "2024-06-30"), ("measure_code", "other"),
                           ("reporting_unit_code", "H0001")):
            fetch.return_value = fixture("es26")
            fetch.return_value["result"]["data"][0][key] = value
            assert cli.run(command)["error"]["code"] == 6
        fetch.return_value = fixture("es26")
        page = fetch.return_value["result"]["pagination"]
        page["total_results_available"] = 1001
        assert cli.run(command)["error"]["code"] == 6
        fetch.return_value = fixture("empty-extract")
        assert "No entries listed" in cli.run(command)["meta"]["scope"]
        fetch.return_value["version_information"]["date_uploaded"] = "2021-01-01"
        assert "stale" in cli.run(command)["meta"]["scope"]
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="45")
        assert cli.run(ed)["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run(ed)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(ed)["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["emergency", "H0632", "--year", "2025"])
    assert "error" not in live, live.get("error")
    assert live["results"] and live["meta"]["paging_complete"]
    print("PASS", live["meta"]["matches"], "triage categories", live["meta"]["latest_data"])
