#!/usr/bin/env python3
"""Offline command and source contracts."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture_page, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_offers():
    page = fixture_page()
    extra = page.replace(SAMPLE, SAMPLE + SAMPLE.replace("Earlybird", "Pre-sale"))
    with patch.object(cli, "fetch_text", return_value=extra):
        code, data = invoke("mt-hutt")
        assert code == 0 and data["meta"]["total"] == 20
        assert {r["group"] for r in data["results"] if r["tier"] == "Pre-sale"} == cli.GROUPS
    paged = page.replace("</html>", '<a href="?page=2" rel="nofollow next">Next</a></html>')
    with patch.object(cli, "fetch_text", return_value=paged):
        assert invoke("mt-hutt")[0] == 6
    with patch.object(cli, "fetch_text", return_value=page.replace("Renewal", "", 1)):
        code, data = invoke("“Mt–Hūtt”")
        assert not code and data["meta"]["topic"] == "mt-hutt"
        assert data["meta"]["skipped"][0]["row"] == 1 and len(data["results"]) == 15
    with patch.object(cli, "fetch_text", return_value=page.replace("Renewal", "Earlybird", 1)):
        assert invoke("mt-hutt")[0] == 6
    for old, new in (("1025", "10"), ("260", ""), ("Sale ends 31 March", ""), (">Ends 31 March<", "> <")):
        with patch.object(cli, "fetch_text", return_value=page.replace(old, new, 1)):
            code, data = invoke("mt-hutt")
            assert code == 0 and data["meta"]["partial"]
            assert data["meta"]["total"] == len(data["results"]) == 15
            assert data["meta"]["skipped_count"] == 1
            skipped, = data["meta"]["skipped"]
            assert skipped["group"] == "adult" and skipped["tier"] == "Renewal"
            assert data["results"][0]["tier"] == "Super Earlybird"
    notes = ('<li><strong>No holiday blackouts</strong> - all season</li>'
             '<div>Ages:</div><p>Kids 5 and under are free</p>'
             '<li><strong>First Tracks Season Pass</strong> - Weekends at Mt Hutt</li>'
             '<h6>What&#x27;s Included In 2027 Season Passes</h6>')
    hutt = page.replace("No holiday blackouts", notes)
    with patch.object(cli, "fetch_text", return_value=hutt):
        _, data = invoke("mt-hutt")
        meta = data["meta"]
        assert meta["season"] == "2027"
        assert meta["ages"] == "Kids 5 and under are free" and not meta["skipped_count"]
        assert meta["first_tracks_access"].endswith("Weekends at Mt Hutt")
        assert meta["blackouts"] == "No holiday blackouts - all season" and "night_ski" not in meta
    output = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=hutt.replace("260", "", 1)), redirect_stdout(output):
        assert cli.main(["mt-hutt"]) == 0
    for text in ("Season 2027", meta["ages"], meta["first_tracks_access"], "Skipped offers 1", "adult | 1 | Renewal"):
        assert text in output.getvalue()
    peak = (hutt.replace("mt-hutt-season-pass", "3-peak-pass").replace("Mt Hutt Season Pass", "3 Peak Season Pass")
            .replace("Kids 5 and under are free", "All ages").replace("Renewal", "Pass Renewal")
            .replace("Mt Hutt First Tracks", "First Tracks Add On")
            .replace("9am at Mt Hutt", "9am at Coronet Peak, The Remarkables and Mt Hutt")
            .replace("Weekends at Mt Hutt", "Daily at Coronet Peak and weekends at Mt Hutt")
            .replace("Student Passes", '<li><strong>Free Night Ski </strong>- Coronet Peak'
                     '<ul><li>Subject to conditions</li></ul></li>'
                     '<p><strong>Age Group Definitions</strong></p><p>Age on 1 June</p>Student Passes'))
    with patch.object(cli, "fetch_text", return_value=peak):
        _, data = invoke("3 Peak")
        meta = data["meta"]
        assert meta["age_group_definition"] == "Age on 1 June" and meta["ages"] == "All ages"
        assert "Coronet Peak" in meta["first_tracks_access"]
        assert meta["night_ski"].endswith("Subject to conditions")
    with patch.object(cli, "fetch_text", return_value=peak.replace("The Remarkables", "unknown")):
        assert invoke("3-peak")[0] == 6


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_offers()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
