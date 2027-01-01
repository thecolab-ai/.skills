#!/usr/bin/env python3
"""Offline repository and Surfing NZ contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    from unittest.mock import patch
    from smoke_test import run
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    for old, new in (("10-11", "11-10"), ("10-11", "TBC"), ("2-4 April", "2-4 May")):
        with patch.object(cli, "fetch_text", return_value=sample.replace(old, new)):
            code, data = run()
            assert code == 0 and len(data["results"]) == 3 and data["meta"]["skipped_count"] == 1
            label, = data["meta"]["skipped_records"]
            assert "April" in label and label in data["meta"]["warning"]
            assert ("Taranaki" if old == "10-11" else "Backdoor") in label
            assert run("--search", "not present")[0] == 6
    url = "https://surfingnz.co.nz/events-page/example/"
    linked = sample.replace("Backdoor", f'<a href="{url}">Backdoor</a>')
    with patch.object(cli, "fetch_text", return_value=linked):
        code, data = run("--search", "Rāglan")
        assert code == 0 and len(data["results"]) == 1
        assert data["results"][0]["event_url"] == url and "<a" not in data["results"][0]["listing"]
        assert "event_url" not in run("--search", "Canterbury")[1]["results"][0]
    with patch.object(cli, "fetch_text", return_value=linked.replace(url, "https://example.invalid/")):
        assert "event_url" not in run("--search", "Raglan")[1]["results"][0]
    for anchor in ("<a href='/events-page/example/'>", f"<a href = '{url}'>"):
        with patch.object(cli, "fetch_text", return_value=sample.replace("Backdoor", anchor + "Backdoor</a>")):
            assert run("--search", "Raglan")[1]["results"][0]["event_url"] == url
    for target in ("https://example.invalid/", "//example.invalid/"):
        fake = linked.replace('href="' + url, f'href="{target}" data-href="' + url)
        with patch.object(cli, "fetch_text", return_value=fake):
            assert "event_url" not in run("--search", "Raglan")[1]["results"][0]
    blank = sample.split("December 2026<br")[0] + "December 2026</strong></p><p>*All dates" + sample.split("<p>*All dates")[1]
    with patch.object(cli, "fetch_text", return_value=blank):
        assert run()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "", cli.URL.rstrip("/"))):
        assert run()[0] == 0
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "", cli.URL + "archive/")):
        assert run()[0] == 6
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert "dates have passed" in fixtures()["meta"]["warning"]
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
