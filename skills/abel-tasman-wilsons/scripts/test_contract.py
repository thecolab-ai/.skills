#!/usr/bin/env python3
"""Offline sailing checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, "winter")
    invoke(SAMPLE, 6, "high", final=cli.URL + "archive")
    invoke(SAMPLE, 0, "high", final=cli.URL.rstrip("/"))
    invoke(SAMPLE.replace("</html>", '<a href="?page=2">2</a>' + "</html>"), 6, "high")
    for term in (" ", " ’ ", "Missing"):
        invoke(SAMPLE, 2, "high", "--stop", term)
    assert invoke(SAMPLE, 0, "high")["results"][0]["one_way_nzd"] is None
    invoke("", 6, "high")
    invoke(SAMPLE, 6, "low")
    for old, new in (("9:20 (drop off only)", "No stop"), ("11:30**", "11:30 (o/r)")):
        page = SAMPLE.replace(old, new).replace("</ul>", "<li>o/r booked</li></ul>")
        assert new in json.dumps(invoke(page, 0, "high")["results"])
    for old, new in (("Fare", "Cost"), ("** Restricted.", "* Restricted."),
                     ("1 November", "1 November 2020"), ("Christmas", "Holiday"),
                     ("</html>", ""), ("</html>", '<a rel = next>Next</a></html>'),
                     ("<tr>", ""), ("Example Bay", "Other Bay")):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new, 1), 6, "high")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "high")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "high")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "high")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "high")["error"]["retry_after"] == "15"


def pagination_checks():
    for link in ('<a href="/sailing-timetables/page/2/">2</a>',
                 '<a href="page/2">2</a>', '<button>Load more</button>'):
        invoke(SAMPLE.replace("</html>", link + "</html>"), 6, "high")


def note_checks():
    note = "Bookings are essential for beach pick-ups."
    page = SAMPLE.replace("<ul>", f'<ul><li class="important">{note}</li>')
    assert invoke(page, 0, "high")["meta"]["notes"][0] == note
    invoke(SAMPLE.replace("</li>", "", 1), 6, "high")


def stop_checks():
    alias = invoke(SAMPLE, 0, "high", "--stop", "“Kāiteriteri”")
    assert [r["stop"] for r in alias["results"]] == ["Kaiteretere"] * 2
    assert not alias["meta"]["partial"] and alias["meta"]["skipped"] == []
    for old, new, direction, name in (
        ("NZ$30", "", "Northbound", "Example Bay"),
        ("11:30**", "24:69", "Southbound", "Example Bay"),
        ("<td>10:20</td>", "", "Northbound", "Tōtaranui"),
        ("Example Bay", "", "Northbound", "Row 2"),
    ):
        page = SAMPLE.replace(old, new, 1)
        data = invoke(page, 0, "high")
        meta = data["meta"]
        assert meta["total"] == 6 and meta["returned"] == len(data["results"]) == 5
        assert meta["partial"] and meta["skipped_count"] == 1
        bad, = meta["skipped"]
        assert bad["stop"] == name and bad["direction"] == direction and bad["reason"]
        assert direction + " " + name in meta["warning"]
        assert ("fares differ" in meta["warning"]) == (name == "Tōtaranui")
    page = SAMPLE.replace("NZ$30", "", 1)
    remaining = invoke(page, 0, "high", "--stop", "Example–Bāy")
    assert remaining["meta"]["skipped_count"] == 1
    assert [r["direction"] for r in remaining["results"]] == ["Southbound"]
    missing = invoke(page.replace("11:30**", "bad"), 6, "high", "--stop", "Example")
    assert "Skipped 2" in missing["error"]["message"] and "Example Bay" in missing["error"]["message"]
    invoke(SAMPLE.replace("<td>", "<td>bad"), 6, "high")


def smoke_labels():
    out = io.StringIO()
    reply = json.dumps(invoke(SAMPLE, 0, "high"))
    with patch("subprocess.run", return_value=SimpleNamespace(stdout=reply, returncode=0)), redirect_stdout(out):
        runpy.run_path(str(Path(__file__).with_name("smoke_test.py")), run_name="__main__")
    assert [line.split()[1] for line in out.getvalue().splitlines()] == ["fixture", "live"]


if __name__ == "__main__":
    smoke_labels()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    pagination_checks()
    note_checks()
    stop_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
