#!/usr/bin/env python3
"""Check dam levels without contacting Seqwater."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main(["levels", *args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.SOURCE_URL
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    page = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli, "MIN_DAMS", 2):
        clock.now.return_value = NOW
        data = invoke(page, 0, "--dam", "Baroon Pocket Dam")
        assert data["meta"]["total_dams"] == 2 and data["meta"]["paging_complete"]
        assert len(data["results"]) == 1 and data["results"][0]["percent_full"] == 106.2
        old = invoke(page.replace("6:50pm", "6:50am"), 0)
        assert [row["stale"] for row in old["results"]] == [True, False]
        alias = page.replace(">Atkinson</a>", ">Test (Lake Example)</a><span>Reduced supply</span>", 1)
        alias = alias.replace(">Atkinson</a>", ">Test (Lake Example)</a>")
        assert invoke(alias, 0, "--dam", "lake example")["results"][0]["notes"] == "Reduced supply"
        invoke(page, 2, "--dam", "Atlantis")
        invoke(page, 2, "--dam", "")
        invoke(page, 2, "--bad-option")
        for bad in ("", page.split("</table>")[0], page.replace("Current volume", "New column"),
                    page.replace("18, 590", "n/a"), page.replace("7:04pm", "7:04am"),
                    page.replace("23 December", "24 December"), page + '<a rel="next">',
                    page.replace("Atkinson", "Baroon Pocket"), page.rsplit("<div", 1)[0]):
            invoke(bad, 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
