#!/usr/bin/env python3
"""Exercise branch reads and failures offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import INDEX, PAGE, ROOT, fixture
from contract_test import audit_skill


def check(args, replies, code=0):
    with patch.object(cli, "fetch", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.ROOT)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def scenarios():
    fixture()
    args = ["--store", "Test Place"]
    assert check(["--state", "vic"], [INDEX])["meta"]["total"] == 1
    result = check(args, [INDEX, PAGE])
    assert result["meta"]["paging_complete"] and result["meta"]["partial"]
    assert result["meta"]["latest_data"] == "2026-11-26"
    assert result["results"][0]["address"].endswith("VIC 3000 Australia")
    ordinary = PAGE.split('<div class="card-footer')[0] + "</html>"
    assert check(["--store", "A000"], [INDEX, ordinary])["results"][0]["special_hours"] is None
    check(["--state", "NZ"], [], 2)
    check(["--store", "unknown"], [INDEX], 2)
    check(args + ["--page", "2"], [], 2)
    for xml in ["", INDEX[:-12], INDEX.replace("2026", "2099"), INDEX.replace("urlset", "sitemapindex"),
                INDEX.replace("victoria", "unknown"), INDEX.replace("test-place", "..")]:
        check(args, [xml], 6)
    for key in ["</html>", "Mon", "Standard Opening Hours", "Special Opening Hours",
                "a000", "store-service-link-desc", "Closed", "Friday, January 1", "Telephone"]:
        check(args, [INDEX, PAGE.replace(key, "")], 6)
    check(args, [cli.nzfetch.Blocked("403")], 4)
    check(args, [INDEX, cli.nzfetch.FetchError("timeout")], 5)
    limit = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert check(args, [limit], 4)["error"]["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        report["checks"].append("state, store, standard and special hours, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
