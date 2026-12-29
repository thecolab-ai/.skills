#!/usr/bin/env python3
"""Verify the limited PDF reader, dated rate mapping and failure modes offline."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, ROW, fixture, obj
from contract_test import audit_skill


def sample():
    parts = [ROW]
    for grade, count in (("A", 2), ("B-C", 10), ("D", 6)):
        if grade != "A":
            parts.append(f"({grade} )Tj\n".encode())
        for step in range(2 if grade == "A" else 1, count+1):
            parts.append(f"({step} $24.00 $25.00 $26.00 )Tj\n".encode())
    return b"".join(parts)


def document(body, second=None):
    a = obj(52, f"({cli.CLAUSE})Tj".encode() + body + b"( Notes:)Tj")
    b = obj(153, f"({cli.SETTLEMENT})Tj".encode() + (body if second is None else second))
    return b"%PDF-1.6" + a + b + b"\n%%EOF"


def invoke(code, *args, data=None, failure=None, inspect=True):
    out = io.StringIO()
    pdf = data if data is not None else document(sample())
    expected = hashlib.sha256(pdf).hexdigest() if inspect else cli.EDITION
    with patch.object(cli, "EDITION", expected), patch.object(cli.nzfetch, "fetch_bytes",
            return_value=(pdf, "", cli.URL), side_effect=failure), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def checks():
    fixture()
    rows = invoke(0)["results"]
    assert len(rows) == 18 and rows[0]["hourly_nzd"]["2026-03-24"] == "$22.21"
    assert invoke(0, "--grade", "b-c", "--step", "10")["results"] == rows[11:12]
    assert invoke(0, "--grade", "D")["results"] == rows[-6:]
    for args in (["--grade", "C"], ["--step", "1"], ["--grade", "A", "--step", "3"], ["--page", "2"]):
        invoke(2, *args)
    invoke(6, inspect=False)
    invoke(6, data=b"")
    with patch.object(cli, "CLAUSE", cli.CLAUSE.replace("March 2026", "March 2025")):
        wrong_date = document(sample())
    invoke(6, data=wrong_date)
    invoke(6, data=document(sample())[:-40])
    invoke(6, data=document(sample(), sample().replace(b"24.00", b"42.00")))
    for old, new in ((b"$24.00", b""), (b"B-C", b"C"), (b"10 $", b"9 $"), (b"26.00", b"0.00")):
        invoke(6, data=document(sample().replace(old, new)))
    invoke(4, failure=cli.nzfetch.Blocked("403"))
    assert invoke(4, failure=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
