#!/usr/bin/env python3
"""Exercise real My Licence summary rows offline and check live coverage."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli


def exercise_fixtures():
    lines = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    page = "\n".join(lines)

    def run(code=0, section="all", query=None, data=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli, "ZoneInfo", return_value=timezone.utc,
                             side_effect=ZoneInfoNotFoundError() if code == 3 else None), \
                patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            args = ["--json", section] + (["--search", query] if query is not None else [])
            assert cli.main(args) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    meta = run()["meta"]
    assert meta["total_parsed"] == meta["returned"] == 25 and meta["paging_complete"] and not meta["partial"], meta
    assert meta["latest_data"] == "2026-07-01" and "$20" in meta["notes"]["levy"]
    assert "Prescribed road" in meta["notes"]["trucks_and_buses"] and "Police" in meta["warning"]
    assert run(section="corporate")["results"][0]["expiation_fee_aud"] == 3600
    assert [r["expiation_fee_aud"] for r in run(query="MOBILE phone")["results"]] == [592, 606]
    missed = run(2, query="no match here")
    assert missed["meta"]["match"] == "no match" and "penalty applies is unknown" in missed["error"]["message"]
    assert run(query="fog light")["results"][0]["demerit_points"] is None
    assert run(query="lateral")["results"][0]["category"] is None
    assert run(query="Category 2")["results"][0]["court_imposed"]
    assert "under 16" in run(query="more than 1 person")["results"][0]["offence"]
    inline = page.replace("Using mobile phone", "Example with conditions<ul><li>one</li><li>two</li></ul>")
    assert run(query="Example with conditions one two", data=inline)["meta"]["returned"] == 1
    renamed = page.replace("more than 1 person", "more than one person")
    child, = run(query="more than one person", data=renamed)["results"]
    assert "passengers under 16" in child["offence"] and child["expiation_fee_aud"] == 547
    orphan = renamed.replace("passengers under 16", "passengers aged under 16")
    assert run(6, query="more than one person", data=orphan)["meta"]["match"] == "unknown"
    plate, = run(query="only one plate")["results"]
    assert "car" in plate["offence"] and "s75A" in plate["legislation"] and plate["demerit_points"] == "-"
    band = run(section="speeding")["results"][-1]
    assert "six months" in band["offence"] and band["road_train_fee_aud"] == 2098
    for target in ("by 10&nbsp;", "by 45&nbsp;", "Using mobile phone"):
        row = next(line for line in lines if target in line)
        for replacement in [row.replace("<tr>", "<tr hidden>"), row * 2, row.replace("<td ", "<td hidden ", 1)]:
            m = run(data=page.replace(row, replacement))["meta"]
            assert m["returned"] == 24 and m["partial"] and m["skipped_count"] == 1, m
    m = run(6, data=page.replace("606", "unknown"), query="44(1)")["meta"]
    assert m["match"] == "unknown" and "mobile phone" in m["skipped"][0]
    run(2, "unknown")
    run(2, query="")
    run(3)
    for bad in ("", page[:-8], page.replace("2026", "2024"), page.replace("2026", "2027"),
                page.replace("Demerit points", "Other"), page.replace("</tr>", "", 2),
                page.replace("Prescribed road", ""), page.replace("</html>", '<a rel="next">More</a></html>'),
                page.replace("</html>", '<a href="/two"><span>Next</span></a></html>')):
        run(6, data=bad)
    for value in ("$108", "1 July 2026", "fails to nominate", "Prescribed road", "** The penalty"):
        for tag in ("del", "span hidden"):
            run(6, data=page.replace(value, f"<{tag}>{value}</{tag.split()[0]}>"))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(section="all", search=None))
    except ZoneInfoNotFoundError:
        print("[SKIP] missing Australia/Adelaide time zone data")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert {r["section"] for r in data["results"]} == set(cli.HEADERS)
        print("[PASS] live", len(data["results"]), "entries", data["meta"]["latest_data"], data["meta"]["skipped"])
