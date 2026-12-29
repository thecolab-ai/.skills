#!/usr/bin/env python3
"""Offline trail checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ALERT, SAMPLE, check_fixture, reply
from contract_test import audit_skill


def invoke(page, code, alert=ALERT, trail="great-taste", redirect=False):
    out = io.StringIO()
    url = cli.ROOT + cli.TRAILS["great-taste"]
    pages = [reply(page, url), reply(alert, url if redirect else url + "trail-notices/")]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=pages), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([trail, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, trail="unknown")
    invoke("", 6)
    invoke(SAMPLE, 0)
    for a, b in (("34&nbsp;km", "34 feet"), ("fa-clock-o", "fa-road"), ("sample-1", "sample-2"),
                 ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert a in SAMPLE
        invoke(SAMPLE.replace(a, b), 6)
    for a, b in (("alert grid-x", "banner grid-x"), ("</html>", ""), ("165", "151"),
                 ("Grades</h2>", "New</h2>")):
        assert a in ALERT
        invoke(SAMPLE, 6, ALERT.replace(a, b))
    next_page = '<a rel="nofollow next" href="/more">2</a>'
    invoke(SAMPLE, 6, ALERT.replace("</html>", next_page + "</html>"))
    invoke(SAMPLE, 6, redirect=True)
    overview = ('<div class="read-more-content"><p>NO <strong>DOGS</strong> allowed.</p>'
                '<p>From town the full loop is 44 km, or 41 km from the park.</p>'
                '<p>Example trail, 150km long.</p></div><span class="read-more-btn"></span>')
    notes = invoke(overview + SAMPLE, 0, trail="Tāsmān’s Great–Taste Trail")["meta"]["overview_notes"]
    assert notes == ["NO DOGS allowed.", "From town the full loop is 44 km, or 41 km from the park.",
                     "Example trail, 150km long."]
    for invalid_time in ("unknown hours", "2- minutes", "-3 hours"):
        invalid = invoke(SAMPLE.replace("2-3 hours", invalid_time, 1), 0)
        assert invalid["meta"]["skipped"] == ["Sample 1"]
    assert invoke(SAMPLE.replace("2-3 hours", "1–1.5 hours"), 0)["meta"]["returned"] == 4
    damaged = invoke(SAMPLE.replace("34&nbsp;km", "34 feet", 1), 0)
    meta = damaged["meta"]
    assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["Sample 1"]
    assert meta["total"] == 4 and len(damaged["results"]) == meta["returned"] == 3
    for data in (invoke(SAMPLE, 0, ALERT.replace("<p>Example detour.</p>", "<li>Change</li>")),
                 invoke(SAMPLE.replace("2026", "2027"), 0, ALERT.replace("2026", "2027"))):
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Sample" in meta["skipped"][0]
        assert meta["notice_page"]["total"] == 2 and meta["notice_page"]["returned"] == 1
        assert meta["notices"][0]["heading"] == "Grades" and "latest_data" not in meta["notice_page"]
    old = invoke(SAMPLE.replace("2026", "2023"), 0, ALERT.replace("2026", "2023"))
    assert "unknown" in old["meta"]["warning"] and old["meta"]["notice_page"]["latest_data"] == "2023-12-16"
    invoke(cli.nzfetch.Blocked("403"), 4)
    failed = invoke(SAMPLE, 5, cli.nzfetch.FetchError("timeout"))
    assert failed["meta"]["source_url"].endswith("/trail-notices/")
    overview_failure = invoke(cli.nzfetch.FetchError("timeout"), 5)
    assert overview_failure["meta"]["source_url"] == cli.ROOT + cli.TRAILS["great-taste"]
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(SAMPLE, 4, limited)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    import re
    page = re.sub(r'<div class="notice-content .*?</div>', "", SAMPLE)
    board = re.sub(r'<div class="notice grid-x">.*</div></article>', "</div></article>", ALERT, flags=re.S)
    data = invoke(page, 0, board)
    assert len(data["results"]) == 4 and data["meta"]["partial"]
    assert data["meta"]["notices"] == [] and data["meta"]["notice_page"]["total"] is None
    assert "unverified" in data["meta"]["warning"]
    invoke(page, 6, board.replace("</article>", "Unavailable</article>"))
    invoke(page, 6, board.replace("</article>", "<script>load()</script></article>"))
    invoke(page, 6, board.replace("</html>", "<link rel = next href='/more'></html>"))
    invoke(SAMPLE.replace("<h2>", "<h3>"), 6, board)
    invoke(SAMPLE, 6, board)
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
