#!/usr/bin/env python3
"""Check the read-only CLI with an offline episode sample."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, fixture, page
from contract_test import audit_skill


def invoke(code=0, slug="example", content=None, error=None, now=NOW):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=page(SAMPLE) if content is None else content, side_effect=error):
        clock.now.return_value = now
        assert cli.main([slug, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def checks():
    fixture()
    assert invoke()["meta"]["paging_complete"]
    for slug in ("", "A Title", "../example", "exam/ple", "x?y"):
        invoke(2, slug)
    invoke(6, "other")
    body = page(SAMPLE)
    for bad in ("", body[:-8], body.replace('"offset": 0', '"offset": 2'), body.replace('"total": 2', '"total": 3'),
                body.replace("publishedDate", "oldDate"), body.replace("webDistributionRestricted", "unknown"),
                body.replace('"audioepisode"', '"article"')):
        invoke(6, content=bad)
    for old, new in (("2026-12-23", "2099-12-23"), ("+00:00", ""), ("904", "-15"), ("Sample one", "�"),
                     ("el-ni%C3%B1o", ".."), ("cardId", "badId"), ("audioepisode/101", "audioepisode/102")):
        m = invoke(content=body.replace(old, new, 1))["meta"]
        assert m["returned"] == m["skipped_count"] == 1 and m["partial"] and m["skipped"]
    for bad in ("2026-07-14T20:45:00+10:75", "2026-07-14X20:45:00+10:30",
                "2026-07-14T20:45:00-14:01", "2026-07-14T20:45:00+25:00"):
        doc = invoke(content=body.replace("2026-12-23T15:00:00+00:00", bad))
        assert doc["meta"]["skipped"] == ["Unverified episode at position 1"]
        assert doc["meta"]["returned"] == 1
    shifted = invoke(content=body.replace("+00:00", "+10:30", 1))
    assert shifted["results"][0]["published_utc"] == "2026-12-23T04:30:00Z"
    data = deepcopy(SAMPLE)
    block = data["programCollectionPrepared"]
    block["items"].append(block["items"][0])
    block["pagination"].update(total=20, size=3)
    m = invoke(content=page(data))["meta"]
    assert m["partial"] and not m["paging_complete"] and m["skipped_count"] == 2 and m["returned"] == 1
    stale = invoke(now=NOW + cli.timedelta(days=100))["meta"]
    assert stale["newest_over_90_days"] and stale["partial"]
    missing = cli.nzfetch.UnexpectedReply("404")
    missing.status = 404
    invoke(2, error=missing)
    invoke(4, error=cli.nzfetch.Blocked("403"))
    assert invoke(4, error=cli.nzfetch.RateLimited("429", retry_after="9"))["error"]["retry_after"] == "9"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
