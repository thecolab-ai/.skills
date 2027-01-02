"""Offline checks with synthetic Word rows in the observed five-table layout."""
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL / "tests/fixtures"
PAGE = (ROOT / "index.html").read_text()
LINK = PAGE.split('href="')[1].split('"')[0]
TABLES = json.loads((ROOT / "tables.json").read_text())


def package(change=("unused", "")):
    def cell(value):
        return f"<w:tc><w:p><w:r><w:t>{value}</w:t></w:r></w:p></w:tc>"

    body = ""
    for table in TABLES:
        body += "<w:tbl>"
        for row in table:
            body += "<w:tr>" + "".join(map(cell, row)) + "</w:tr>"
        body += "</w:tbl>"
    body = body.replace("2025</w:t>", '2025</w:t><w:footnoteReference w:id="1"/>', 1)
    ns = f'xmlns:w="{cli.W[1:-1]}"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/header2.xml", f'<w:hdr {ns}><w:t>BILLS LIST NO 7—Friday, 5 December 2025 '
                         '11th Assembly (2024-2028)</w:t></w:hdr>')
        archive.writestr("word/footnotes.xml", f'<w:footnotes {ns}><w:footnote w:id="1">'
                         '<w:t>Example note</w:t></w:footnote></w:footnotes>')
        archive.writestr("word/document.xml", f"<w:document {ns}><w:body>{body}</w:body></w:document>"
                         .replace(*change))
    return buf.getvalue()


def check(page=PAGE, raw=None, args=()):
    reply = raw if isinstance(raw, Exception) else (raw or package(), {}, LINK)
    with (patch.object(cli.nzfetch, "fetch_text", side_effect=[page]),
          patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]),
          patch.object(cli.time, "sleep") as delay,
          patch.object(cli, "datetime", wraps=datetime) as clock):
        # Keep the report stale and the deliberately future dates beyond the fixture clock.
        clock.now.return_value = datetime(2026, 6, 1)
        result = cli.run([*args, "--json"])
        if result["results"]:
            delay.assert_called_once_with(20)
        return result


def fixtures():
    data = check()
    a, b, c, d, e = data["results"]
    assert a["footnotes"] == ["Example note"] and a["markers"] == "PMB++"
    assert b["fields"]["Act No"] == "A2025-2" and b["fields"]["LR"] == "2025-12-09"
    assert c["fields"]["Report Presented"] is None
    assert e["fields"]["Date Discharged/ Withdrawn"] == "2025-04-23"
    assert data["meta"]["total_rows"] == 5 and len(data["meta"]["warnings"]) == 2
    assert check(args=["--search", "PARKS"])["results"] == [a, c]
    for args in (["--unknown"], ["--search", " "], ["--search", "absent"]):
        assert check(args=args)["error"]["code"] == 2
    for change in (("09-12-25", "09-12-35"), ("04-12-25", "01-01-25"),
                   ("A2025-2", "invalid"), ("<w:t>Example Water", "<w:strike/><w:t>Example Water")):
        data = check(raw=package(change))
        assert data["results"] == [a, c, d, e] and data["meta"]["partial"]
        assert data["meta"]["skipped"][0]["section"] == "Bills Passed"
        assert check(raw=package(change), args=["--search", "water"])["error"]["code"] == 6
    for page in (PAGE[:-10], PAGE.replace("<table>", '<table hidden>'), PAGE.replace("2025", "2099"),
                 PAGE.replace("www.", "other."), PAGE.replace("</html>", '<a rel="next"></a></html>')):
        assert check(page)["error"]["code"] == 6
    for raw in (package(("Date Negatived", "Other")), package()[:-100], b"unavailable"):
        assert check(raw=raw)["error"]["code"] == 6
    assert check(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(raw=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(raw=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
