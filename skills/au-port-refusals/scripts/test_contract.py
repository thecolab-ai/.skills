#!/usr/bin/env python3
"""Check the port directions against a trimmed public table."""
import json
import io
from contextlib import redirect_stdout
from datetime import datetime
import re
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


def check_details():
    rows = fixture(BLOCK, 0)["results"]
    assert fixture(BLOCK, 0, "--imo", " imo 9313620 ")["results"] == rows[-2:]
    first = fixture(BLOCK, 0, "--imo", "IMO9285158", "--name", "“Wōoyang—Venus”")["results"][0]
    assert first["operator"] == "Korea Shipmanagers Co Ltd" and first["ism_company"] is None
    assert first["imo_company_number"] == "1638623" and first["imo"] == "9285158"
    assert first["media_release"] == "Media release 3 November"
    release = re.search(r'<a href="([^"]+)">Media release 3 November', BLOCK)[1]
    assert first["media_release_url"] == release
    quoted = BLOCK.replace(f'href="{release}"', f"href = '{release}'")
    assert fixture(quoted, 0)["results"][0] == first
    for extra in (f'title="old href=\'{release}\'"', f'href="{release}"'):
        page = BLOCK.replace(f'href="{release}"', f'href="https://example.org" {extra}')
        assert fixture(page, 0)["results"][0]["media_release_url"] is None
    for unknown in ("-", "pending", "163862"):
        row = fixture(BLOCK.replace("1638623", unknown), 0)["results"][0]
        assert row["imo_company_number"] is None and row["imo"] == "9285158"
    assert rows[1]["media_release_url"].endswith("msc-kymea-ii-90-days") and rows[1]["reason"] is None
    assert all(rows[2][k] is None for k in ("operator", "ism_company", "imo_company_number",
                                            "media_release", "media_release_url"))
    for bad in ("example.org", "media.amsa.gov.au.example.org"):
        page = BLOCK.replace("media.amsa.gov.au", bad, 1)
        assert fixture(page, 0)["results"][0]["media_release_url"] is None
    for text in ("Example Ltd – IMO Company Number 0123456", "Example Ltd (IMO Company Number 0123456)",
                 "Example Ltd – IMO 0123456"):
        page = BLOCK.replace("Operator<br><br>IMO Company Number&nbsp;", "ISM Company", 1)
        page = page.replace("Korea Shipmanagers Co Ltd<br><br>1638623", text, 1)
        company = fixture(page, 0)["results"][0]
        assert company["operator"] is None and company["ism_company"] == text
        assert company["imo_company_number"] == "0123456"
    with (patch.object(cli, "fetch_text", return_value=BLOCK), patch.object(cli, "datetime", wraps=datetime) as clock,
          redirect_stdout(io.StringIO()) as out):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main(["--name", "Venus"]) == 0
        for key in ("operator", "imo_company_number", "media_release_url"):
            assert first[key] in out.getvalue()


if __name__ == "__main__":
    check_redirects()
    check_details()
    page = re.sub(r"<ul>.*?(?=<h2>Operators issued)", "<ul></ul>", BLOCK, flags=re.S)
    fixture(page, 6)
    fixture(page.replace("<ul></ul>", ""), 6)
    report = audit_skill(ROOT)
    fixtures()
    for changed in ("", BLOCK[:-8], BLOCK.replace("Expiry date", "Port"),
                    BLOCK.replace("11 December 2026", "11 December 2027"),
                    BLOCK.replace("11 December 2026", "11 December 2013"),
                    BLOCK.replace("<h3", "<h4", 1), BLOCK.replace("</dd>", "", 1),
                    BLOCK.replace("Operators issued", "Different list"),
                    BLOCK + "<link rel = 'next'>", BLOCK + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    for page in (re.sub(r"<table.*?</table>", "", BLOCK, count=1, flags=re.S),
                 BLOCK.replace("<table", "<table></table><table", 1),
                 BLOCK.replace("9285158", "0000001", 1),
                 BLOCK.replace("Expiry date", "Other", 1),
                 BLOCK.replace("29 January 2027", "29 January 2017"),
                 BLOCK.replace("Marshall Islands", "", 1)):
        meta = fixture(page, 0)["meta"]
        assert meta["partial"] and meta["returned"] == 5 and meta["skipped_count"] == 1
        assert meta["skipped"][0].startswith("Wooyang Venus")
        assert fixture(page, 6, "--name", "Venus")["meta"]["partial"]
    for args in (("--invalid",), ("--name", "  "), ("--name", "Nonexistent"),
                 ("--imo", "123"), ("--imo", "9999999"), ("--imo", "9313620", "--name", "Pearl")):
        fixture(BLOCK, 2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_text", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
