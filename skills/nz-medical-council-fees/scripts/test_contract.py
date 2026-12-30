#!/usr/bin/env python3
"""Exercise the Council tables offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DAY, SAMPLE, fixture


def invoke(code, args=(), body=SAMPLE, day=DAY, final=None):
    def fetch_page(url, **kwargs):
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", final or url

    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page):
        with patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.combine(day, datetime.min.time(), cli.NZ)
            assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    invoke(0, final=cli.URL.rstrip("/"))
    invoke(6, final=cli.URL + "archive/")
    fixture()
    assert invoke(0)["meta"]["total"] == 2
    data = invoke(0, ["--section", "training", "--item", "ACCREDITATION"])
    assert data["meta"]["returned"] == 1 and data["results"][0]["item"] == "- Sample tier"
    assert invoke(0, ["--item", "fee"])["results"][0]["gst_inclusive"] == "$23.00"
    uk = "Application for provisional general registration (United Kingdom General Registrants)"
    markup = uk.replace("(United", "(<span>United") + "</span>"
    body = SAMPLE.replace("Another fee", markup).replace("$23.00", "$619.38").replace("$20.00", "$538.59")
    row, = invoke(0, ["--item", uk], body)["results"]
    assert row["item"] == uk and (row["gst_inclusive"], row["gst_exclusive"]) == ("$619.38", "$538.59")
    assert cli.clean("a<br>b and c<br />d") == "a b and c d"
    for args in (["--item", " "], ["--item", "’"], ["--section", "unknown"], ["--item", "other", "--section", "else"],
                 ["--page", "2"]):
        invoke(2, args)
    note = "<p><strong>Notes:&nbsp;</strong>Fees are not refundable</p>"
    annotated = SAMPLE.replace("</table>", "</table>" + note)
    assert invoke(0, ["--item", "another"], annotated)["results"][0]["section_note"] == "Notes: Fees are not refundable"
    assert invoke(0)["results"][0]["section_note"] is None
    invoke(6, body=annotated.replace("Notes:", "Unavailable"))
    # Losing the only tier must not turn a group search into a confirmed miss.
    orphan = "\n".join(line for line in SAMPLE.splitlines() if "Sample tier" not in line)
    invoke(6, ["--item", "Accreditation"], orphan)
    invoke(6, body=SAMPLE.replace("</tbody>", "<td>Missing fee</td></tbody>"))
    invoke(6, body=SAMPLE.replace("<td>Another", '<td rowspan="2">Another'))
    invoke(6, body=SAMPLE.replace("<h2>Sample training:", "<h2><del>Sample training:</del>"))
    invoke(6, body=SAMPLE.replace("</html>", '<a href="?start=21">More</a></html>'))
    for old, new in (("$23.00", ""), ("$20.00", "TBC"), ("$20.00", "<del>$20.00</del>"),
                     ("Another fee</td>", "Another fee</td>per hour"),
                     ("$20.00", "�"), ("<td>$23.00</td>", "")):
        bad = SAMPLE.replace(old, new)
        result = invoke(0, body=bad)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2 and meta["returned"] == 1
        assert "Another fee" in meta["skipped"][0] and "Another fee" in meta["warning"]
        assert result["results"][0]["item"] == "- Sample tier"
        assert "Skipped 1" in invoke(6, ["--item", "another"], bad)["error"]["message"]
    bad = annotated.replace("$1,150.00", "")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime.combine(DAY, datetime.min.time(), cli.NZ)
        assert cli.main([]) == 0
    assert "Fees are not refundable" in out.getvalue() and "Skipped 1" in out.getvalue()
    for old, new in (("GST Inclusive", "GST Exclusive"),
                     ('id="example"', 'id="other"'), ("2026-sl", "2025-sl"), ("</td>", ""),
                     ("</html>", ""), ("<td>", '<td colspan="2">'), ("1 July", "2 July"),
                     ("Accreditation", "Unknown"), ("Sample training", "Other")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    invoke(6, body=SAMPLE.replace("</html>", '<a href="?page=2">More</a></html>'))
    invoke(6, body=SAMPLE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'))
    invoke(6, body="<template>" + SAMPLE.replace("</html>", "</template></html>"))
    invoke(6, body="")
    invoke(6, day=DAY.replace(year=2025))
    assert "Historical" in invoke(0, day=DAY.replace(year=2027, month=7, day=1))["meta"]["warning"]
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
