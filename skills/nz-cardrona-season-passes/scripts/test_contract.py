#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import check_fixture, invoke, page, replies, SAMPLE

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_releases():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("saver", "--release", "5")[0] == 2 and not fetch.called
        assert invoke("saver", "--category", "guest")[0] == 2 and not fetch.called
        for invalid in ("-1", "−2", "“-3”"):
            fetch.side_effect = replies(page(SAMPLE))
            assert invoke("saver", "--release", invalid)[0] == 2 and not fetch.called
        schedule = "March purchases have three payments after the deposit."
        info = {"__typename": "SectionHalfImage", "title": "More information", "accordion": [
            {"title": "Interest-free payment plans", "description": {"nodeType": "text", "value": schedule}}]}
        fetch.side_effect = replies(page(json.dumps([*json.loads(SAMPLE), info])))
        code, data = invoke("saver")
        assert not code and data["meta"]["payment_plan_details"] == schedule
        assert "purchase date" in data["meta"]["notice"]
        for damaged in ([None], [{"title": "Interest-free payment plans", "description": None}]):
            info["accordion"] = damaged
            fetch.side_effect = replies(page(json.dumps([*json.loads(SAMPLE), info])))
            code, data = invoke("saver")
            assert not code and data["meta"]["payment_plan_details"] is None
            assert data["meta"]["returned"] == 4
        for release in ("2", "Drop–Two", "drop 2"):
            fetch.side_effect = replies(page(SAMPLE))
            code, data = invoke("“Unlīmited–Pass”", "--category", "Student", "--release", release)
            assert not code and data["meta"]["returned"] == 1 and data["meta"]["total"] == 4
            assert data["meta"]["payment_plan"] == "$100 deposit + four instalments"
            assert data["results"][0]["prices"] == {"Student NZ / AUS Full-time": "$879"}
        fetch.side_effect = replies(page(SAMPLE))
        code, data = invoke("Saver Season Pass", "--category", "student")
        assert not code and [next(iter(row["prices"].values())) for row in data["results"]] == ["N/A", "N/A", "NA", "N/A"]
        for before, after in (("Drop Two", "Missing"), ("$1,579", "$1,580"), ("$439", "")):
            damaged = page(SAMPLE.replace(before, after, 1))
            fetch.side_effect = replies(damaged)
            code, data = invoke("unlimited")
            assert not code and data["meta"]["skipped"] == ["Drop Two"] and data["meta"]["skipped_count"] == 1
            assert [r["release"] for r in data["results"]] == ["Drop One", "Drop Three", "Drop Four"]
            fetch.side_effect = replies(damaged)
            assert invoke("unlimited", "--release", "2")[0] == 6
        sections = json.loads(SAMPLE)
        sections[1]["columnItems"][2]["ctaText"] = "Sold Out"
        sections[1]["columnItems"][2]["lineItems"][0]["price"] = "$999"
        fetch.side_effect = replies(page(json.dumps(sections)))
        assert invoke("unlimited")[0] == 6
        sections = json.loads(SAMPLE)
        del sections[1]["columnItems"][1]
        fetch.side_effect = replies(page(json.dumps(sections)))
        code, data = invoke("unlimited")
        assert not code and data["meta"]["skipped"] == ["Drop One"] and len(data["results"]) == 3
        fetch.side_effect = replies(page(SAMPLE.replace('"tabValue": "unlimited"', '"tabValue": "other"')))
        assert invoke("unlimited")[0] == 6
        for index in (0, 1):
            responses = replies(page(SAMPLE))
            responses[index] = (*responses[index][:2], cli.URL + "/unexpected")
            fetch.side_effect = responses
            assert invoke("saver")[0] == 6
        fetch.side_effect = replies(page(SAMPLE) + "<a rel='next'>")
        assert invoke("saver")[0] == 6


if __name__ == "__main__":
    check_releases()
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
