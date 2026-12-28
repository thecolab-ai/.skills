#!/usr/bin/env python3
"""Offline NEM market notice and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "tests/fixtures"
INDEX = (FILES / "listing.html").read_text()
ONE = (FILES / "147556.txt").read_bytes()
TWO = (FILES / "147555.txt").read_bytes()
NOW = datetime(2026, 12, 23, 21, tzinfo=cli.AEST)


def run(code, *args, page=INDEX, first=ONE, second=TWO, now=NOW, error=None,
        index_url=cli.SOURCE_URL, notice_url=None, human=False):
    out = io.StringIO()

    def get(url, **kwargs):
        if url == cli.SOURCE_URL:
            if error:
                raise error
            return page.encode(), "text/html", index_url
        assert url.endswith((".R147556", ".R147555"))
        return (first if url.endswith("6") else second), "text/plain", notice_url or url

    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=get):
        actual = cli.main(list(args) if human else [*args, "--json"])
    assert actual == code, out.getvalue()
    if human:
        return out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def fixtures():
    human = run(0, second=TWO[:-90], human=True)
    assert "Market notices cited: 147554" in human and "Invalid notices skipped (1): 147555" in human
    run(6, index_url="https://nemweb.com.au/Reports/Current/")
    run(6, index_url=cli.SOURCE_URL + "?page=2")
    run(6, index_url=cli.SOURCE_URL + "?maintenance=true")
    run(6, "--id", "147556", notice_url=cli.directory(INDEX)[1]["147556"][1] + "?page=2")
    run(6, page='<link rel="prev" href="?page=1">' + INDEX)
    run(6, notice_url=cli.SOURCE_URL)
    run(0, index_url=cli.SOURCE_URL.replace("/Current/", "/CURRENT/").rstrip("/"))
    shell = "<html><body><pre></pre></body></html>"
    full_shell = shell.replace("<pre>", '<H1>nemweb.com.au - /Reports/CURRENT/Market_Notice/</H1><hr>'
                               '<pre><A HREF="/Reports/CURRENT">[To Parent Directory]</A><br><br>')
    full_shell = full_shell.replace("</body>", "<hr></body>")
    empty = run(0, page=full_shell)
    run(6, page=full_shell.replace("<body>", "<head><title>Unavailable</title></head><body>"))
    run(6, page=full_shell.replace("<pre>", "Internal Server Error<pre>"))
    run(6, page=shell)
    run(6, page=shell.replace("<body>", "<head><title>Unavailable</title></head><body>"))
    assert empty["results"] == [] and empty["meta"]["paging_finished"]
    assert empty["meta"]["next_before"] is None and "No notices listed" in empty["meta"]["warning"]
    run(6, page=shell.replace("<pre>", "Service unavailable<pre>"))
    run(6, page=shell.replace("<pre>", "<pre>Maintenance"))
    run(6, page=shell.replace("<body>", '<body><a href="?page=2">More</a>'))
    run(6, page=INDEX.replace("HREF", "data-href"))
    run(6, page=INDEX.replace("</body>", '<a rel="next" href="?page=2">Next</a></body>'))
    payload = run(0)
    meta = payload["meta"]
    assert meta["total"] == 3 and meta["next_before"] == "147555" and not meta["paging_finished"]
    assert meta["latest_data"] == "2026-12-23"
    row = payload["results"][0]
    assert row["created_at"] == "2026-12-23T19:44:16+10:00"
    assert row["reference"].startswith("Cancellation") and "147554" in row["reason"]
    assert row["source_url"].endswith("R147556")
    assert row["referenced_notice_ids"] == ["147554"]
    mixed = ONE.replace(b"Market Notice 147554", b"Market Notice 23/12/2026, Market Notice 19:40. "
                        b"Market Notice No. # 147554 and Market Notices 147551, 147552 and 147554.")
    cited = run(0, "--id", "147556", first=mixed)["results"][0]
    assert cited["referenced_notice_ids"] == ["147554", "147551", "147552"]
    assert "Market Notice 23/12/2026" in cited["reason"]
    assert run(0, "--id", "“R–147556”")["results"] == [row]
    assert run(0, "--id", ".R147556")["results"] == [row]
    for copied in ("“Ｒ１４７５５６”", "“R̄–147556”"):
        assert run(0, "--id", copied)["results"] == [row]
    run(2, "--id", "-147556")
    for bad in ("“−147556”", "–147556", "147556-", "14'7556"):
        run(2, "--id", bad)
    assert run(0, "--before", "#147556", page=INDEX.replace("147554", "147557"))["results"] == payload["results"][1:]
    assert run(0, "--id", "147555")["results"] == payload["results"][1:]
    older = INDEX.replace("20261223.R147554", "20261222.R147999").replace("07:14 PM", "10:14 PM")
    assert run(0, page=older)["results"] == payload["results"]
    end = INDEX.replace("20261223.R147554", "20261223.R147557")
    assert run(0, "--before", "147556", page=end)["meta"]["paging_finished"]
    for args in (("--id", "12"), ("--id", ""), ("--before", "147554"), ("--before", "other"),
                 ("--before", "147555", "--id", "147556")):
        run(2, *args)
    for page in ("", INDEX[:-12], INDEX.replace("147554", "147555"),
                 INDEX.replace("</pre>", '<a href="?page=2">more</a></pre>')):
        run(6, page=page)
    run(6, second=b"")
    run(6, second=b"<html>Maintenance</html>")
    run(6, first=ONE[:-90], second=TWO[:-90])
    for bad in (TWO[:-90], TWO.replace(b"147555", b"147554"), TWO.replace(b"Reason", b"Note"),
                TWO.replace(b"Notice Type ID", b"Category"), TWO.replace(b"2026", b"2027")):
        run(6, "--id", "147555", second=bad)
        partial = run(0, second=bad)
        assert partial["results"] == [row] and partial["meta"]["partial"]
        assert partial["meta"]["skipped"] == 1 and partial["meta"]["skipped_ids"] == ["147555"]
        assert partial["meta"]["next_before"] == "147555"
    last = run(0, "--before", "147557", first=ONE[:-90], page=INDEX.replace("147554", "147557"))
    assert last["meta"]["paging_finished"] and last["meta"]["skipped_ids"] == ["147556"]
    assert "Stale" in run(0, now=NOW + timedelta(days=3))["meta"]["warning"]
    run(6, now=NOW - timedelta(days=1))
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture notice dates, pagination and errors")
