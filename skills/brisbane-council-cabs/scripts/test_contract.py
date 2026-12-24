#!/usr/bin/env python3
"""Check schedule scope, cross-references, road qualifiers and holiday notices."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = ROOT / "tests/fixtures"
    service = (fixtures / "service.html").read_text(encoding="utf-8")
    sample = json.loads((fixtures / "source-sample.json").read_text(encoding="utf-8"))
    rows = sample["rows"]
    info = dict(sample["metadata"], records_count=len(rows))
    dataset = dict(dataset_id="council-cabs-schedule", metas={"default": info})

    def run(*args, expected=0, source=rows, page=service):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[dataset, source]), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
            result = cli.lookup(list(args))
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == expected, result
        if expected:
            assert not result["results"]
        return result

    full = run()
    m = full["meta"]
    assert m["returned"] == m["total"] == len(rows) and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == info["modified"] and "over a year old" in m["scope"]
    change, passengers, general = m["notices"]
    assert "Saturday 26 December 2026. Book by 12 noon Thursday 24 December" in change
    assert "Tuesday 26 January 2027. An alternative service" in change
    assert "Companion Card" in passengers and "public holidays" in general
    mansfield = run("--suburb", "  mansFIELD ")["results"]
    assert len(mansfield) == 4 and len({r["notes"] for r in mansfield}) == 2
    plaza, = run("--suburb", "Mansfield", "--destination", "Gravatt Plaza")["results"]
    assert plaza["notes"] == "south of Wecker Road" and plaza["one_way_aud"] == 1.5
    village, = run("--destination", "Toowong")["results"]
    assert village["notes"] == "except University of Queensland"
    ref, = run("--suburb", "Toombul")["results"]
    assert ref["see_suburb"] == "Nundah" and ref["one_way_aud"] is None and ref["day"] is None
    run("--suburb", "Man", expected=2)
    run("--destination", " ", expected=2)
    run("--suburb", "Bardon", "--destination", "Toowong", expected=2)
    for bad in ([], rows[:-1], rows + rows, rows[:-1] + rows[:1]):
        run(expected=6, source=bad)
    for change in (dict(one_way_fare_in_dollars=None), dict(one_way_fare_in_dollars=True),
                   dict(one_way_fare_in_dollars=40), dict(day=""), dict(destination=None)):
        altered = [dict(rows[0], **change)] + rows[1:]
        meta = run(source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0]["suburb"] == "Bardon"
        run("--destination", "Indooroopilly", source=altered, expected=6)
    for page in ("", service.replace("public holidays", "unknown"), service.replace("</html>", ""),
                 service.replace("one-way", "return"), service.replace("</li>", "", 1)):
        run(expected=6, page=page)
    run(expected=4, page=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    limit = run(expected=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="90"))
    assert limit["error"]["retry_after"] == "90"
    info["modified"] = "2099-12-01T00:00:00Z"
    run(expected=6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
