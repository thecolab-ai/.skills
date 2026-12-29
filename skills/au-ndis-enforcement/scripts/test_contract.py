#!/usr/bin/env python3
"""Offline NDIS Commission action heading and page checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
ROW = P["row"]
PAGE = P["start"] + P["summary"] + ROW * 2 + P["end"]
QUERY = ["--name", "Care"]


def run(page, args=QUERY):
    with patch.object(cli, "datetime", wraps=datetime) as now, patch.object(
            cli, "fetch_text", side_effect=[page]) as fetch:
        now.now.return_value = datetime(2026, 12, 24)
        data = cli.run([*args, "--json"])
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.ndiscommission.gov.au"}
        return data


def fixtures():
    for inert in (f"<template>{ROW}</template>", f"<!--{ROW}-->", f"<script>{ROW}</script>",
                  f"<section hidden>{ROW}</section>"):
        assert run(P["start"] + P["summary"] + ROW + inert + P["end"])["error"]["code"] == 6
    by_abn = PAGE.replace('value="Care"', 'value="00000000000"')
    data = run(by_abn, ["--abn", "00 000 000 000"])
    a, b = data["results"]
    assert a["published_name"] == "Example Care & Support" and a["abn"] == "00000000000"
    assert a["action_heading"] == "No longer in force: Compliance notice - from 5pm 25 Jan 2019"
    assert b["action_heading"] == a["action_heading"] and b["position"] == 2
    assert data["meta"]["latest_data"] == "2026-12-22"
    assert run(by_abn.replace(">00000000000<", ">00000000001<"), ["--abn", "00000000000"])["error"]["code"] == 6
    print("[PASS] fixture repeated actions and exact ABN")

    second = ROW.replace('<h4 class="provider__abn--number">00000000000</h4>', "")
    second = second.replace("25 Jan 2019", "25 Jan 2019 - to 5pm 1 Mar 2020")
    a, b = run(PAGE.replace(ROW * 2, ROW + second))["results"]
    assert a["abn"] and b["abn"] is None and b["action_heading"].endswith("1 Mar 2020")
    print("[PASS] fixture absent ABN and different end date")

    first = PAGE.replace("1-2 of 2", "1-10 of 1,002").replace(ROW * 2, ROW * 10 + P["next"])
    last = PAGE.replace("1-2 of 2", "1,001-1,002 of 1,002")
    meta = run(first)["meta"]
    assert meta["next_page"] == 2 and not meta["paging_finished"] and meta["total"] == 1002
    data = run(last, QUERY + ["--page", "101"])
    assert data["meta"]["paging_finished"] and data["results"][0]["position"] == 1001
    assert data["meta"]["source_url"].endswith("prov=Care&page=100")
    for bad in [last, first.replace(ROW, "", 1), first.replace(P["next"], ""), first.replace("page=1", "page=2"),
                first.replace("?prov=", "/other?prov="), first.replace("title=Care", "title=Other")]:
        assert run(bad)["error"]["code"] == 6
    print("[PASS] fixture page ranges, totals and missing row or link")

    assert run(PAGE.replace("</main>", "<a rel=next>Next</a></main>"))["error"]["code"] == 6
    empty = P["start"] + P["empty"] + P["end"]
    assert run(empty, QUERY + ["--page", "2"])["error"]["code"] == 2
    for args in (["--abn", "1234"], ["--name", "a b"], ["--name", " "], QUERY + ["--page", "0"]):
        assert run("", args)["error"]["code"] == 2
    assert "14 days old" in run(PAGE.replace("2026", "2024", 1))["meta"]["warning"]
    for old, new in (("2026", "2027"), ('value="Care"', 'value=""'),
                     ("</html>", ""),
                     ("</article>", ""), ("1-2", "2-3")):
        assert run(PAGE.replace(old, new, 1))["error"]["code"] == 6, old
    assert run("")["error"]["code"] == 6
    print("[PASS] fixture empty results, invalid input, stale and changed source")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture blocked, unavailable and rate limited requests")

    for old, new in (("Example Care", "Example"), ("provider__title", "new"),
                     ("node--type-er-", "changed"), ("No longer in force", "Unknown"),
                     ("00000000000", "?"), ("Example Care", "Care �")):
        data = run(PAGE.replace(old, new, 1))
        assert [r["position"] for r in data["results"]] == [2]
        assert data["meta"]["skipped_count"] == 1 and "#1" in data["meta"]["skipped"][0]
        assert data["meta"]["partial"] and data["meta"]["paging_finished"]
        assert run(PAGE.replace(old, new))["error"]["code"] == 6
    damaged = ROW.replace("No longer in force", "Unknown")
    data = run(first.replace(ROW * 10, ROW * 9 + damaged))
    assert data["meta"]["next_page"] == 2 and "#10 Example Care" in data["meta"]["warning"]
    data = run(last.replace(ROW * 2, ROW + damaged), QUERY + ["--page", "101"])
    assert data["meta"]["paging_finished"] and data["meta"]["next_page"] is None
    assert data["meta"]["total"] == 1002 and data["meta"]["returned"] == 1

    details = PAGE.replace('<div class="provider__description"><p>Example</p></div>',
                           '<h4 class="provider__location">Example NSW 2000</h4>'
                           '<div class="provider__description"><div>A &amp; <em>B</em></div>'
                           '<p>Part two<br>5pm AEST</p></div><div class="provider__pdf">Other</div>', 1)
    a, b = run(details, QUERY + ["--details"])["results"]
    assert a["published_location"] == "Example NSW 2000"
    assert a["action_description"] == "A & B\nPart two\n5pm AEST"
    assert b["published_location"] is None and b["action_description"] == "Example"
    assert "action_description" not in run(details)["results"][0]
    with patch.object(cli, "fetch_text", return_value=details), redirect_stdout(io.StringIO()) as out:
        with patch.object(cli, "datetime", wraps=datetime) as now:
            now.now.return_value = datetime(2026, 12, 24)
            assert cli.main(QUERY + ["--details"]) == 0
    assert "Example NSW 2000" in out.getvalue() and "Part two\n5pm AEST" in out.getvalue()
    assert "Other" not in out.getvalue()
    for change in ('<script>skip</script>', '<div>', '<div class="provider__description"></div>'):
        broken = details.replace('Part two', change, 1)
        assert run(broken, QUERY + ["--details"])["meta"]["skipped_count"] == 1
    assert run(by_abn, ["--abn", "00 000 000 000"])["meta"]["total"] == 2
    for term, echo in [("“Cāre–Group”", "Cāre-Group"), ("O'Care", "O&#039;Care"),
                       ("O'", "O&#039;"), ("O’", "O&#8217;"), ("O’Care", "O&#8217;Care"),
                       ("OʼCare", "OʼCare")]:
        page = PAGE.replace('value="Care"', f'value="{echo}"').replace("Example Care", echo)
        result = run(page, ["--name", term])
        assert len(result["results"]) == 2, term
        assert cli.parse_qs(cli.urlsplit(result["meta"]["source_url"]).query)["prov"] == [cli.html.unescape(echo)]
    nested = details.replace("Part two", "Part<div>two</div>only")
    assert run(nested, QUERY + ["--details"])["results"][0]["action_description"] == "A & B\nPart\ntwo\nonly\n5pm AEST"
    print("[PASS] isolated action errors, page boundaries, typography and decision details")



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    raw = (ROOT / "tests/fixtures/empty.html").read_bytes()
    query = ["--name", "zzqxvzzq"]
    without_panel = raw.decode().replace("<main ", "<!--<main ").replace('role="main">', 'role="main">-->')
    assert run(without_panel, query).get("error", {}).get("code") == 6
    for hidden in ("<!--", "<template>", "<script>"):
        end = {"<!--": "-->", "<template>": "</template>", "<script>": "</script>"}[hidden]
        bad = hidden + raw.decode().replace("<!-- nosa/wcf -->", "").replace("</html>", end + "Service unavailable</html>")
        assert run(bad, query).get("error", {}).get("code") == 6
    assert run("<link rel='next' href='?page=1'>" + raw.decode(), query).get("error", {}).get("code") == 6
    macron = raw.decode().replace("zzqxvzzq", "Māzzqxvz")
    assert run(macron, ["--name", "Ma\u0304zzqxvz"])["meta"]["total"] == 0
    for final in (cli.URL, cli.URL + "?prov=other&page=0", cli.URL + "/other?prov=zzqxvzzq&page=0"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", final)):
            assert cli.run(query)["error"]["code"] == 6
    assert run(raw.decode().replace("zzqxvzzq", "00000000000"), ["--abn", "00000000000"])["meta"]["total"] == 0
    assert run(raw.decode().replace("Try broadening", "Try later"), query)["error"]["code"] == 6
    assert run(raw.decode(), query + ["--page", "2"])["error"]["code"] == 2
    for flags in (["--json"], []):
        args = query + flags
        reply = raw, "text/html", cli.URL + "/?page=0&prov=zzqxvzzq"
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for extra in (P["next"], ROW, P["summary"], "<!--", "<a rel='next'>Next</a>", "Unable to load", "Unavailable"):
        assert run(P["start"] + extra + P["empty"] + P["end"])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
