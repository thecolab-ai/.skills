#!/usr/bin/env python3
"""Verify film options and refusal paths offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def run(query, code, page=PAGE):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), patch.object(cli, "FORMATS", {"35mm": 1, "APS": 1}), \
            redirect_stdout(output):
        assert cli.main([query, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    data = run("35MM", 0)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["prices"]["High-res JPG"] == "$12"
    assert run("aps", 0)["results"][0]["prices"]["Develop only"] is None
    for alias in ("35 mm", "35–mm", "“35 MM”"):
        assert run(alias, 0)["results"] == data["results"]
    assert run("“ĀPS”", 0)["results"][0]["film"] == "APS"
    faq = """<details><summary>Can I just hand in or post a disposable camera?</summary>
        <p>It’s 35mm film, so it’s priced the same as a 35mm roll.</p></details>
        <details><summary>What do the scans actually look like?</summary>
        <p>Standard is 3000 × 2000 px. High resolution is 4500 × 3000 px on 35mm.
        On 120 it depends on the frame: 6×6 is 3200 × 3200 px and 6×9 is 3200 × 4800 px.</p></details>"""
    page = PAGE.replace("</html>", faq + "</html>")
    for alias in ("disposable", "Disposable–Camera", "disposables"):
        result = run(alias, 0, page)
        assert result["results"] == data["results"] and "Disposable" in result["meta"]["note"]
        assert result["meta"]["scan_dimensions"] == {
            "standard": "3000 × 2000 px", "35mm high resolution": "4500 × 3000 px",
            "120 6×6": "3200 × 3200 px", "120 6×9": "3200 × 4800 px"}
    run("disposable", 6)
    run("disposable", 6, page.replace("priced", "not priced"))
    run("disposable", 6, page.replace("roll.</p>", "roll.</p><p>Correction: a separate fee applies.</p>"))
    run("disposable", 6, page.replace("It’s 35mm", "No longer true: It’s 35mm"))
    run("disposable", 6, page.replace("It’s 35mm", "<del>It’s 35mm").replace("roll.</p>", "roll.</del></p>"))
    run("35mm", 6, PAGE.replace("$12", "<s>$12</s>"))
    run("aps", 6, PAGE.replace("$5", "<del>$5</del>"))
    withdrawn = page.replace("3000 × 2000 px", "<del>3000 × 2000 px</del>")
    assert "standard" not in run("aps", 0, withdrawn)["meta"]["scan_dimensions"]
    assert not data["meta"]["scan_dimensions"]
    for old, new in (("$12", "12"), ("$14", "from $14"), ("<td>$9</td>", ""), ("$9", "�")):
        bad = PAGE.replace(old, new)
        result = run("aps", 0, bad)
        assert result["results"][0]["film"] == "APS"
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"] == ["Row 1: 35mm C-41 colour"]
        assert run("35mm", 6, bad)["meta"]["skipped"] == result["meta"]["skipped"]
    # Same-format partial list still answers for the other process.
    mixed = page.replace("APS", "35mm").replace("$19", "unreadable")
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=mixed), patch.object(cli, "FORMATS", {"35mm": 2}), \
            redirect_stdout(out):
        assert cli.main(["35 mm"]) == 0
    assert "C-41 colour" in out.getvalue() and "Skipped | 1 | Row 2: 35mm Black & white" in out.getvalue()
    assert "standard 3000 × 2000 px" in out.getvalue()
    conflict = PAGE.replace("APS", "35mm").replace("Black & white", "C-41 colour")
    with patch.object(cli, "fetch_text", return_value=conflict), patch.object(cli, "FORMATS", {"35mm": 2}):
        result = cli.lookup(["35mm"])
        assert not result["results"] and result["error"]["code"] == 6
    run("unknown", 2)
    run(" ", 2)
    for old, new in (("TIFF", "JPG"), ("—", ""),
                     ("APS", "35mm"), ("</tr>", ""),
                     ("</html>", ""), ("<html>", '<a rel = "next">'), ("</ul>", ""),
                     ("per roll", "per order"), ("Prints:", "Other:")):
        run("aps", 6, PAGE.replace(old, new))
    run("aps", 6, "")
    run("aps", 6, '<a href="?p=2" rel="nofollow NEXT">More</a>' + PAGE)
    run("aps", 6, '<a href="?page=2">Next</a>' + PAGE)
    run("aps", 5, cli.nzfetch.FetchError("timeout"))
    run("aps", 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run("aps", 4, limited)["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["formats", "scan labels", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
