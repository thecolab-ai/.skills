#!/usr/bin/env python3
"""Offline coverage, freshness and error cases."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=None, date="2023-02-01T10:20:30", failure=None, metadata=None):
    topic = args[0]
    output = io.StringIO()
    if metadata is None:
        metadata = {"link": cli.BASE + cli.PAGES[topic][0], "modified_gmt": date}
    with patch.object(cli.nzfetch, "fetch_text", return_value=sample(topic) if page is None else page,
                      side_effect=failure), patch.object(cli.nzfetch, "fetch_json", return_value=metadata), \
            redirect_stdout(output):
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and data["meta"]["retrieved_at"].endswith("Z"), data
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke("times", "--place", "otara")
    assert len(data["results"]) == 2 and data["meta"]["page_total"] == 7
    assert data["meta"]["latest_data"].startswith("2023-02-01") and data["meta"]["partial"]
    assert "unknown" in data["meta"]["warning"]
    assert invoke("notices")["meta"]["returned"] == 6
    for place in ["", " ", "missing"]:
        invoke("times", "--place", place, expected=2)
    for date in (None, "2000", "2999-01-01T00:00:00"):
        invoke("times", date=date, expected=6)
    invoke("notices", metadata={"link": cli.BASE}, expected=6)
    t = sample("times")
    for bad in ("", "<html>Denied</html>", t[:-12], t.replace("Distance", "Height"),
                t.replace("5km", "5mi"), t.replace("0.5", "5"), t.replace("B to", "Q to", 1),
                t.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke("times", page=bad, expected=6)
    n = sample("notices")
    for bad in (n.replace("CLOSED", "UNKNOWN"), n.replace("Sample &amp; text", ""),
                n.replace("et_pb_toggle_title", "changed"), n.replace("STATUS", "OTHER")):
        invoke("notices", page=bad, expected=6)
    invoke("times", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    invoke("notices", failure=cli.nzfetch.Blocked("403"), expected=4)
    limited = invoke("times", failure=cli.nzfetch.RateLimited("429", retry_after="45"), expected=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("section order, panels, filters, dates, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
