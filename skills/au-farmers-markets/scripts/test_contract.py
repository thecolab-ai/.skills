#!/usr/bin/env python3
"""Offline spatial, parser and access cases."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def check_identity():
    row = check_fixture()
    with patch.object(cli, "fetch_json", return_value=[row, dict(row, lat="?")]):
        assert cli.lookup(ARGS)["error"]["code"] == 6
    with patch.object(cli, "fetch_json", return_value=[dict(row, store="&nbsp;")]):
        assert cli.lookup(ARGS)["error"]["code"] == 6


def check_unknown_hours():
    row = check_fixture()
    with patch.object(cli, "fetch_json", return_value=[row, dict(row, id="42", hours="")]):
        known, unknown = cli.lookup(ARGS)["results"]
        assert known["schedule_warning"] is None
        assert "Incomplete" in unknown["schedule_warning"] and "different hours" not in unknown["schedule_warning"]


def cases():
    check_identity()
    check_unknown_hours()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        url = cli.ROOT + "/wp-admin/admin-ajax.php?action=store_search&max_results=200&lat=-33.8688&lng=151.2093"
        fetch.return_value = (b'""', "application/json", url + "&search_radius=50")
        assert cli.lookup(ARGS)["meta"]["returned"] == 0
        for body, final in [(b'""', url), (b'""', url + "&search_radius=10"), (b'', url + "&search_radius=50")]:
            fetch.return_value = (body, "application/json", final)
            assert cli.lookup(ARGS)["error"]["code"] == 6
    row = check_fixture()
    with patch.object(cli, "fetch_json", return_value=[row]) as fetch:
        geo = cli.lookup(ARGS + ["--format", "geojson", "--bbox", "151,-34,152,-33"])
        assert geo["features"][0]["geometry"]["coordinates"] == [151.20, -33.86]
        assert cli.lookup(ARGS + ["--bbox", "152,-28,154,-27"])["error"]["code"] == 2
        assert cli.lookup(["near", "nan", "138"])["error"]["code"] == 2
        fetch.return_value = [dict(row, id=str(i)) for i in range(200)]
        info = cli.lookup(ARGS)["meta"]
        assert info["partial"] and info["total"] is None and not info["paging_complete"]
        fetch.return_value = [dict(row, market_days="Every Wednesday", email="hidden")]
        listing = cli.lookup(ARGS)["results"][0]
        assert "Conflicting" in listing["schedule_warning"] and "email" not in listing
        fetch.return_value = [dict(row, hours="")]
        listing = cli.lookup(ARGS)["results"][0]
        assert listing["schedule_warning"] and listing["hours"] is None
        empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
        fetch.return_value = empty
        result = cli.lookup(ARGS)
        assert result["results"] == [] and result["meta"]["source_count"] == 0
        assert "No locations" in result["meta"]["scope"]
        assert cli.lookup(ARGS + ["--format", "geojson"])["features"] == []
        for malformed in ([], None, {}, False, 0, " ", "error"):
            fetch.return_value = malformed
            assert cli.lookup(ARGS)["error"]["code"] == 6
        for changes in ({"state": ""}, {"lat": "NaN"}, {"market_days": None},
                        {"hours": "<p>Monday Closed</p>"}, {"store": None}):
            fetch.return_value = [dict(row, **changes)]
            assert cli.lookup(ARGS)["error"]["code"] == 6
        rival = dict(row, id="42", store="Exāmple Farmers Market", hours=row["hours"].replace("8:30", "9:00"))
        fetch.return_value = [row, rival, dict(row, id="43", store="Broken Market", lat="?"), None]
        hits = cli.lookup(ARGS + ["--find", "Example–Farmers’ Market"])
        meta = hits["meta"]
        assert meta["partial"] and meta["skipped"] == 2 and meta["source_count"] == 4
        assert meta["skipped_records"] == ["listing 3 (Broken Market)", "listing 4"]
        assert [r["id"] for r in hits["results"]] == ["5879", "42"]
        assert all("5879, 42" in r["schedule_warning"] for r in hits["results"])
        assert cli.lookup(ARGS + ["--find", "broken"])["error"]["code"] == 6
        geo = cli.lookup(ARGS + ["--find", "2000", "--format", "geojson"])
        assert geo["meta"]["skipped"] == 2 and len(geo["features"]) == 2
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["near", "-33", "151"]) == 0
        assert "Skipped 2" in out.getvalue() and "ID 42" in out.getvalue() and "partial" in out.getvalue()
        fetch.return_value = [row, dict(rival, city="Elsewhere", zip="2001", address="New address")]
        assert cli.lookup(ARGS + ["--find", "example street"])["results"][0]["schedule_warning"] is None
        assert cli.lookup(ARGS + ["--find", "Elsewhere"])["meta"]["returned"] == 1
        assert cli.lookup(ARGS + ["--find", " ’ "])["error"]["code"] == 2
        assert cli.lookup(ARGS + ["--find", "missing"])["error"]["code"] == 2
        for radius in ("500", "1000", "4000"):
            assert cli.lookup(ARGS + ["--km", radius])["meta"]["radius_km"] == int(radius)
            assert "search_radius=" + radius in fetch.call_args.args[0]
        fetch.return_value = [dict(row, id=str(i)) for i in range(199)] + [None]
        assert cli.lookup(ARGS)["meta"]["total"] is None
        fetch.return_value[-1] = dict(row, id="199")
        assert cli.lookup(ARGS + ["--bbox", "152,-28,154,-27"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        error = cli.lookup(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.lookup(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("location_and_failure_cases")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
