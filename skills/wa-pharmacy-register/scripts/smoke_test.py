#!/usr/bin/env python3
"""Check WA register fields offline and read one public register live."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    html = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "register.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = html.encode(), "text/html", cli.URL
        both = cli.run(["--postcode", "6000"])
        assert both["meta"]["total"] == both["meta"]["matches"] == 2
        a, b = both["results"]
        assert a["name"] == "Sample & Co" and a["conditions_flag"] == "Yes"
        assert a["address"] == "1 Test Road, EXAMPLE WA 6000"
        assert b["suburb"] == "Other Town" and b["state"] is b["phone"] is b["conditions_flag"] is None
        assert "Omitted" not in str(both)
        assert cli.run(["--name", "TEST", "--suburb", "other town"])["results"] == [b]
        assert cli.run(["--suburb", "other"])["error"]["code"] == 2
        assert cli.run(["--name", "missing"])["error"]["code"] == 2
        # A second valid row group used to hide the second premises entirely.
        split = html.replace("</tr>\n<tr>", "</tr>\n</tbody><tbody>\n<tr>", 1)
        assert split.count("<tbody>") == 2
        for bad in (split, html[:-10], html.replace("Conditions", "Column"),
                    html.replace("2026", "2024"), html.replace("2026", "2027"),
                    html.replace("WA 6000", "WA ---"), html.replace("1 Test Road", ""),
                    html.replace("</td>", "", 1), html.replace("</tr>", "", 2)):
            fetch.return_value = bad.encode(), "text/html", cli.URL
            assert cli.run(["--postcode", "6000"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["--name", "X"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run(["--name", "X"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(["--name", "X"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["--postcode", "6000"])
    assert "error" not in live, live.get("error")
    assert live["results"] and all(r["postcode"] == "6000" for r in live["results"])
    print("PASS", live["meta"]["latest_data"], live["meta"]["total"], "premises")
