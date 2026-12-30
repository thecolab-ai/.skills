#!/usr/bin/env python3
"""Offline award, paging and error checks."""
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
    with redirect_stdout(out), patch.object(cli, "read_source", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    result = invoke(0, args=[*ARGS, "--name", "clark"])
    assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
    assert result["meta"]["paging_complete"] and "latest_data" not in result["meta"]
    old = BODY.replace("15 April", "15 April 2012").replace("15 August", "15 August 2012")
    assert "past dates" in invoke(0, old)["results"][0]["warnings"][0]
    no_dates = BODY.replace("This scholarship is currently under review.", "See regulations.")
    assert "No application window" in invoke(0, no_dates)["results"][1]["warnings"][0]
    for odd in (old.replace("15 April", "31 April"), old.replace("15 April", "15 Other"),
                BODY.replace("Applications close:", "Close:", 1), BODY.replace("Round 2", "Second")):
        first, second = invoke(0, odd)["results"]
        assert first["warnings"] and second["review_notices"]
    closing = BODY.replace("This scholarship is currently under review.", "Applications close: 15 Feb 2012")
    row = invoke(0, closing)["results"][1]
    assert row["application_lines"] == ["Applications close: 15 Feb 2012"]
    assert any("past dates" in w for w in row["warnings"])
    for bad in ("", BODY[:-10],
                BODY.replace("Postgraduate", "Undergraduate"), BODY.replace("h3>", "h4>"),
                BODY.replace("<body>", '<body><a rel="next">')):
        invoke(6, bad)
    for args in (["other"], [*ARGS, "--name", "  "], [*ARGS, "--name", "absent"], [*ARGS, "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_context_and_partial():
    timing = ["Scholarship is offered every three years.", "Applications next open in 2027, for study commencing in 2028.",
              "There are two application rounds each year."]
    info = BODY.split('href="')[-1].split('"')[0]
    body = BODY.replace("<strong>Apply", " ".join(timing) + "<br /><strong>Apply")
    first, second = invoke(0, body)["results"]
    assert first["timing_notes"] == timing and second["information_url"] == info
    with patch.object(cli, "read_source", return_value=body), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0 and timing[1] in out.getvalue() and info in out.getvalue()
    assert invoke(0, body.replace(info, "https://other.invalid/apply"))["results"][1]["information_url"] is None
    for old, new in (("/JudithClark", "//other.invalid"), ("15 April", "\ufffd")):
        broken = BODY.replace(old, new)
        result = invoke(0, broken)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
        assert "Judith Clark" in meta["skipped"][0] and result["results"][0]["name"] == "Example & Sample"
        invoke(6, broken, [*ARGS, "--name", "clark"])
    duplicate = BODY.replace("</article>", "<h3>Example &amp; Sample</h3><p>Other dates</p></article>")
    assert invoke(0, duplicate)["meta"]["skipped_count"] == 2
    # Malformed links outside the heading must not discard a printed review.
    odd = BODY.replace("/login", "https://[bad")
    assert invoke(0, odd)["results"][1]["review_notices"] == second["review_notices"]
    only_timing = BODY.split("</h2>")[0] + "</h2><h3>Example</h3><p>" + timing[1] + "</p></article></html>"
    assert invoke(0, only_timing)["results"][0]["timing_notes"] == [timing[1]]
    for bad in ("&#xfffd;", "<del>15 April</del>"):
        result = invoke(0, BODY.replace("15 April", bad))
        assert result["meta"]["skipped_count"] == 1 and len(result["results"]) == 1
    invoke(6, BODY.replace("</html>", "<a rel=next href='/more'>More</a></html>"))


def check_empty_listing():
    empty = BODY.split("</h2>")[0] + "</h2></article>" + BODY.split("</article>")[1]
    invoke(6, empty.replace("</article>", "<h3>Maintenance</h3><p>Try later</p></article>"))
    assert invoke(0, empty)["results"] == []
    with patch.object(cli, "read_source", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0 and "No scholarships listed" in out.getvalue()
    for bad in (BODY.replace("h3>", "div>"), empty.replace("</article>", "unavailable</article>"),
                empty.replace("</html>", "<a rel='next'></a></html>")):
        invoke(6, bad)


def check_redirects():
    body = BODY.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.run(ARGS)
        return data.get("error", {}).get("code", 0)

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_context_and_partial()
    check_redirects()
    check_empty_listing()
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
