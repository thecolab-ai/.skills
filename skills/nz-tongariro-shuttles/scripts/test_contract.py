#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import XML, SUMMER, TABLE, invoke
    from unittest.mock import patch
    import cli
    with patch.object(cli, "fetch", side_effect=[XML.replace("2026", "2024"), SUMMER, TABLE]):
        assert "over a year" in invoke(0)[1]["meta"]["warning"]
    ticket = "Ticket purchase locations From the driver via EFTPOS."
    amended = SUMMER.replace("</main>", f"<p>{ticket}</p></main>").replace("7 - 12", "7–12")
    mixed = TABLE.replace("5.45am", "5.90am").replace("KETETAHI", "“KETETĀHI”")
    with patch.object(cli, "fetch", side_effect=[XML, amended, mixed]):
        _, data = invoke(0)
        summer_row, table_row = data["results"]
        assert ticket in summer_row["conditions"] and "7–12" in summer_row["fares_nzd"][1]
        assert table_row["outward_times"] == ["7am", "8.15am"]
        assert data["meta"]["skipped_count"] == 1 and "timetable am time 1 (5.90am)" in data["meta"]["warning"]
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER, TABLE.replace("7am", "5.45am")]):
        assert invoke(0)[1]["meta"]["skipped_count"] == 1
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER, TABLE.replace("8.15am", "7.00am")]):
        _, duplicate = invoke(0)
        assert duplicate["results"][1]["outward_times"] == ["5.45am", "7am"]
        assert duplicate["meta"]["skipped_count"] == 1
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER, TABLE.replace("<html>", "<html><title>Service Unavailable</title>")]):
        invoke(6)
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER.replace("$75", "$?"), TABLE]):
        _, partial = invoke(0)
        assert partial["results"][0]["fares_nzd"] == ["ADULT $90 (age 13+)"]
        assert partial["meta"]["skipped_rows"] == ["summer YOUTH fare"]
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER.replace("$75", "$?").replace("$90", "$?"), TABLE]):
        invoke(6)
    for bad in (TABLE.replace("5.45am, 7am and 8.15am", "5.90am"),
                TABLE.replace("<main>", "<main>Service unavailable")):
        with patch.object(cli, "fetch", side_effect=[XML, SUMMER, bad]):
            invoke(6)
    same = TABLE.replace("5.45am, 7am and 8.15am", "5.30am, 6.45am and 8.00am").replace(
        "1.30pm, 3.00pm and 5.00pm", "1.00pm, 2.30pm and 4.00pm").replace("Friday, Saturday, and Sunday", "Everyday")
    for policy, conflict in (("booking is not required", False), ("booking is required", True)):
        with patch.object(cli, "fetch", side_effect=[XML, SUMMER, same.replace("booking is not required", policy)]):
            assert invoke(0)[1]["meta"]["schedule_conflict"] is conflict
    with patch.object(cli, "fetch", side_effect=[XML, SUMMER, same.replace("8.00am", "8am").replace("4.00pm", "4pm")]):
        assert not invoke(0)[1]["meta"]["schedule_conflict"]
    hidden = TABLE.replace("<html>", "<html><template>").replace("</html>", "</template></html>")
    for page in (TABLE + '<link rel="alternate next" href="/2">', hidden):
        with patch.object(cli, "fetch", side_effect=[XML, SUMMER, page]):
            invoke(6)
    sitemap = (XML.encode(), "application/xml", cli.INDEX)
    summer = (SUMMER.encode(), "text/html", cli.URL)
    table = (TABLE.encode(), "text/html", cli.URL + "timetable")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[sitemap, summer, table]):
        invoke(0)
    for position in range(3):
        replies = [sitemap, summer, table]
        body, mime, _ = replies[position]
        replies[position] = (body, mime, cli.URL + "other")
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            invoke(6)
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
