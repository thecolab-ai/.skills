#!/usr/bin/env python3
"""Check all NSW fee table layouts and one live page."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def invoke(source, code=0, section="licence"):
    out = io.StringIO()
    args = [section, "--json"]
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def exercise_fixtures():
    doc = json.loads(SAMPLE.read_text(encoding="utf-8"))["html"]
    data = invoke(doc)
    assert data["meta"]["latest_data"] == "2026-07-01" and data["meta"]["total"] == 8
    assert "10 years: $434" in data["results"][4]["fees"]["Amount"]
    assert "21 to 44" in data["results"][4]["fees"]["Amount"]
    assert invoke(doc, section="tests")["results"][0]["fees"]["Amount"] == "$58 for unlimited attempts"
    assert invoke(doc, section="training")["results"][2]["fees"]["Amount"] == "$72 (inc GST)"
    assert invoke(doc, section="photo")["results"][0]["fees"]["Renewal"] == "$0"
    assert invoke(doc, section="exemptions")["results"][1]["fees"]["Amount"] == "$16"
    permit = invoke(doc, section="mobility")
    assert "faulty" in permit["meta"]["notes"]
    assert "Concession not available" in permit["results"][2]["fees"]["New/Renew"]
    assert invoke(doc.replace("July 2026", "July 2020"))["meta"]["warning"]
    invoke(doc, 2, "unknown")
    for old, new in (("</html>", ""), ("July 2026", "July 2099"), ("Amount", "Charge"),
                     ("$434", ""), ("21 to 44", ""), ("<html>", '<html><a rel="next">')):
        invoke(doc.replace(old, new, 1), 6)
    invoke(doc.replace("There is no cost", ""), 6, "mobility")
    invoke(doc.replace("each attempt", ""), 6, "tests")
    invoke("", 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1_000_000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        for section in cli.LAYOUTS:
            meta = cli.parse(page, section, {})["meta"]
            print("[PASS]", section, meta["total"], meta["latest_data"])
