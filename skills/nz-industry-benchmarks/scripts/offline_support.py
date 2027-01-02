"""Offline test support: Stats NZ pages and workbooks rebuilt from trimmed fixtures. No network, no waiting."""
from __future__ import annotations

import contextlib
import html
import io
import json
import sys
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]

import cli  # noqa: E402
import nzfetch  # noqa: E402
import polite  # noqa: E402

FIXTURES = HERE.parent / "tests" / "fixtures"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def page(data: dict) -> bytes:
    return f'<main><div id="pageViewData" class="x" data-value="{html.escape(json.dumps(data))}"></div></main>'.encode()


def page_fixture(name: str) -> bytes:
    return page(json.loads(fixture(name)))


def workbook(sheets: dict[str, dict[str, dict]]) -> bytes:
    """An XLSX file from {sheet: {row: {column: value}}}, with shared strings as Stats NZ publishes them."""
    strings: list[str] = []
    out = io.BytesIO()
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for index, rows in enumerate(sheets.values(), 1):
            body = ""
            for row, cells in rows.items():
                body += f'<row r="{row}">'
                for column, value in cells.items():
                    if isinstance(value, str):
                        strings.append(value)
                        body += f'<c r="{column}{row}" t="s"><v>{len(strings) - 1}</v></c>'
                    else:
                        body += f'<c r="{column}{row}"><v>{value}</v></c>'
                body += "</row>"
            archive.writestr(f"xl/worksheets/sheet{index}.xml", f"<worksheet {main}><sheetData>{body}</sheetData></worksheet>")
        names = "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1))
        archive.writestr("xl/workbook.xml", f'<workbook {main} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{names}</sheets></workbook>')
        links = "".join(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{links}</Relationships>')
        shared = "".join(f"<si><t>{escape(s)}</t></si>" for s in strings)
        archive.writestr("xl/sharedStrings.xml", f"<sst {main}>{shared}</sst>")
    return out.getvalue()


def workbook_fixture(name: str, change=None) -> bytes:
    sheets = json.loads(fixture(name))
    if change:
        change(sheets)
    return workbook(sheets)


@contextlib.contextmanager
def serve(replies: dict[str, bytes | Exception]):
    """Answer source reads from *replies*; any other address fails the test. Yields the list of addresses read."""
    asked: list[str] = []

    def reply(url: str, **_: object):
        asked.append(url)
        if url not in replies:
            raise AssertionError(f"unexpected request: {url}")
        if isinstance(replies[url], Exception):
            raise replies[url]
        return replies[url], "application/octet-stream", url

    with mock.patch.object(nzfetch, "fetch_bytes", side_effect=reply), \
            mock.patch.object(polite, "paced", side_effect=lambda url: contextlib.nullcontext()), \
            mock.patch.object(polite, "_read_cache", return_value=None), \
            mock.patch.object(polite, "_write_cache"):
        yield asked


def ask(replies: dict[str, bytes | Exception], *args: str) -> tuple[int, dict]:
    """Exit code and JSON payload of one CLI call."""
    out, err = io.StringIO(), io.StringIO()
    with serve(replies), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*args, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def text(replies: dict[str, bytes | Exception], *args: str) -> str:
    out, err = io.StringIO(), io.StringIO()
    with serve(replies), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        cli.main(list(args))
    return out.getvalue() + err.getvalue()


class SourceFaults:
    """The same failures for every Stats NZ skill. Mix into a TestCase that sets FIRST_URL, REPLIES and ARGS."""

    FIRST_URL = ""
    REPLIES: dict[str, bytes | Exception] = {}
    ARGS: tuple[str, ...] = ()

    def fail_with(self, error: Exception | bytes) -> tuple[int, dict]:
        return ask({**self.REPLIES, self.FIRST_URL: error}, *self.ARGS)

    def check(self, got: tuple[int, dict], code: int, kind: str) -> dict:
        self.assertEqual((got[0], got[1]["results"], got[1]["error"]["code"], got[1]["error"]["type"]), (code, [], code, kind), got)
        return got[1]["error"]

    def test_answer_has_provenance_and_no_top_level_status(self) -> None:
        code, payload = ask(self.REPLIES, *self.ARGS)
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["results"])
        self.assertNotIn("status", payload)
        self.assertNotIn("status", payload["meta"])
        self.assertTrue(payload["meta"]["source_url"].startswith("https://www.stats.govt.nz/"))
        self.assertRegex(payload["meta"]["retrieved_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertTrue(payload["meta"]["latest_data"])
        self.assertIn("Source: Stats NZ, https://", text(self.REPLIES, *self.ARGS))

    def test_blocked_and_rate_limited(self) -> None:
        self.check(self.fail_with(nzfetch.Blocked("bot challenge")), 4, "blocked")
        error = self.check(self.fail_with(nzfetch.RateLimited("slow down", retry_after="60")), 4, "blocked")
        self.assertEqual(error["retry_after"], "60")

    def test_outage_and_missing_page_differ(self) -> None:
        self.check(self.fail_with(nzfetch.FetchError("HTTP 503")), 5, "upstream_unavailable")
        self.check(self.fail_with(nzfetch.UnexpectedReply("HTTP 404")), 6, "schema_failure")
        self.check(self.fail_with(nzfetch.WrongPage("answered by the home page")), 6, "schema_failure")

    def test_changed_page_is_not_an_empty_answer(self) -> None:
        self.check(self.fail_with(b"<html><body>Under maintenance</body></html>"), 6, "schema_failure")

    def test_error_beside_page_data_is_not_success(self) -> None:
        mixed = self.REPLIES[self.FIRST_URL].replace(b'data-value="{', b'data-value="{&quot;error&quot;:&quot;download failed&quot;,', 1)
        self.assertNotEqual(mixed, self.REPLIES[self.FIRST_URL])
        self.assertEqual(self.fail_with(mixed)[0], 6)

    def test_unknown_option(self) -> None:
        self.check(ask({}, *self.ARGS, "--thecolab-invalid-option"), 2, "invalid_input")


