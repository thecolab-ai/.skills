#!/usr/bin/env python3
"""Offline public calendar tests."""
from contextlib import redirect_stdout
import io
import json
import zipfile
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture, fixture


def invoke(*args, raw=None, expected=0, years=("2027",), final=cli.URL):
    if raw is None:
        raw = fixture()
    reply = raw if isinstance(raw, Exception) else (raw, {}, final)
    with patch.object(cli, "YEARS", years), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("2027", "--term", "2")
    assert data["meta"]["paging_complete"] and data["meta"]["matched"] == 1
    assert data["meta"]["timezone"] == "Australia/Sydney"
    row, = data["results"]
    same = cli.URL.replace("ACT-public", "ACT%2Dpublic") + "#calendar"
    assert invoke("2027", "--term", "2", final=same)["results"] == [row]
    invoke("2027", final=cli.GUIDE, expected=6)
    invoke("2027", final=cli.URL + "?version=archived", expected=6)
    assert row["teachers_start_student_free"] == "2027-04-27"
    assert row["new_students_start"] == row["continuing_students_start"] == "2027-04-28"
    for args in ([], ["2031"], ["2027", "--term", "0"]):
        invoke(*args, expected=2)
    invoke("2027", years=cli.YEARS, expected=6)
    for replacement in ("Teachers start", "Unknown"):
        changed = json.loads(json.dumps(SAMPLE).replace("Teachers commence", replacement, 1))
        data = invoke("2027", "--term", "2", raw=fixture(changed))
        assert data["results"] == [row] and "2027" in str(data["warnings"])
        invoke("2027", "--term", "1", raw=fixture(changed), expected=6)
    now = cli.datetime.now(cli.timezone.utc)
    from datetime import timedelta
    for seconds, expected in ((45, 0), (600, 6)):
        stamp = (now + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
        invoke("2027", raw=fixture(dict(SAMPLE, modified=stamp)), expected=expected)
    for day in ("39 January", "28 January"):
        changed = json.loads(json.dumps(SAMPLE).replace("29 January", day))
        invoke("2027", "--term", "1", raw=fixture(changed), expected=6)
    for old, new in (("Friday 9 April", "Friday 30 April"), ("2025-", "2099-"), ("2026–30", "2025–29"), ("Friday", "Monday"),
                     ("Term 3", "Term 4"), ("student-free day", "student day")):
        changed = json.loads(json.dumps(SAMPLE, ensure_ascii=False).replace(old, new))
        invoke("2027", raw=fixture(changed), expected=6)
    for raw in (b"", b"not a docx", fixture()[:-100]):
        invoke("2027", raw=raw, expected=6)
    # A ZIP directory can survive damage to the compressed document stream.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"<document/>")
    damaged = bytearray(buf.getvalue())
    damaged[damaged.index(b"word/document.xml") + len(b"word/document.xml")] = 0xff
    invoke("2027", raw=damaged, expected=6)
    invoke("2027", raw=cli.nzfetch.Blocked("403"), expected=4)
    invoke("2027", raw=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("2027", raw=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
