#!/usr/bin/env python3
"""Check all six tables, exact amounts, notes, blanks and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def check(code=0, *args, page=PAGE):
    stream = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(stream):
        actual = cli.main([*args, "--json"])
    data = json.loads(stream.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert meta["latest_data"] == "2026-07-02" and meta["paging_complete"]
    assert meta["listed"] == 36 and meta["total"] == len(data["results"])
    assert "non-boundary" in meta["survey_notes"][0] and meta["gst_inclusive"]
    return data["results"]


def check_fixtures():
    rows = check()
    assert len(rows) == 36 and rows[0]["fees"] == {cli.MANUAL: "$52", cli.ONLINE: "$8"}
    assert rows[1]["fees"][cli.MANUAL] == "n/a"
    assert rows[8]["fees"] == {cli.MANUAL: "No fee", cli.AUTO: None}
    assert rows[16]["fees"][cli.ELECTRONIC] == "$254 per hour + expenses"
    assert rows[31]["fees"][cli.MANUAL] == "$67.50"
    assert len(check(0, "title search")) == 4
    assert check(0, "UNIT TITLES")[1]["fees"] == {cli.ELECTRONIC: "$1,130"}
    for args in (("absent",), (" ",), ("--page", "2")):
        check(2, *args)
    for old, new in (("GST inclusive", "GST exclusive"), ("Manual fees", "Fees"),
                     ("$67.50", "$67.501"), ("$138", ""), ("$8", "tbc"),
                     ("<tr>", ""), ("</html>", ""), ("</td>", ""), ("survey information' means", ""),
                     ("Thu 2 Jul", "Fri 3 Jul"), ("2026", "2099"), ("2026", "2006"),
                     ("</html>", '<a rel="next"></a></html>'),
                     ("</html>", "<a class='next' href='?start=9'>&gt;</a></html>")):
        assert old in PAGE
        check(6, page=PAGE.replace(old, new))
    assert "no response body" in check(5, page="")["message"]
    check(6, page=" \n")
    check(4, page=cli.nzfetch.Blocked("challenge"))
    check(5, page=cli.nzfetch.FetchError("unavailable"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("fees, date, notes and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
