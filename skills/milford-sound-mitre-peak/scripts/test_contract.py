#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import check_fixture, invoke, SAMPLE, TERMS
from contract_test import audit_skill


def check_answers():
    extra = """<ul><li>3.5 hour guided Milford Track walk</li><li>2-hour cruise</li>
    <li>Complimentary pick-ups from most hotels</li><li>Complimentary wifi</li></ul>
    <p>Walks are easy with maximum duration 45 minutes.</p>
    <h3>Related trips</h3><ul><li>5-hour cruise</li></ul>"""
    page = SAMPLE.replace("May - September", "May–September").replace("</html>", extra + "</html>")
    with patch.object(cli, "fetch_text", side_effect=[page, TERMS]):
        code, data = invoke("“Crūise”")
    meta = data["meta"]
    assert code == 0 and meta["quick_details"]["May - September - Departs at"].startswith("11.00")
    assert meta["trip_details"] == ["3.5 hour guided Milford Track walk", "2-hour cruise",
                                   "Complimentary pick-ups from most hotels", "Complimentary wifi",
                                   "Walks are easy with maximum duration 45 minutes."]
    # The two displays need not use the same order.
    marker = 'class="customer-type prices__list"'
    head, adult, child, rest = SAMPLE.split(marker, 3)
    reordered = marker.join([head, child, adult, rest])
    with patch.object(cli, "fetch_text", side_effect=[reordered, TERMS]):
        code, data = invoke()
    assert code == 0 and [r["price"] for r in data["results"]] == ["NZ$179", "NZ$90", "Free"]
    # A second conflicting Child price also makes the original Child row unsafe.
    duplicate = SAMPLE.replace("<h3>Infant</h3>", "<h3>Child</h3>", 1)
    with patch.object(cli, "fetch_text", side_effect=[duplicate, TERMS]):
        code, data = invoke()
    assert code == 0 and data["meta"]["skipped_rows"] == ["Child", "Infant"]
    assert [r["category"] for r in data["results"]] == ["Adult"]
    with patch.object(cli, "fetch_text", side_effect=ValueError("test")) as fetch:
        assert invoke("Cōach–Fly")[0] == 6
        assert cli.PACKAGES["coach-fly"][0] in fetch.call_args.args[0]
    for broken, label in ((SAMPLE.replace("179", "170", 1), "Adult"),
                          (SAMPLE.replace("Ages 4-14", ""), "Child"),
                          (SAMPLE.replace("price__amount", "other", 1), "Adult")):
        with patch.object(cli, "fetch_text", side_effect=[broken, TERMS]):
            code, data = invoke()
        meta = data["meta"]
        assert code == 0 and meta["skipped_rows"] == [label] and meta["skipped"] == 1
        assert meta["total"] == 3 and meta["returned"] == 2 and not meta["paging_complete"]
        assert label in meta["scope"] and label not in [r["category"] for r in data["results"]]



if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_answers()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
