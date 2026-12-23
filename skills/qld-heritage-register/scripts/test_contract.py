#!/usr/bin/env python3
"""Offline register coverage and failure checks."""
import io
import json
from datetime import datetime
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, TODAY, XML, fixtures


def invoke(code, args=("--suburb", "kingaroy"), body=XML, page=PAGE):
    url, _ = cli.release(PAGE, TODAY)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(body, "", url)]):
        clock.now.return_value = datetime.combine(TODAY, datetime.min.time())
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    data = invoke(0)
    assert data["meta"]["coverage"] == "historical" and data["meta"]["paging_complete"]
    assert data["meta"]["total_matches"] == 1 and data["results"][0]["reference"] == "602764"
    row, = invoke(0, ["--number", "601637"])["results"]
    assert row["suburb"] is None and row["street_address"] is None
    for args in ([], ["--number", "123"], ["--name", ""], ["--suburb", "Unknown"],
                 ["--number", "600065", "--suburb", "Kingaroy"]):
        invoke(2, args)
    for bad in (b"", XML[:-30], XML.replace(b"600240", b"600065"), XML.replace(b"place_ref", b"other"),
                XML.replace(b"2010-10-08", b"2025-09-01"), XML.replace(b"heritage_places", b"other")):
        invoke(6, body=bad)
    for bad in ("", PAGE.replace("August 2025", "August 2027"), PAGE.replace(".xml", ".csv")):
        invoke(6, page=bad)
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["alternate_names", "historical_coverage", "missing_location", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
