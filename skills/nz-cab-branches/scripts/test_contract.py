#!/usr/bin/env python3
"""Offline checks for CAB directory and closure notices and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_json", return_value=json.loads(body), side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0, ["--search", "rāngiora"])
    assert result["meta"]["listed"] == 2 and result["meta"]["total"] == 1
    assert "REOPENING" in result["results"][0]["hours_notice"]
    assert result["meta"]["latest_data"] == "2026-12-17T14:13:05+13:00"
    with patch.object(cli, "PAGE", 1):
        assert invoke(0)["meta"]["next_page"] == 2
        end = invoke(0, ["--page", "2"])
        assert end["results"][0]["branch"] == "CAB North Canterbury" and end["meta"]["paging_complete"]
    for args in (["--page", "2"], ["--search", " "], ["--search", "missing"]):
        invoke(2, args)
    for old, new in (("OpeningHours", "Hours"), ("cab-thames", "cab-north-canterbury")):
        invoke(6, body=BODY.replace(old, new))
    for old, new in (("2026-01", "2099-01"), ("cab-thames", "../bad"),
                     ("Monday, Wednesday and Fridays 10am to 1pm", ""), ("CLOSING", "CLO\ufffdING")):
        body = BODY.replace(old, new)
        name = "CAB North Canterbury" if old == "CLOSING" else "CAB Thames"
        partial = invoke(0, body=body)
        assert partial["meta"]["skipped"] == [name] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["listed"] == 2 and partial["meta"]["total"] == 1
        assert partial["results"][0]["branch"] != name and name in partial["meta"]["notice"]
        assert invoke(6, ["--search", name], body)["meta"]["skipped"] == [name]
    assert invoke(0, body=BODY.replace("[", "[null,"))["meta"]["skipped"] == ["record 1"]
    invoke(6, body="[null]")
    invoke(6, body="[]")
    for final, status in ((cli.URL + "/", 0), (cli.URL + "?page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(BODY.encode(), "", final)):
            assert cli.run([]).get("error", {}).get("code", 0) == status
    invoke(6, body="{}")
    invoke(6, error=cli.nzfetch.UnexpectedReply("truncated"))
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_duplicate():
    entries = json.loads(BODY)
    entries[1].update(URLSegment=entries[0]["URLSegment"], OpeningHours="")
    invoke(6, body=json.dumps(entries))


def check_blank_post():
    entries = json.loads(BODY)
    entries[0]["MailingAddress"] = " \r\n"
    row, = invoke(0, ["--search", "Thames"], body=json.dumps(entries))["results"]
    assert row["mailing_address"] is None


def check_notice_search():
    entries = json.loads(BODY)
    entries[1]["OpeningHours"] += "Amberley–Library satellite on Fridays"
    entries[1]["MailingAddress"] = "PO Box 42\r\nRangiora"
    args = ["--search", "‘Āmberley Library’"]
    row, = invoke(0, args, json.dumps(entries))["results"]
    assert row["matched_fields"] == ["hours_notice"] and "CLOSING" in row["hours_notice"]
    assert "209 High Street" in row["address"] and row["mailing_address"] == "PO Box 42\nRangiora"
    assert invoke(0, ["--search", "Thames"])["results"][0]["mailing_address"] is None
    with patch.object(cli, "fetch_json", return_value=entries), redirect_stdout(io.StringIO()) as output:
        assert cli.main(args) == 0
    assert "notice only" in output.getvalue() and "Mailing address: PO Box 42" in output.getvalue()


if __name__ == "__main__":
    import cli
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    result = audit_skill(Path(__file__).resolve().parents[1])
    check_duplicate()
    check_blank_post()
    check_notice_search()
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
