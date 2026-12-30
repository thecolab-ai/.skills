#!/usr/bin/env python3
"""Offline repository and Breakers contracts."""
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_filters(sample):
    page = sample.replace(">Example A<", ">S.E. Melbourne Phoenix<").replace(">Example B<", ">Example Kings<")
    with patch.object(cli, "fetch_page", return_value=page):
        for query in ("S.E. Melbourne", "SE Melbourne", "South–East Melbourne Phoenix"):
            code, data = run("--round", "Rd 013", "--opponent", query, "--venue", "‘Exāmple–Arena’")
            assert code == 0 and data["meta"]["returned"] == 1
            assert data["results"][0]["home"] == "S.E. Melbourne Phoenix"
        assert run("--venue", "Stadium")[1]["results"][0]["away"] == "Example Kings"
        assert run("--round", "R13")[1]["meta"]["returned"] == 2
        assert run("--round", "13", "--venue", " ")[0] == 2
        assert run("--opponent", "Phoenix", "--venue", "Stadium")[0] == 2
        for fragment in ("S.", "E.", "E. Melbourne"):
            code, data = run("--opponent", fragment)
            assert code == 0 and data["meta"]["returned"] == 1, fragment
    with patch.object(cli, "fetch_page", return_value=sample.replace("Round 13", "Preseason")):
        assert run("--round", "Pre-season")[1]["meta"]["returned"] == 2


def check_partial(sample):
    duplicate = sample.replace("nz-breakers-v-example-men-22", "example-v-nz-breakers-men-18")
    with patch.object(cli, "fetch_page", return_value=duplicate):
        assert run("--round", "13")[0] == 6
    extra_link = duplicate.replace('<a data-card', '<a href="/schedule/other"></a><a data-card', 1)
    with patch.object(cli, "fetch_page", return_value=extra_link):
        assert run("--round", "13")[0] == 6
    for bad, date in ((sample.replace("18 Dec", "19 Dec"), "18"),
                      (sample.replace('field="date"', 'field="bad"', 1), "18"),
                      (sample.replace(">86<", "><"), "22")):
        with patch.object(cli, "fetch_page", return_value=bad):
            code, data = run("--round", "13")
            meta = data["meta"]
            assert code == 0 and meta["listed"] == 2 and meta["returned"] == meta["skipped"] == 1
            assert date + "-12-2026" in meta["skipped_rows"][0] and meta["skipped_rows"][0] in meta["warning"]
            assert "Historical" not in meta["warning"] and not data["results"][0]["date"].endswith(date)
            assert run("--opponent", "Example A" if date == "18" else "Example B")[0] == 6


if __name__ == "__main__":
    import cli
    from smoke_test import run
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text()
    check_filters(sample)
    check_partial(sample)
    # Restore the live list container omitted from the trimmed fixture.
    empty = (sample[:sample.index('<div class="schedule-collection-item">')]
             + '<div fs-list-load="more" fs-list-element="list" role="list" class="list rows-1em w-dyn-items"></div>'
             + sample[sample.index('<div class="w-pagination-wrapper">'):])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.SITE)):
        assert run("--round", "13")[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", cli.URL + "/")):
        assert run("--round", "13")[0] == 0
    with patch.object(cli, "fetch_page", return_value=empty):
        code, data = run("--round", "13")
        assert code == 0 and data["results"] == [] and data["meta"]["schedule_through"] is None
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--round", "13"]) == 0 and "No fixtures listed" in out.getvalue()
    for bad in (empty.replace("Season Schedule", "Season Schedule unavailable"), empty.replace("</div>", "Unable to load</div>", 1), empty + "<a rel='next'>",
                sample.replace("schedule-collection-item", "other")):
        with patch.object(cli, "fetch_page", return_value=bad):
            assert run("--round", "13")[0] == 6
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
