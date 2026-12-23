#!/usr/bin/env python3
"""Exercise the branch CLI offline, including missing fields."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/chooser.html").read_text(encoding="utf-8")

    def run(query, code=0, reply=source):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(output):
            actual = cli.main([query, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"]) == 1
        assert data["meta"]["directory_count"] == 2 and data["meta"]["paging_complete"]
        assert data["meta"]["update_date"] is None and data["meta"]["warning"]
        return data["results"][0]

    store = run("test")
    assert store["name"] == "Tēst" and store["address"] == "1 Example Road, Testville 1234"
    assert store["phone"] == "00-000-0000" and store["service_note"] == "Click & Collect"
    assert store["hours_label"] == "Open today 7:00 am - 10:00 pm"
    assert store["catalogue_url"].endswith("/catalogues")
    other = run("5678")
    assert all(other[k] is None for k in ("phone", "service_note", "hours_label", "catalogue_url"))
    run("absent", 2)
    run(" ", 2)
    for old, new in (("StoreCard__Name", "Other"), ("StoreCard__Details", "Address"),
                     ("7:00", "77:00"), ("</html>", ""), ("test.store.", "other."),
                     ("</html>", '<a rel="next">Next</a></html>')):
        run("5678", 6, source.replace(old, new, 1))
    run("test", 6, "<html></html>")
    run("test", 4, cli.nzfetch.Blocked("challenge"))
    run("test", 5, cli.nzfetch.FetchError("timeout"))
    assert run("test", 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("branch_directory")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
