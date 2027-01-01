#!/usr/bin/env python3
"""Check exact lookup, public rendering and withheld fields offline."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/register.html").read_text(encoding="utf-8")
NAME = ["--surname", "sAmPle"]
NUMBER = ["--number", "00-00002"]


def check(args, doc=PAGE, code=0, final=cli.URL):
    stream = io.StringIO()
    reply = (doc.encode(), "text/html", final) if isinstance(doc, str) else doc
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(stream):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    out = check(NAME, PAGE + "<!-- cache -->")
    assert check(["--surname", "Sá’mple"])["results"] == out["results"]
    m = out["meta"]
    assert m["total"] == m["returned"] == 2 and m["paging_complete"]
    assert m["latest_data"] == "2012-07-09" and m["register_updated"] is None
    a, b = out["results"]
    assert a["practising_status"] == "Registered, not practising" and a["region"] is None
    assert b["practising_status"] == "Registered, current certificate" and b["conditions"] == []
    assert b["scopes"] == ["Podiatrist", "Podiatric Surgeon"]
    assert check(NUMBER)["results"] == [b]
    assert check(["--number", " 00 – 00002 "])["results"] == [b]
    assert a["qualifications"] is None and b["qualifications"] == "Example degree & diploma, 2008"
    changed = PAGE.replace('"Scope2Conditions": ""', '"Scope2Conditions": "Example condition"')
    changed = changed.replace('"Surname"', '"CertExpiryDate":"PRIVATE","WorkPhone":"PRIVATE","Surname"')
    out = check(NUMBER, changed)
    assert out["results"][0]["conditions"] == [{"scope": "Podiatric Surgeon", "text": "Example condition"}]
    assert "PRIVATE" not in str(out)


def partial():
    broken = PAGE.replace("2012", "2999")
    for doc, label in ((broken, "row 2 (00-00002)"),
                       (PAGE.replace("00-00002", "PRIVATE"), "row 2"),
                       (PAGE.replace("data: [", "data: [null,"), "row 1"),
                       (PAGE.replace('"PractisingStatus":', '"PractisingStatus": "Conflict", "PractisingStatus":', 1),
                        "row 1")):
        out = check(NAME, doc)
        meta = out["meta"]
        assert meta["skipped"] == [label] and meta["skipped_count"] == 1
        assert meta["total"] == len(out["results"]) + 1 and "PRIVATE" not in str(out)
        check(["--surname", "Missing"], doc, 6)
    assert check(NAME, broken)["meta"]["latest_data"] == "2011-07-09"
    assert check(NUMBER, broken, 6)["meta"]["skipped"] == ["row 2 (00-00002)"]
    stdout, stderr = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.URL)), \
            redirect_stdout(stdout), redirect_stderr(stderr):
        assert cli.main(NAME) == 0
    assert "Qualifications unknown" in stdout.getvalue()
    assert "Skipped 1" in stderr.getvalue() and "00-00002" in stderr.getvalue()


def compatibility():
    # The previous table fixture had neither qualifications nor their renderer.
    legacy = re.sub(r'"Qualifications": ".*?", "Location"', '"Location"', PAGE)
    legacy = re.sub(r"\{ 'data': 'Qualifications'.*?\}\},\n", "", legacy, flags=re.S)
    expected = [dict(row, qualifications=None) for row in check(NAME)["results"]]
    assert check(["--surname", "Sāmple"], legacy)["results"] == expected
    missing = PAGE.replace('"Qualifications": ""', '"Qualifications": null')
    assert check(NAME, missing)["results"] == check(NAME)["results"]
    check(NAME, PAGE.replace("row.Qualifications", "row.QualificationsPrivate"), 6)
    check(NAME, PAGE.replace("row.Qualifications;", "row.Qualifications ? 'Hidden' : '';"), 6)


def ambiguous_numbers():
    for doc in (PAGE.replace("00-00001", "00&#45;00002"),
                PAGE.replace('"FirstName":', '"RegistrationNo": "00-00002", "FirstName":', 1),
                PAGE.replace("00-00001", "00-00002").replace('"Surname":', '"Surname":"X","Surname":', 1)):
        assert check(NUMBER, doc, 6)["meta"]["skipped_count"] == 2
    encoded = PAGE.replace("00-00002", "00&#45;00002")
    assert check(NUMBER, encoded)["results"] == check(NUMBER)["results"]


def hostile():
    empty = PAGE.split("data: [")[0] + "data: [],\nbAutoWidth:" + PAGE.split("bAutoWidth:")[1]
    check(NAME, empty, 6)
    check(NAME, code=6, final=cli.URL + "maintenance")
    check(NAME, final=cli.URL.rstrip("/"))
    check(NAME, empty.replace("</table>", "<td>Unavailable</td></table>"), 6)
    check(NAME, PAGE + "<a rel='next'>", 6)
    check(NAME, PAGE + '<a href="?page=2" rel="nofollow next">Next</a>', 6)
    check(NAME, PAGE + '<a href="detail" rel="external next-item">Detail</a>')
    for args in (["--surname", " "], ["--surname", "Sam"], ["--number", "2"],
                 ["--number", "00-00009"], [*NAME, *NUMBER], []):
        check(args, code=2)
    for doc in ("", PAGE[:-10], PAGE.replace("Practising Status", "Licence"),
                PAGE.replace("row.Qualifications", "row.Hidden"), PAGE.replace("00-00001", "00-00002"),
                PAGE.replace("Registered, not practising", "Changed"),
                PAGE.replace("Scope3Conditions", "Scope4Conditions"),
                PAGE.replace('"Scope3Conditions": ""', '"Scope3Conditions": "Unattached"')):
        check(NAME, doc, 6)
    check(NUMBER, cli.nzfetch.Blocked("403"), 4)
    check(NUMBER, cli.nzfetch.FetchError("timeout"), 5)
    limited = check(NUMBER, cli.nzfetch.RateLimited("429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    partial()
    compatibility()
    ambiguous_numbers()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
