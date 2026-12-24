#!/usr/bin/env python3
"""Test station and ferry details and unassigned paragraphs."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    check(None, 2, "--mode", "car")
    check(None, 2, " ")
    check(page, 2, "unlisted")
    check(page, 2, "Rata", "--mode", "bus")
    data = check(page, 0)
    meta = data["meta"]
    assert meta["listed"] == meta["total"] == 5 and meta["paging_complete"]
    assert meta["latest_data"] is None and "stale" in meta["warning"]
    assert meta["currency"] == "NZD" and meta["timezone"] == "Pacific/Auckland"
    train = check(page, 0, "Rata", "--mode", "train")
    assert train["meta"]["unassigned_train_notices"] == ["Example construction notice"]
    assert train["results"][0]["details"] == ["Includes 2 accessible parks.", "Opening hours",
                                              "Weekdays 6am to 9pm", "Saturday 5am to 1am"]
    assert data["results"][2]["details"] == ["35 car parks."]
    ferry = check(page, 0, "HARBOUR")
    assert not ferry["meta"]["unassigned_train_notices"]
    assert ferry["results"][0]["site"] == "Example marina"
    assert ferry["results"][0]["details"][-2:] == ["10 free car parks", "40 paid car parks."]
    assert check(page, 0, "--mode", "bus")["results"][0]["details"][-1].endswith("except public holidays.")
    for a, b in (("#west", "#north"), ("$3", ""), ("public holidays", "unknown"), ("<li>", "<p>"),
                 ("35 car parks.", ""), ("Train park and ride", "Cancelled"), ("<h4>", "<h3>"),
                 ("Other parking options", ""), ("</body>", '<a rel="next">Next</a></body>')):
        assert a in page
        check(page.replace(a, b, 1), 6)
    for bad in ("", page + page, page[:-10]):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"
if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["station scope","hours","ferry anchors","exceptions","blocked"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
