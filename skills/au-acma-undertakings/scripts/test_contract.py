#!/usr/bin/env python3
"""Offline repository and ACMA fixture checks."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import fixtures  # noqa: E402


def check_filters():
    import cli
    from unittest.mock import patch
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/accepted.html").read_text()
    dotted = page.replace("4CAB", "Example.Digital")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(dotted.encode(), "text/html", cli.URL)):
        assert cli.run(["ExampleDigital"])["results"][0]["name"] == "Example.Digital"
    visible = page.replace("4CAB", "The Hidden Valley")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(visible.encode(), "text/html", cli.URL)):
        assert cli.run(["Hidden Valley"])["results"][0]["name"] == "The Hidden Valley"
    page = page.replace("4CAB", "TownandCountrySolarPtyLtd").replace("TPG&nbsp;Internet", "TPG. Internet")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        assert cli.run(["Town and Country Solar"])["results"][0]["listed_month"] == "2026-11"
        assert cli.run(["TPG Internet"])["results"][0]["name"] == "TPG. Internet Pty Ltd"
        assert cli.run(["Spin–Tel", "--act", "Spām"])["results"][0]["listed_month"] == "2026-10"
        assert cli.run(["--act", "interactive gambling"])["results"][0]["name"] == "Palmer Bookmaking Pty Ltd"
        assert cli.run(["--act", "Telecommunications"])["meta"]["total"] == 3
        for args in ([], ["--act", ""], [" ’ ", "--act", "Spam"], ["SpinTel", "--act", "’"],
                     ["SpinTel", "--act", "Broadcasting"]):
            assert cli.run(args)["error"]["code"] == 2
    for bad in (page.replace("<li>", "<li hidden>", 1), page.replace("Pty Ltd", "Pty &#65533;", 1)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)):
            data = cli.run(["SpinTel"])
            assert data["meta"]["skipped_count"] == 1 and "SpinTel" in data["meta"]["skipped"][0]
            assert cli.run(["--act", "Spam"])["error"]["code"] == 6


def check_empty_results():
    import cli
    from unittest.mock import patch
    import re
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/accepted.html").read_text()
    empty = re.sub(r"<li>.*?</li>", "", page, flags=re.S)
    mixed = re.sub(r"<li>.*?</li>", "", page, count=1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed.encode(), "text/html", cli.URL)):
        kept = cli.run(["SpīnTel"])
        assert len(kept["results"]) == 1 and kept["meta"]["partial"]
        assert "Spam Act" in kept["meta"]["warning"] and kept["meta"]["source_entries"] == 6
        assert cli.run(["absent"])["error"]["code"] == 6
    paged = page.replace("</html>", "<link REL = 'alternate NeXt'></html>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged.encode(), "text/html", cli.URL)):
        assert cli.run(["SpinTel"])["error"]["code"] == 6
    for bad in (empty, mixed.replace("<ul>", "<ul hidden>", 1), page.replace("<li>", "<p>"),
                empty.replace("<ul>", "<ul>Unavailable", 1), "Maintenance"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)):
            assert cli.run(["SpinTel"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/archive")):
        assert cli.run(["SpinTel"])["error"]["code"] == 6


if __name__ == "__main__":
    check_filters()
    check_empty_results()
    from unittest.mock import patch
    from datetime import datetime, timezone
    import cli
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/accepted.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/")):
        assert cli.run(["SpínTel"])["meta"]["total"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        data = cli.run(["SpínTel"], datetime(2028, 1, 1, tzinfo=timezone.utc))
        assert data["results"][0]["name"] == "SpinTel Pty Ltd" and "366 days" in data["meta"]["warning"]
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(audit, ensure_ascii=False))
    fixtures()
    raise SystemExit(0 if audit["ok"] else 1)
