#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from smoke_test import FIXTURES, check_fixture, invoke, response

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_parks():
    sample = (FIXTURES / "park.html").read_text()
    details = """
    <p>Vehicle entry from Example Lane.</p><p>Pedestrians can access via Example Arcade.</p>
    <p>Access to hospital via the skybridge on Level 5.</p>
    <p>There are 1,050 parking bays.</p>
    <p>There are 3 accessible parking spaces. Permit required.</p>
    <h2>After hours vehicle release</h2><p>Call security.</p><p>Extra fee.</p>
    <h2>Electric vehicle (EV) charging stations</h2><p>Fast charger out of order.</p>
    <h2>Location</h2>
    """
    page = sample.replace("<table>", details + "<table>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(page)) as fetch:
        code, data = invoke("“Hōbart–Central Car Park”")
        assert not code and not data["meta"]["partial"]
        row = data["results"][0]
        assert row["parking_bays"] == 1050 and "Permit required" in row["accessible_parking"]
        assert "out of order" in row["ev_charging"] and "Level 5" in row["skybridge"]
        assert "Lane" in row["vehicle_entry"] and "Arcade" in row["pedestrian_access"]
        assert row["after_hours_release"] == "Call security. Extra fee."
        assert cli.park_name("Ārgyle St") == cli.park_name("Argyle Street") == "argyle"
        assert cli.park_name("Centre—point") == "centrepoint"
        fetch.return_value = response(page, "argyle")
        assert invoke("central")[0] == 6
        for bad in (sample.replace("</html>", "<a rel = 'next'></a></html>"),
                    sample.replace("</html>", '<a href="?page=2" rel="nofollow next">More</a></html>'),
                    sample.replace("0-1 hours", "0 1 hours"),
                    sample.replace("Cars</th><th>Motorcycles", "Cars Motorcycles"),
                    sample.replace("Overnight fee: $2", "Overnight fee: <del>$2</del>"),
                    sample.replace("Maximum charge: $9", "Maximum charge: <s>$9</s>"),
                    sample.replace("Saturday 08:15 AM–05:30 PM", "Saturday 08:15 AM–05:30 PM except holidays"),
                    sample.replace("<td>$", "<td>unverified $")):
            fetch.return_value = response(bad)
            assert invoke("central")[0] == 6
        changed = page.replace("0-1 hours", "0–1 hours").replace("Sunday 08:15", "Sunday 09:15")
        changed = changed.replace("Friday 08:15 AM–05:30 PM", "Friday unknown")
        broken = [changed.replace("$4", value, 1) for value in ("", "TBC", "<del>$4</del>")]
        broken.append(changed.replace("<tr><td>3-4", '<tr style="text-decoration:line-through"><td>3-4'))
        broken.append(broken[0].replace("Friday unknown", "Friday <del>08:15 AM–05:30 PM</del>"))
        for damaged in broken:
            fetch.return_value = response(damaged)
            code, data = invoke("central")
            assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
            assert data["meta"]["skipped"] == ["Hours / Friday", "Standard fees / 3-4 hours"]
            row = data["results"][0]
            assert len(row["regular_hours"]) == 6 and "Friday" not in row["regular_hours"]
            assert row["regular_hours"]["Sunday"]["opens"] == "09:15"
            bands = row["fees_aud"]["standard"]
            assert len(bands) == 8 and bands[3]["duration"] == "4-5 hours"
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["central"]) == 0
        assert "out of order" in out.getvalue() and "Skipped 2" in out.getvalue()


if __name__ == "__main__":
    check_parks()
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
