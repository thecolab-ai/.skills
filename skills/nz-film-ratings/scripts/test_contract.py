#!/usr/bin/env python3
"""Exercise the CLI against a trimmed Find a rating listing."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/search.html").read_text(encoding="utf-8")


def invoke(document, code, *args):
    with patch.object(cli.nzfetch, "fetch_text") as fetch, redirect_stdout(io.StringIO()) as output:
        if isinstance(document, Exception):
            fetch.side_effect = document
        else:
            fetch.return_value = document
        result = cli.main(["search", "GTA", *args, "--json"])
    data = json.loads(output.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["publisher"] == "Classification Office"
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(SAMPLE, 0)
    assert data["meta"]["total"] == 1 and data["meta"]["complete"]
    row, = data["results"]
    assert row["title"].endswith("Vice City") and row["label"] == "R18"
    assert row["content_note"] == "Violence" and row["details"]["Approved formats"] == "CD"
    assert row["issued_on"] == "2003-10-21"
    undated, = invoke(SAMPLE.replace("21 October 2003", ""), 0)["results"]
    assert undated["issued_on"] is None and undated["label"] == "R18"
    no_format, = invoke(SAMPLE.replace(">CD<", ">  <"), 0)["results"]
    assert no_format["details"]["Approved formats"] == "" and no_format["issued_on"] == "2003-10-21"
    invoke(SAMPLE.replace("Approved formats:", "Formats:"), 6)
    invoke(SAMPLE.replace("Labelling Body", ""), 6)


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    second = SAMPLE.replace("1 Results", "21 Results")
    data = invoke(second, 0, "--page", "2")
    assert not data["meta"]["complete"] and data["meta"]["next_page"] is None
    assert data["meta"]["source_url"].endswith("search=GTA&page=2")
    invoke(second, 6)
    invoke(SAMPLE, 2, "--page", "0")
    invoke(SAMPLE, 2, "--invalid")
    invoke(SAMPLE, 2, "--page", "2")
    invoke('<input name="search" value="GTA"><div data-listing=""></div></main>', 2)
    for old, new in (("GTA", "other"), ("1 Results", "2 Results"), ("</main>", ""),
                     ("Label issued on:", "Release:"), ("21 October", "32 October"),
                     ("#rating_R18", "#changed"), ("large mb-2", "warning")):
        invoke(SAMPLE.replace(old, new), 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"
    print("[PASS] fixture, paging, schema drift, invalid input and outages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
