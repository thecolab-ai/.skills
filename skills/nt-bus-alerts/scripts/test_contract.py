#!/usr/bin/env python3
"""Offline alert page, missing group, empty listing and network tests."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import zoneinfo

import cli
from contract_test import audit_skill
from smoke_test import fixture, page


def invoke(code=0, kind="public", source=None, error=None):
    out = io.StringIO()
    data = page(kind) if source is None else source
    with patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error), redirect_stdout(out):
        assert cli.main([kind, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    # Darwin midnight falls at 14:30 UTC, even on hosts without a zone database.
    original_path = zoneinfo.TZPATH
    try:
        zoneinfo.reset_tzpath([])
        zoneinfo.ZoneInfo.clear_cache()
        with patch.dict("sys.modules", {"tzdata": None}), patch.object(cli, "datetime", wraps=datetime) as clock:
            for minute, age in ((29, 19), (30, 20)):
                instant = datetime(2026, 12, 23, 14, minute, tzinfo=timezone.utc)
                clock.now.side_effect = instant.astimezone
                for kind in ("public", "school"):
                    meta = invoke(kind=kind)["meta"]
                    assert meta["page_age_days"] == age and meta["timezone"] == "Australia/Darwin"
    finally:
        zoneinfo.reset_tzpath(original_path)
    assert invoke()["results"][1]["entries"][0]["links"][0].endswith("/fares")
    assert invoke(kind="school")["meta"]["listing"] == "school"
    empty = page("school", "").replace("below.</p>", 'below.</p><p>For the latest news and updates, follow '
                                        'Department of Logistics and Infrastructure on <a>Facebook</a>.</p>')
    assert invoke(2, "school", empty)["meta"]["total"] == 0
    invoke(2, "taxi")
    for bad in (page()[:-10], page().replace("2026-", "2099-"), page().replace("Contact", "Other"),
                page().replace("</html>", '<a rel="next"></html>'), page(listing="unexpected")):
        invoke(6, source=bad)
    for old, new in (("Darwin", ""), ("Sunday", "�"), ("Sunday", "<s>Sunday</s>"), ("Alice Springs", "�")):
        doc = invoke(source=page().replace(old, new))
        assert doc["meta"]["partial"] and doc["meta"]["skipped"] and doc["meta"]["returned"] == 2
        assert len(doc["results"][0]["entries"]) == 2
    for style in ('style="visibility:hidden"', 'style="display : none"', 'style="visibility : collapse"',
                  'aria-hidden="true"', 'hidden', 'style="display: NONE !important"'):
        doc = invoke(source=page().replace("<li>", f"<li {style}>", 1))
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert [x["group"] for x in doc["results"][0]["entries"]] == [None, "Alice Springs"]
        assert doc["results"][1]["title"] == "Fares"
    for missing, kept in (("Darwin", "Alice Springs"), ("Alice Springs", "Darwin")):
        for replacement in ("", "<ul></ul>", "<ol>  </ol>", "<ul><li></li></ul>"):
            heading = f"<h3>{missing}</h3>"
            damaged = re.sub(heading + r"<ul>.*?</ul>", heading + replacement, page(), count=1)
            doc = invoke(source=damaged)
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
            assert missing in doc["meta"]["skipped"][0]
            assert [x["group"] for x in doc["results"][0]["entries"]] == [None, kept]
            assert doc["results"][1]["title"] == "Fares"
        doc = invoke(source=page().replace(f"<h3>{missing}</h3>", ""))
        assert doc["meta"]["partial"] and doc["meta"]["returned"] == 2
        assert [x["group"] for x in doc["results"][0]["entries"]] == [None, kept]
        assert doc["results"][1]["title"] == "Fares"
    both = page().replace("<h3>Darwin</h3>", "").replace("<h3>Alice Springs</h3>", "")
    doc = invoke(source=both)
    assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
    assert invoke(source=page().replace("<li>", "<td>"))["meta"]["returned"] == 1
    assert "home connection" in invoke(4, error=cli.nzfetch.Blocked("challenge"))["error"]["message"]
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
