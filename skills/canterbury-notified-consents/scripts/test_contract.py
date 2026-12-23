#!/usr/bin/env python3
"""Exercise all four stages, source notices and listing integrity offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/index.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 3 and "date unknown" in meta["note"]
    assert [g["stage"] for g in data["results"]] == list(cli.STAGES)
    notice, = run("--stage", "open")["results"]
    assert notice["notice"] == cli.NONE_OPEN and not notice["applications"]
    item = '<ul><li><a href="' + cli.URL + '/test-air">Air permit</a></li></ul>'
    active = PAGE.replace("<p><strong>" + cli.NONE_OPEN + "</strong></p>", item)
    assert run("--stage", "open", page=active)["results"][0]["applications"][0]["listing"] == "Air permit"
    assert run("--find", "COUNCIL")["meta"]["matched"] == 2
    hearing, = run("--find", "water & drainage")["results"]
    assert hearing["stage"] == "hearings" and hearing["applications"][0]["url"] == cli.URL + "/test-water"
    assert data["results"][-1]["applications"][0]["listing"].startswith("Appealed: Sample")
    for args in (["--stage", "missing"], ["--find", "missing"], ["--find", " "], ["--page", "2"]):
        run(*args, code=2)
    for page in ("", PAGE[:-10], PAGE.replace("Notified decisions", "Changed"), PAGE.replace(cli.NONE_OPEN, ""),
                 PAGE.replace("test-water", "test-land"), PAGE.replace("/test-land", "/test-land?extra=1"),
                 PAGE.replace("www.ecan.govt.nz", "example.org"), PAGE.replace("</li>", "", 1),
                 PAGE.replace(cli.NONE_OPEN, item + cli.NONE_OPEN), PAGE + '<a rel="next">', PAGE + PAGE):
        run("--stage", "hearings", page=page, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
