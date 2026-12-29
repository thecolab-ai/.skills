#!/usr/bin/env python3
"""Offline ACT builder register checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill
from smoke_test import NOW, ROWS, VIEW, fixtures


def invoke(code, number="1972639", view=VIEW, rows=ROWS[-2:], count="2"):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_json",
            side_effect=[view, [{"total": count}], rows]) as remote:
        clock.now.return_value = NOW
        assert cli.main([number, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        query = parse_qs(urlsplit(remote.call_args.args[0]).query)
        assert query["$where"] == [f"occupation='Builder' and cola_licence_number='{number}'"]
        assert query["$select"] == [",".join(cli.FIELDS)]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    data = invoke(0)
    assert data["meta"]["total"] == 2 and data["results"][0]["class_condition"] is None
    assert data["results"][1]["description"] == "Class B"
    invoke(2, number="12'3")
    assert "Licence status unknown" in invoke(0, rows=[], count="0")["meta"]["warning"]
    invoke(6, count="0")
    # A renamed occupation makes every filtered count zero without anyone leaving the register.
    renamed = json.loads(json.dumps(VIEW).replace('"Builder"', '"Building Practitioner"'))
    invoke(6, view=renamed, rows=[], count="0")
    # So does the emptied register the portal can serve during a refresh.
    cleared = json.loads(json.dumps(VIEW))
    for column in cleared["columns"]:
        if column["fieldName"] == "occupation":
            column["cachedContents"] = {"non_null": "0", "null": "0", "count": "0", "cardinality": "0"}
    invoke(6, view=cleared, rows=[], count="0")
    unread = dict(VIEW, columns=[dict(c, cachedContents=None) for c in VIEW["columns"]])
    invoke(6, view=unread, rows=[], count="0")
    assert "days old" in invoke(0, view=dict(VIEW, rowsUpdatedAt=1797000000))["meta"]["warning"]
    for value in (1999999999, "date"):
        invoke(6, view=dict(VIEW, rowsUpdatedAt=value))
    invoke(6, view=dict(VIEW, columns=VIEW["columns"][:-1]))
    invoke(6, count="3")
    invoke(6, count="100", rows=ROWS[-1:] * 100)
    for change in (dict(occupation="Building Surveyor"), dict(cola_licence_number="1"),
                   dict(expiry_date="31/02/2025"), dict(licence_status="")):
        invoke(6, rows=[dict(ROWS[-1], **change)], count="1")
    # Socrata omits keys for null values, including expiry on surrendered licences.
    for key in cli.FIELDS:
        row = ROWS[-1].copy()
        del row[key]
        if key in ("expiry_date", "class_condition", "endorsement"):
            row["licence_status"] = "Surrendered"
            entry, = invoke(0, rows=[row], count="1")["results"]
            assert entry[key] is None and entry["licence_status"] == "Surrendered"
        else:
            invoke(6, rows=[row], count="1")
    invoke(4, view=cli.nzfetch.Blocked("blocked"))
    invoke(5, rows=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, rows=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["builder_filter", "expiry_and_status", "record_count", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
