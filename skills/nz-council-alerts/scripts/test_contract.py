#!/usr/bin/env python3
"""Check listing shape, local dates, search and paging without network calls."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/index.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0):
    out = io.StringIO()
    with patch.object(cli, "SIZE", 1), redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=[page]) as fetch:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert meta["source_url"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert "unknown" in meta["warning"] and meta["returned"] == len(data["results"]) == min(1, meta["indexed"])
        assert fetch.call_count == 1
    return data


def checks():
    first = run("grey")
    assert first["meta"]["indexed"] == first["meta"]["matched"] == first["meta"]["next_page"] == 2
    assert not first["meta"]["paging_complete"]
    second = run("grey", "--page", "2")
    assert second["meta"]["paging_complete"] and second["meta"]["next_page"] is None
    assert second["results"][0]["listed_at"] == "2022-07-07T12:05:00+12:00"
    assert run("central-otago", "--find", "Otaki")["results"][0]["title"].endswith("Ōtaki & South")
    data = run("masterton", "--find", "road", page=PAGE.replace(">Alerts<", ">Public Notices and Alerts<"))
    assert data["meta"]["latest_data"] == "2022-07-07"
    assert data["results"][0]["url"] == data["meta"]["source_url"] + "?item=id%3Adef"
    for args in (["other"], ["grey", "--find", " "], ["grey", "--find", "missing"],
                 ["grey", "--page", "0"], ["grey", "--page", "3"]):
        run(*args, code=2)
    for bad in ("", PAGE[:-10], PAGE.replace("abc", "def"), PAGE.replace("<ul>", '<ul class="pagination">'),
                PAGE.replace("<li>", "<div>", 1), PAGE.replace("Alerts", "News")):
        run("grey", page=bad, code=6)
    for partial in (PAGE.replace("12:05 pm", "12:05 am"), PAGE.replace("+13", "+12"),
                    PAGE.replace("abc", "//other"), PAGE.replace("Water", ""), PAGE.replace("Ō", "\ufffd"),
                    PAGE.replace("category", "changed", 1), PAGE.replace("<time ", "<other ", 1)):
        meta = run("grey", page=partial)["meta"]
        assert meta["indexed"] == 1 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["title"].startswith("Service Update")
        assert run("grey", "--find", "missing", page=partial, code=6)["meta"]["skipped"] == meta["skipped"]
    summary = PAGE.replace("</a>", "<p>Affected: Jack’s Rd – 1 &amp; 2</p></a>", 1)
    match = run("grey", "--find", "Jācks-Rd", page=summary)
    assert match["results"][0]["matched_fields"] == ["summary"]
    assert match["results"][0]["summary"] == "Affected: Jack’s Rd – 1 & 2"
    assert second["results"][0]["summary"] is None
    assert run("“Central–Ōtago”")["meta"]["publisher"] == "Central Otago District Council"
    broken = summary.replace("</p>", "")
    assert run("grey", page=broken)["meta"]["skipped_count"] == 1
    with patch.object(cli, "fetch_text", return_value=summary.replace("12:05 pm", "12:05 am")), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(["grey", "--find", "Jacks"]) == 0
    assert "Matched summary" in out.getvalue() and "Jack’s Rd" in out.getvalue()
    assert "Skipped 1" in err.getvalue() and "North" in err.getvalue()
    outages = PAGE.replace("Service Update | Ōtaki", "UNPLANNED Water Shutdown").replace(
        "Service Update | North", "Planned Water Shutdown")
    planned = run("grey", "--find", "planned water", page=outages)
    assert planned["meta"]["matched"] == 1 and planned["results"][0]["title"].startswith("Planned")
    assert run("grey", "--find", "unplanned", page=outages)["meta"]["matched"] == 1
    sunday = outages.replace(">Planned", ">Sun | Planned")
    assert run("grey", "--find", "planned water", page=sunday)["meta"]["matched"] == 1
    split = PAGE.replace('</a>', '</a><a href="/elsewhere"><p>Wrong summary</p></a>', 1)
    assert run("grey", page=split)["meta"]["skipped_count"] == 1
    run("grey", "--find", "wrong summary", page=split, code=6)
    run("grey", page=cli.nzfetch.Blocked("405"), code=4)
    refused = cli.nzfetch.UnexpectedReply("HTTP 405")
    refused.status = 405
    run("grey", page=refused, code=4)
    run("grey", page=PAGE.replace("</html>", "<link rel=next href='?page=2'></html>"), code=6)
    run("grey", page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run("grey", page=limited, code=4)["error"]["retry_after"] == "20"


def check_empty_listing():
    empty = PAGE.split("<li>")[0] + "</ul></article></html>"
    assert run("grey", page=empty)["results"] == []
    run("grey", "--page", "2", page=empty, code=2)
    run("grey", page=empty.replace("</html>", "<a rel='next'></a></html>"), code=6)
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["grey"]) == 0 and "No alerts listed" in out.getvalue()
    run("grey", page=empty.replace("</ul>", "unavailable</ul>"), code=6)
    run("grey", page=PAGE.replace("<li>", "<other>"), code=6)


def check_redirects():
    url = cli.SITES["grey"][1]
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "/")):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "?item=id%3Aabc")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    import cli
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
