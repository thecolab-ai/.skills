#!/usr/bin/env python3
"""Offline Gazette, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, DETAIL, FILES, REF, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "read_source", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    result = invoke(0)
    assert result["meta"]["page"] == 2 and result["meta"]["paging_complete"]
    assert result["results"][0]["reference"] == "1ABCDE"
    assert invoke(0, DETAIL, REF)["results"][0]["deadline_passed"]
    for ref in ("1ABCD_", "1A-CDf"):
        assert invoke(0, BODY.replace("1ABCDE", ref))["results"][0]["reference"] == ref
        detail = invoke(0, DETAIL.replace("1ABCDE", ref), ["--reference", ref])
        assert detail["results"][0]["url"] == cli.URL + "/" + ref
        invoke(2, args=["--keywords", ref])
    invoke(2, args=["--reference", "1AB/CD"])
    for text in ("Example teacher", "Example School"):
        spaced = DETAIL.replace(text, text.replace(" ", "  "), 1)
        assert invoke(0, spaced, REF)["results"] == invoke(0, DETAIL, REF)["results"]
        invoke(6, DETAIL.replace(text, "Other", 1), REF)
    second = BODY[BODY.index("<li>"):BODY.index("</ol>")].replace("1ABCDE", "1ABCDF")
    for broken in (second.replace("Suitable", "Unknown"), second.replace("_listed", "_added"),
                   second.replace("Example teacher", "bad�title"), second.replace("School", "&#xfffd;")):
        two = BODY.replace("21 vacancies", "22 vacancies").replace("</ol>", broken + "</ol>")
        partial = invoke(0, two)
        assert partial["results"] == result["results"]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "1ABCDF" in partial["meta"]["skipped"][0]
    for bad in ("", BODY[:-10], BODY.replace("21 vacancies", "22 vacancies"),
                BODY.replace("Page 2", "Page 1"), BODY.replace("beginning=1", "beginning=0"),
                BODY.replace("Suitable", "Unknown"), BODY.replace("_listed", "_added"),
                BODY.replace("/1ABCDE", "/1ABCDF")):
        invoke(6, bad)
    for old, new in (("3pm", "4pm"), ("1ABCDE", "1ABCDF"), ("JobPosting", "Other"),
                     ("2025-12", "2099-12"), ("2026-01", "2024-01"), ("validThrough", "until")):
        invoke(6, DETAIL.replace(old, new), REF)
    invoke(6, DETAIL.replace("School", "Sch�ol"), REF)
    for args in (["--reference", "../"], [*REF, "--page", "1"], ["--region", "other"],
                 ["--page", "0"], ["--keywords", "  "]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_filters():
    args = ["--region", "Waikato", "--sector", "Primary", "--hours", "part–time",
            "--position", "permanent", "--beginning", "--remote", "--page", "2"]
    filters = "region=waikato&amp;sector=primary&amp;position=part-time,permanent&amp;beginning=1&amp;remote=1"
    body = BODY.replace("region=waikato&amp;beginning=1", filters).replace("Full-time", "Part-time (0.8 FTTE)")
    data = invoke(0, body, args)
    assert "position=part-time%2Cpermanent" in data["meta"]["source_url"]
    assert "0.8 FTTE" in data["results"][0]["labels"][0]
    for old, new in (("primary", "secondary"), ("&amp;remote=1", ""), ("Part-time", "Full-time"),
                     ("Permanent", "Contract"), ("Remote / online", "Other")):
        invoke(6, body.replace(old, new), args)
    ltr = body.replace("permanent", "long-term-relieving").replace("Permanent", "Long-term relieving (LTR)")
    invoke(0, ltr, [a.replace("permanent", "long term relieving") for a in args])
    for invalid in (["--hours", "morning"], ["--sector", "unknown"], ["--position", "teaching"],
                    [*REF, "--remote"]):
        invoke(2, args=invalid)
    query = "Boys’ College – Ma\u0304ori"
    echoed = BODY.replace('value="region', 'value="q=Boys&#x27;%20College%20-%20M%C4%81ori&amp;region')
    url = invoke(0, echoed, ["--keywords", query, *ARGS])["meta"]["source_url"]
    assert "q=Boys%27+College+-+M%C4%81ori" in url
    invoke(6, BODY, ["--keywords", query, *ARGS])


def check_empty():
    empty = (FILES / "empty.html").read_text()
    args = ["--keywords", "zzqxwkplm", *ARGS[:-2]]
    result = invoke(0, empty, args)
    assert result["results"] == [] and result["meta"]["total"] == 0
    with patch.object(cli, "read_source", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0 and "No vacancies listed" in out.getvalue()
    invoke(2, empty, [*args, "--page", "2"])
    invoke(6, empty.replace(" in Waikato", ""), args)
    filtered = empty.replace("q=zzqxwkplm", "sector=tertiary&amp;position=part-time")
    filtered = filtered.replace("“zzqxwkplm”", "these filters")
    options = ["--sector", "tertiary", "--hours", "part time", *ARGS[:-2]]
    assert invoke(0, filtered, options)["meta"]["total"] == 0
    invoke(6, filtered.replace("these filters", "“different keyword”"), options)
    invoke(6, empty.replace("match “", "match something else or “"), args)
    invoke(6, filtered.replace("sector=tertiary&amp;", ""), options)
    # The Gazette suggests the first word of a multiword search in a spelling tip.
    term = "unavailable zzqxwkplm"
    tip = '<li>Check the spelling, or use fewer words, such as “unavailable”.</li>'
    echoed = empty.replace("q=zzqxwkplm", "q=unavailable%20zzqxwkplm").replace("“zzqxwkplm”", f"“{term}”")
    echoed = echoed.replace("</h3>", "</h3>" + tip)
    invoke(0, echoed, ["--keywords", term, *ARGS[:-2]])
    invoke(6, echoed.replace(tip, "Service unavailable"), ["--keywords", term, *ARGS[:-2]])
    for bad in (empty.replace("0 vacancies", "1 vacancy"), empty.replace("<h3 ", "Unavailable<h3 "),
                empty.replace("<h3 ", "<script><h3 ").replace("</h3>", "</h3></script>"),
                empty.replace("</html>", "<a rel='next'></a></html>"), empty.replace("waikato", "other"),
                empty.replace("“zzqxwkplm”", "“other”"), empty.replace("in Waikato", "in Taranaki"),
                empty.replace("in Waikato", "in Waikato – service unavailable")):
        invoke(6, bad, args)


def check_redirects():
    body = (FILES / "empty.html").read_bytes()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.run(["--keywords", "zzqxwkplm", *ARGS[:-2]])
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url.split("&")[0]) == 6
    assert read(lambda url: url, b"") == 6
    assert read(lambda url: url.replace("&beginning=1", "")) == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_filters()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
