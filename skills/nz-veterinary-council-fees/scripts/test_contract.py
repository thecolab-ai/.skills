#!/usr/bin/env python3
"""Exercise the Council tables offline."""
from datetime import datetime
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture


def invoke(code, args=(), body=SAMPLE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[body]), patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 1)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0)["meta"]["total"] == 4
    data = invoke(0, ["--section", "apc", "--item", "ANNUAL"])
    assert data["meta"]["returned"] == 2 and not data["meta"]["partial"]
    for args in (["--item", " "], ["--section", "unknown"], ["--item", "other"], ["--page", "2"]):
        invoke(2, args)
    for old, new in (("GST inclusive", "GST exclusive"), ('id="other-fees"', 'id="other"'),
                     ("</html>", ""), ("<td>", '<td colspan="2">'), ("31 March 2027", "31 March 2028"),
                     ("</body>", '<link rel="next"></body>'),
                     ("</html>", "<!--><a rel='next' href='/more'>Next</a>--></html>"),
                     ("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>'), ("<table>", "<table hidden>")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    try:
        cli.schedule(SAMPLE, datetime(2028, 4, 1).date())
    except ValueError:
        pass
    else:
        raise AssertionError("Stale schedule accepted")
    for value in ("TBC", "", "$1,20.00", "<s>$11</s>", '<span hidden>$11</span>', "�"):
        body = SAMPLE.replace("$11", value)
        part = invoke(0, body=body)
        assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 1
        assert "Example 1" in part["meta"]["skipped"][0] and len(part["results"]) == 3
        invoke(6, ["--section", "registration"], body)
    record = "<tr><td>Example 1</td><td>$11</td><td>$8.70</td></tr>"
    body = SAMPLE.replace(record, record + record.replace("Example 1", "Alternate").replace("$11", "$16"))
    commented = invoke(0, body=body.replace(record, "<!--" + record + "-->"))
    assert commented["meta"]["total"] == 4 and not commented["meta"]["partial"]
    assert commented["results"][1]["item"] == "Alternate"
    for hidden in ('aria-hidden="true"', "aria-hidden='true'", "aria-hidden=true"):
        doc = invoke(0, body=body.replace(record, record.replace("<tr>", f"<tr {hidden}>")))
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["results"] == commented["results"]
    invoke(6, body="")
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
