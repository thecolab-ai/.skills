#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

def check_empty():
    import cli
    import io
    import json
    from contextlib import redirect_stdout
    from unittest.mock import patch

    import re
    from smoke_test import FIXTURES

    sample = (FIXTURES / "visits.html").read_text()
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", sample, flags=re.S)
    empty = json.loads((FIXTURES / "empty-map.json").read_text())
    with patch.object(cli, "fetch_text", return_value=page):
        # The live probe includes an extra title filter. It cannot certify the whole schedule.
        with patch.object(cli, "fetch_json", return_value=empty):
            assert cli.run(["Brewarrina"])["error"]["code"] == 6
        empty["links"]["self"]["href"] = cli.COUNT
        for bad in ({"meta": {"count": 0}}, dict(empty, data=[{}]), dict(empty, errors=[]),
                    dict(empty, links=dict(empty["links"], next={})), dict(empty, meta={"count": False})):
            with patch.object(cli, "fetch_json", return_value=bad):
                assert cli.run(["Brewarrina"])["error"]["code"] == 6
    for bad in ("<!--" + page + "-->", page.replace("</table>", "</table>Service unavailable")):
        with patch.object(cli, "fetch_text", return_value=bad), patch.object(cli, "fetch_json", return_value=empty):
            assert cli.run(["Brewarrina"]).get("error", {}).get("code") == 6
    base, query = cli.COUNT.split("?")
    equivalent = base + "?" + "&".join(reversed(query.split("&")))
    for final, expected in ((equivalent, 0), (base, 6), (cli.COUNT + "&page%5Boffset%5D=1", 6)):
        replies = [(page.encode(), "text/html", cli.URL + "/"),
                   (json.dumps(empty).encode(), "application/vnd.api+json", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.run(["Brewarrina"]).get("error", {}).get("code", 0) == expected
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/other")):
        assert cli.run(["Brewarrina"])["error"]["code"] == 6
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_text", return_value=page), \
                patch.object(cli, "fetch_json", return_value=empty):
            assert cli.main(["Brewarrina"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No visits listed" in out.getvalue()


def check_visits():
    from contextlib import redirect_stdout, redirect_stderr
    from io import StringIO
    from smoke_test import FIXTURES, MAP, invoke
    from unittest.mock import patch
    import cli

    sample = (FIXTURES / "visits.html").read_text()
    with patch.object(cli, "fetch_text") as fetch, patch.object(cli, "fetch_json", return_value=MAP), \
            patch.object(cli, "datetime", wraps=cli.datetime) as now:
        now.now.return_value = cli.datetime(2027, 1, 1, tzinfo=cli.timezone.utc)
        fetch.return_value = sample.replace("Bellingen", "Lake Town - Hall").replace("Guyra", "St Albans")
        for term in ("Lake Town", "Lāke—Town – Hall"):
            rows = invoke(term)[1]["results"]
            assert len(rows) == 3 and rows[0]["town"] == "Lake Town - Hall"
        assert invoke("St. Albans")[1]["results"][0]["town"] == "St Albans"
        assert invoke("Lake")[0] == 2
        fetch.return_value = sample.replace("Bellingen", "Lake Town — Hall")
        assert len(invoke("Lake Town")[1]["results"]) == 3
        fetch.return_value = sample.replace("Wednesday 9 June", "Monday 9 June")
        code, doc = invoke("2454")
        assert code == 0 and len(doc["results"]) == 2
        meta = doc["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 7
        assert meta["skipped"][0]["town"] == "Bellingen" and "9 June" in meta["skipped"][0]["published"]
        assert invoke("unknown")[0] == 6
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
            assert cli.main(["2454"]) == 0
        assert "Skipped visits 1" in err.getvalue() and "Bellingen" in err.getvalue()
        fetch.return_value = sample.replace(">2537<", ">bad<")
        assert len(invoke("Tuross Head")[1]["results"]) == 1
        assert invoke("2537")[0] == 6
        for field in ("Venue", "2027 Dates"):
            fetch.return_value = sample.replace(f'data-label="{field}"', 'data-label="Other"', 1)
            assert invoke("Guyra")[1]["meta"]["skipped_count"] == 3
        # A damaged date cell can still contain several separate visits.
        fetch.return_value = sample.replace(' data-label="2027 Dates"', '', 1)
        code, doc = invoke("Guyra")
        assert code == 0 and doc["meta"]["skipped_count"] == 3
        assert "9 June" in doc["meta"]["skipped"][1]["published"]
        # Cells outside any row must not disappear from a supposedly complete table.
        fetch.return_value = sample.replace("</tbody>", "<td>Extra visit</td></tbody>")
        assert invoke("Guyra")[0] == 6
        fetch.return_value = sample.replace("Tuesday 11 May", "Monday 11 May")
        doc = invoke("2537")[1]
        assert doc["results"][0]["town_postcodes"] == ["2535", "2537"]
        assert "Multiple postcodes" in doc["meta"]["warning"]


if __name__ == "__main__":
    check_visits()
    check_empty()
    from smoke_test import FIXTURES, MAP, invoke
    from unittest.mock import patch
    import cli
    old = (FIXTURES / "visits.html").read_text().replace("2026", "2024")
    with patch.object(cli, "fetch_text", return_value=old), patch.object(
            cli, "fetch_json", return_value=MAP), patch.object(
            cli, "datetime", wraps=cli.datetime) as now:
        now.now.return_value = cli.datetime(2028, 1, 1, tzinfo=cli.timezone.utc)
        warning = invoke("Béllingen")[1]["meta"]["warning"]
        assert "180 days" in warning and "past visits" in warning
        assert invoke("25’37")[0] == 2
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
