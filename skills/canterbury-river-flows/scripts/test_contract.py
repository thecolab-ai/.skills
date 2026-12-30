#!/usr/bin/env python3
"""Check repository contracts and run the offline river fixtures."""
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    import cli
    from smoke_test import SAMPLE
    from unittest.mock import patch
    import re
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", SAMPLE.read_text(), flags=re.S)
    for args, count in (([], 2), (["--site", "101"], 1)):
        with patch.object(cli, "fetch_region", side_effect=[SAMPLE.read_text(), page]):
            mixed = cli.lookup(args)
        assert len(mixed["results"]) == count and mixed["meta"]["partial"]
        assert not mixed["meta"]["paging_complete"] and "south" in mixed["meta"]["warning"]
    with patch.object(cli, "fetch_region", side_effect=[SAMPLE.read_text(), page]):
        assert cli.lookup(["--site", "missing"])["error"]["code"] == 6
    with patch.object(cli, "fetch_region", return_value=page):
        assert cli.lookup([])["error"]["code"] == 6
    for old, new in (('data-region-origin="N"', 'data-region-origin="S"'),
                     ('<td>1.200</td>', '<td><del>1.200</del></td>')):
        with patch.object(cli, "fetch_region", return_value=SAMPLE.read_text().replace(old, new, 1)):
            assert cli.lookup(["--region", "north", "--site", "101"])["error"]["code"] == 6
    north = cli.BASE + "/RiverflowList/NORTH"
    for final, code in ((north + "/", 0), (cli.BASE, 6), (north.replace("NORTH", "SOUTH"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.read_bytes(), "", final)):
            data = cli.lookup(["--region", "north"])
        assert data.get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", north)):
        assert cli.lookup(["--region", "north"])["error"]["code"] == 6
    with patch.object(cli, "fetch_region", return_value=SAMPLE.read_text().replace("/101", "/")):
        assert cli.lookup(["--region", "north", "--site", "101"])["error"]["code"] == 6
    for damaged in (SAMPLE.read_text().replace("/101", "/"), SAMPLE.read_text().replace("<td>0</td>", "", 1),
                SAMPLE.read_text().replace("<tbody>", "<tbody>" + SAMPLE.read_text().split("<tbody>")[1].split("</tr>")[0] + "</tr>")):
        with patch.object(cli, "fetch_region", return_value=damaged):
            data = cli.lookup(["--region", "north", "--site", "102"])
            assert data["meta"]["omitted_count"] == (2 if damaged.count("/101") == 2 else 1)
            assert data["meta"]["omitted"][0]["site"] == "Example Bridge"
            assert data["results"][0]["site_id"] == "102"
    sample = SAMPLE.read_text()
    with patch.object(cli, "fetch_region", return_value=sample.replace(
            "<td></td><td></td><td>10.9", "<td>N/A</td><td>12</td><td>10.9")):
        partial = cli.lookup(["--region", "north", "--site", "101"])
        bridge, = partial["results"]
        assert bridge["stage_m"] == 1.2 and bridge["flow_m3_s"] == 0
        assert bridge["mean_annual_flood_m3_s"] is None and bridge["flood_1_in_10_year_m3_s"] == 12
        assert partial["meta"]["partial"] and not partial["meta"]["omitted"]
        assert "Example Bridge" in partial["meta"]["warning"]
    with patch.object(cli, "fetch_region", return_value=sample.replace(
            "</div>", '<a href="?page=2" rel="next">Next</a></div>')):
        assert cli.lookup(["--region", "north"])["error"]["code"] == 6
    with patch.object(cli, "fetch_region", return_value=sample.replace(
            "<td></td><td></td><td>10.9", "<td>6.7</td><td>12</td><td>10.9")):
        bridge, lake = cli.lookup(["--region", "north"])["results"]
        assert (bridge["mean_annual_flood_m3_s"], bridge["flood_1_in_10_year_m3_s"]) == (6.7, 12)
        assert bridge["water_temp_c"] == 10.9 and lake["mean_annual_flood_m3_s"] is None
    for damaged in (sample.replace('data-location="N"', 'data-location="S"', 1),
                    sample.replace("<th><a", "<td><a", 1).replace("</a></th>", "</a></td>", 1)):
        with patch.object(cli, "fetch_region", return_value=damaged):
            mixed = cli.lookup(["--region", "north"])
        assert [r["site_id"] for r in mixed["results"]] == ["102"]
        assert mixed["meta"]["omitted_count"] == 1 and mixed["meta"]["omitted"][0]["site"] == "Example Bridge"
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("river levels, timestamps and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
