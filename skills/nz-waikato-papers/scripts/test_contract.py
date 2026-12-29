#!/usr/bin/env python3
"""Offline paper identity, source agreement and network checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_paper():
    fixture()
    result = invoke(0, args=["compx201", "--year", "2027"])
    assert result["meta"]["complete"] and result["results"][0]["key_information"]["Points"] == "15"
    notes = result["results"][0]["additional_notes"]
    assert notes == ["Example lab requirement. HNU limited to example group A. "
                     "HWC limited to example group B. SEC limited to example group C."]
    invoke(6, BODY.replace("</section>", ""))
    invoke(6, BODY.replace("<section ", "<div "))
    no_box = BODY.split("<section ")[0] + "</html>"
    assert invoke(0, no_box)["results"][0]["additional_notes"] == []
    other = BODY.replace('<glossary-tooltip term="In-person"></glossary-tooltip>', "Unistart")
    assert invoke(0, other)["results"][0]["occurrences"][0]["delivery"] == "Unistart"
    for bad in ("", BODY[:-10], BODY.replace("</html>", '<a href="?p=2">Next</a></html>'), BODY.replace("2026-11-11", "2099-11-11"), BODY.replace("2027/", "2026/"),
                BODY.replace("2027-03-01", "2027-03-02"), BODY.replace("2027</span>", "2026</span>"),
                BODY.replace("27A (HAM)", "27A (TGA)", 1), BODY.replace("Hamilton", "Auckland", 1),
                BODY.replace("COMPX102", ""),
                BODY.replace("Points", "Credits"), BODY.replace("Delivery mode", "Delivery"),
                BODY.replace("CourseInstance", "Instance"), BODY.replace("2027-06-27", "2026-06-27")):
        invoke(6, bad)
    for args in (["COMPX201"], ["../other", "--year", "2027"], ["COMPX201", "--year", "27"]):
        invoke(2, args=args)
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert invoke(2, error=missing)["error"]["type"] == "invalid_input"
    invoke(6, error=cli.nzfetch.UnexpectedReply("Wrong content type"))
    throttled = cli.nzfetch.FetchError("HTTP 404 after 429")
    throttled.status = 404
    throttled.asked_to_wait = True
    invoke(5, error=throttled)
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_paper()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
