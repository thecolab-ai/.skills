#!/usr/bin/env python3
"""Offline shipping, timestamps, completeness and error checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/ships.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    import re
    before, cruise = PAGE.split('<section class="shipping-section shipping-section--cruise">')
    empty_page = before + '<section class="shipping-section shipping-section--cruise">' + re.sub(
        r'<tr class="(?:hide )?ship-item".*?</tr>', "", cruise, flags=re.S)
    code, empty = invoke(empty_page, "cruise")
    assert code == 0 and empty["results"] == []
    assert any("No vessels listed" in warning for warning in empty["meta"]["warnings"])
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page):
        assert_empty_text(cli.main, ["cruise"], "No vessels listed")
    head, tail = empty_page.rsplit("</table>", 1)
    for damaged in (head + "<tr><td>Schedule unavailable</td></tr></table>" + tail,
                    head + "<tbody>Schedule unavailable</tbody></table>" + tail,
                    head + "<caption>Silver Moon</caption></table>" + tail,
                    head + "</table><p>Unable to load the schedule</p>" + tail,
                    head + "</table><div>" + tail,
                    empty_page.replace("</html>", "<a rel='next' href='?page=2'>More</a></html>")):
        assert invoke(damaged, "cruise")[0] == 6, damaged[-300:]
    code, data = invoke(PAGE, "cruise")
    meta = data["meta"]
    assert code == 0 and meta["partial"] and meta["total"] == 2 and meta["paging_complete"]
    assert "stale" in meta["warnings"][-1] and meta["in_port_date"] == "2026-12-24"
    assert meta["latest_data"] == "23/12/2026 07:00 AM"
    relative = PAGE.replace("23/12/2026 07:00 AM", "Today at 08:54 AM").replace("24/12/2026)", "31/12/2026)")
    _, current = cli.parse(relative, "cruise", date(2026, 12, 31))
    assert current["latest_data"] == "Today at 08:54 AM" and current["update_date"] == "2026-12-31"
    assert "stale" not in current["warnings"][-1]
    _, cached = cli.parse(relative, "cruise", date(2027, 1, 1))
    assert "stale" in cached["warnings"][-1]
    _, previous = cli.parse(relative.replace("Today", "Yesterday"), "cruise", date(2026, 12, 31))
    assert previous["update_date"] == "2026-12-30" and "stale" in previous["warnings"][-1]
    first, last = data["results"]
    assert first["POB"].endswith("09:30") and first["ETA"].endswith("10:00")
    assert first["Passengers"] == "746" and last["Passengers"] is None and "Anchor" not in first
    assert invoke(PAGE, "cruise", "--vessel", "moon")[1]["results"] == [last]
    port, = invoke(PAGE, "inport")[1]["results"]
    assert port["Vessel Name"] == "Aegean Spirit" and port["Berth"] == "8"
    for args in (("cruise", "--vessel", " "), ("cruise", "--vessel", "absent"), ("invalid",)):
        assert invoke(PAGE, *args)[0] == 2
    for old, new, key in [("11/01/2027<br>17:30", "TBC", "ETD"), ("10:00", "25:00", "ETA"),
                          ("11/01/2027<br>10:00", "", "ETA"), ("11/01/2027<br>09:30", "TBA", "POB")]:
        broken = PAGE.replace(old, new, 1)
        code, result = invoke(broken, "cruise")
        assert code == 0 and result["results"] == [dict(first, **{key: None}), last]
        assert any("Seven Seas Explorer" in w and key in w for w in result["meta"]["warnings"])
    for old in ("</html>", "Silver Moon", "07:00 AM", "hide ship-item", "ETA",
                "Passengers", "746</td>", "Cruise ship arrivals"):
        assert invoke(PAGE.replace(old, "", 1), "cruise")[0] == 6, old
    for bad in ("", PAGE + '<a rel="next">Next</a>', PAGE.replace("</html>", "<link href='?p=2' rel=next></html>")):
        assert invoke(bad, "cruise")[0] == 6
    assert invoke(PAGE, "arrivals")[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"), "inport")[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), "inport")
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"), "inport")[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
