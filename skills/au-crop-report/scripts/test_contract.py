#!/usr/bin/env python3
"""Offline quarterly report checks."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, REPORT, SUBSET, TODAY, check_fixture
from contract_test import audit_skill


def invoke(code, *args, page=REPORT, index=INDEX):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    with patch.object(cli, "REQUIRED", SUBSET), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.combine(TODAY, datetime.min.time())
        data = invoke(0, "--region", "NSW", "--season", "summer", "--crop", "Cotton")
        assert data["meta"]["source_url"].endswith("/december-2026")
        assert data["meta"]["total_rows"] == 9 and data["meta"]["paging_complete"]
        assert [row["production_kt"] for row in data["results"]] == [418, 479]
        for args in (("--page", "2"), ("--region", "act"), ("--season", "other"),
                     ("--crop", "unknown"), ("--crop", "  "), ("--region", "nsw", "--crop", "wheat")):
            invoke(2, *args)
        for index in ("", INDEX * 2, INDEX.replace("2026", "2024"), INDEX.replace("2026", "2027"),
                      INDEX.replace('href="/', 'href="https://invalid.example/')):
            invoke(6, index=index)
        for page in ("", REPORT.split("</table>")[0], REPORT.replace("kt<", "tonnes<"),
                     REPORT.replace("Wheat", "Barley"), REPORT.replace("10,573", "1,23"),
                     REPORT.replace("2026-12-01", "2025-12-01"), REPORT.replace("–34.8", "n/a"),
                     REPORT.replace("Percent changes", "No changes"), REPORT + '<a rel="next">',
                     re.sub(r"<tr><td>Wheat.*?</tr>", "", REPORT)):
            invoke(6, page=page)
        captioned = REPORT.replace("\n", "").replace("<p><strong>", "\n<p><strong>").splitlines()
        captioned.pop(1)
        captioned[1] = re.sub(r"<p><strong>(.*?)</strong></p>(<table.*?>)", r"\2<caption>\1</caption>", captioned[1])
        assert len(invoke(0, page="\n".join(captioned))["results"]) == 4
        invoke(4, index=cli.nzfetch.Blocked("blocked"))
        invoke(5, page=cli.nzfetch.FetchError("timeout"))
        limited = invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
        assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
