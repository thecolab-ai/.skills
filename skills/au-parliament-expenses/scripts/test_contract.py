#!/usr/bin/env python3
"""Test IPEA metadata and expenses offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(expected, body=SAMPLE, args=("2026q3", "--electorate", "sample"), failure=None, **changes):
    record = dict(url=cli.ROOT + "dataset/" + "a" * 36 + "/resource/" + "b" * 36 + "/download/2026q03_dataextract.csv",
                  size=len(body), last_modified="2026-12-03T00:42:17.066136", format="CSV", state="active",
                  name="1 July to 30 September 2026 expenses")
    record.update(changes)
    data = dict(success=True, result=dict(organization=dict(name="ipea"), resources=[record], state="active",
                                         license_title="Creative Commons Attribution 3.0 Australia"))
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", return_value=data), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure, return_value=(body, "", "")):
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def checks():
    check_fixture()
    result = invoke(0)
    outside = invoke(0, SAMPLE.replace(b"90.01", b"TBC"))
    assert outside["results"] == result["results"]
    assert outside["meta"]["partial"] and outside["meta"]["skipped_records"] == 1
    assert outside["meta"]["skipped_ids"] == ["00000000002609000005"]
    affected = invoke(0, SAMPLE.replace(b"279.48", b"TBC"))
    assert affected["meta"]["skipped_ids"] == ["00000000002609000004"]
    assert affected["meta"]["matched_records"] == 4
    assert affected["results"][0] == result["results"][0]
    assert affected["results"][1]["total_aud"] is None and not affected["results"][1]["by_category_aud"]
    for before, after in ((b"13.01", b"NaN"), (b"Employee Travel", b""), (b"Member A,", b",")):
        mixed = invoke(0, SAMPLE.replace(before, after, 1))
        assert mixed["results"][0]["total_aud"] is None and not mixed["results"][0]["by_category_aud"]
        assert mixed["results"][1] == result["results"][1]
    unassigned = invoke(0, SAMPLE.replace(b"EXAA", b"", 1))
    assert unassigned["meta"]["skipped_records"] == 1
    assert all(r["total_aud"] is None for r in unassigned["results"])
    assert invoke(0, format=".CSV")["results"] == result["results"]
    missing_role = invoke(0, SAMPLE.replace(b",Parliamentarian,", b",,", 1))
    unknown, = [r for r in missing_role["results"] if r["role"] == "Unknown"]
    assert unknown["total_aud"] == "13.01" and missing_role["meta"]["matched_records"] == 4
    assert cli.follows("00000000002509004089", "00000000002509004091")
    assert cli.follows("00000000002509004089", "00000000002509004090")
    assert not cli.follows("00000000002509004089", "00000000002509004092")
    assert not cli.follows("00000000002609004089", "00000000002609004091")
    assert result["meta"]["matched_records"] == 4 and result["meta"]["source_records"] == 5
    assert result["meta"]["latest_data"] == "2026-09-30" and result["meta"]["paging_complete"]
    rows = invoke(0, args=["2026Q3", "--surname", "EXAMPLE"])["results"]
    assert len(rows) == 2 and rows[1]["electorates"] == [None] and rows[1]["total_aud"] == "90.01"
    for args in (["2026Q3", "--electorate", "unknown"], ["2026Q3", "--surname", " "],
                 ["2022Q2", "--surname", "example"], ["2026Q5"], ["2026Q3", "--page", "2"]):
        invoke(2, args=args)
    for bad in (dict(size=len(SAMPLE) + 1), dict(name="repayments"), dict(url="https://example.org"),
                dict(format="PDF"), dict(last_modified="")):
        invoke(6, **bad)
    invoke(6, SAMPLE.splitlines()[0])
    invoke(6, SAMPLE[:-17], size=len(SAMPLE))
    for before, after in ((b"Amount", b"Total"), (b"2026Q03", b"2026Q02"), (b"09-30", b"09-29"),
                          (b"000002,", b"000001,"), (b",13.01", b"")):
        assert before in SAMPLE
        invoke(6, SAMPLE.replace(before, after, 1))
    invoke(4, failure=cli.nzfetch.Blocked("403"))
    invoke(5, failure=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, failure=limited)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("IPEA file, period, sequence, signed totals, filters and failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
