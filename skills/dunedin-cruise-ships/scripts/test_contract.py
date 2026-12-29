#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from smoke_test import SAMPLE, LINK, page

    header = SAMPLE.splitlines(True)[0]
    broken = SAMPLE.replace("08:15", "25:00")
    for sample, final in [(header, cli.URL), (broken, cli.URL), (SAMPLE, LINK), (SAMPLE, cli.URL + "/")]:
        replies = [(page(sample).encode(), "text/html", final), (sample.encode(), "text/csv", LINK)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            args = ["--vessel", "missing"] if sample == broken else []
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        if final == cli.URL + "/":
            assert code == 0 and data["results"]
        else:
            assert code == 6 and not data["results"]


def check_partial():
    import io
    from contextlib import redirect_stdout
    from smoke_test import cli, patch, SAMPLE, LINK, page, invoke

    for bad in (",Sea,Sea", ",Sea,Sea,CRUISE,extra", ",Sea,Sea,OTHER"):
        sample = SAMPLE.replace(",Sea,Sea,CRUISE", bad, 1)
        with patch.object(cli, "fetch_schedule", return_value=page(sample)) as fetch, patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/csv", LINK)):
            code, data = invoke()
            meta = data["meta"]
            assert code == 0 and meta["partial"] and meta["total"] == 3 and meta["returned"] == 2
            assert meta["skipped_count"] == 1 and "row 2 (Example One)" in meta["skipped"][0]
            assert meta["skipped"][0] in meta["note"]
            assert invoke("--move", "“Shīft”")[1]["results"] == data["results"][:1]
            assert invoke("--move", "arrival")[0] == 6
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([]) == 0
            assert "Agent ABC" in out.getvalue() and "Skipped 1" in out.getvalue()
            fetch.return_value = page(SAMPLE)
            assert invoke()[0] == 6


def check_conflicts():
    from smoke_test import cli, patch, SAMPLE, LINK, page, invoke

    conflict = SAMPLE.rstrip() + "\n" + SAMPLE.splitlines()[1].replace("First", "Other") + "\n"
    with patch.object(cli, "fetch_schedule", return_value=page(conflict)), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(conflict.encode(), "text/csv", LINK)):
        code, result = invoke()
        assert code == 0 and result["meta"]["skipped_count"] == 2
        assert result["meta"]["total"] == 4 and result["meta"]["returned"] == 2
        assert invoke("--move", "arrival")[0] == 6
        assert "row 2" in result["meta"]["note"] and "row 5" in result["meta"]["note"]


def check_paging():
    from smoke_test import cli, patch, SAMPLE, LINK, page, invoke

    paged = page(SAMPLE).replace("</html>", '<a href="?page=2">Next</a></html>')
    with patch.object(cli, "fetch_schedule", return_value=paged), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/csv", LINK)) as download:
        assert invoke()[0] == 6 and not download.called


if __name__ == "__main__":
    check_conflicts()
    check_paging()
    check_partial()
    check_empty()
    from smoke_test import cli, datetime, patch, NOW, SAMPLE, LINK, page, invoke
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_schedule", return_value=page(SAMPLE)), patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/csv", LINK)):
        clock.now.return_value = NOW + cli.timedelta(days=12)
        assert "Stale" in invoke()[1]["meta"]["note"]
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
