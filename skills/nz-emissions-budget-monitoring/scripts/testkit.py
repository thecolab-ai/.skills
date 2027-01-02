"""Test helpers: rebuild small source files from trimmed fixtures, and answer fetches from a table instead of the network."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape, quoteattr

import common

SPREADSHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def build(sheets: dict[str, dict[str, dict[str, object]]]) -> bytes:
    """`sheets` is {sheet name: {row number: {column: value}}}, the same shape the reader returns."""
    out = io.BytesIO()
    strings: list[str] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        listed, linked = "", ""
        for position, (name, rows) in enumerate(sheets.items(), 1):
            listed += f'<sheet name={quoteattr(name)} sheetId="{position}" r:id="rId{position}"/>'
            linked += f'<Relationship Id="rId{position}" Target="worksheets/sheet{position}.xml"/>'
            body = ""
            for row, cells in rows.items():
                body += f'<row r="{row}">'
                for column, value in cells.items():
                    if isinstance(value, str) and value.startswith("#"):
                        body += f'<c r="{column}{row}" t="e"><v>{escape(value)}</v></c>'
                    elif isinstance(value, str):
                        strings.append(value)
                        body += f'<c r="{column}{row}" t="s"><v>{len(strings) - 1}</v></c>'
                    else:
                        body += f'<c r="{column}{row}"><v>{value!r}</v></c>'
                body += "</row>"
            archive.writestr(f"xl/worksheets/sheet{position}.xml", f'<worksheet xmlns="{SPREADSHEET}"><sheetData>{body}</sheetData></worksheet>')
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{SPREADSHEET}" xmlns:r="{OFFICE}"><sheets>{listed}</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{linked}</Relationships>")
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{SPREADSHEET}">' + "".join(f'<si><t xml:space="preserve">{escape(s)}</t></si>' for s in strings) + "</sst>")
    return out.getvalue()


@contextlib.contextmanager
def answers(table: dict[str, object]):
    """Serve every fetch from `table`: bytes, or an exception to raise. Any other address fails the test."""
    def fetch_bytes(url, **_):
        if url not in table:
            raise AssertionError(f"unexpected request: {url}")
        if isinstance(table[url], Exception):
            raise table[url]
        return table[url], "", url

    with mock.patch.object(common.nzfetch, "fetch_bytes", fetch_bytes):
        yield


def call(main, *arguments: str, table: dict[str, object]) -> tuple[int, dict]:
    """Run a command with --json against `table`: (exit code, printed JSON)."""
    out, err = io.StringIO(), io.StringIO()
    with answers(table), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([*arguments, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def text(main, *arguments: str, table: dict[str, object]) -> tuple[int, str]:
    """Run a command without --json: (exit code, printed text)."""
    out, err = io.StringIO(), io.StringIO()
    with answers(table), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(arguments))
    return code, out.getvalue() + err.getvalue()


def check_failures(main, *arguments: str, table: dict[str, object], first: str) -> None:
    """A source that blocks, times out, moves or changes must give an error, never an empty success. `first` is the first address asked for."""
    nzfetch = common.nzfetch
    gone = nzfetch.FetchError("HTTP 404")
    gone.status = 404
    cases = ((nzfetch.Blocked("HTTP 403"), 4, "blocked"), (nzfetch.RateLimited("HTTP 429", retry_after="60"), 4, "blocked"),
             (nzfetch.FetchError("timed out"), 5, "upstream_unavailable"), (gone, 6, "schema_failure"),
             (nzfetch.WrongPage("redirected"), 6, "schema_failure"), (b"<html><body>Down for maintenance</body></html>", 6, "schema_failure"))
    for reply, code, kind in cases:
        got, payload = call(main, *arguments, table={**table, first: reply})
        assert (got, payload["error"]["code"], payload["error"]["type"]) == (code, code, kind), (reply, payload)
        assert payload["results"] == [] and payload["meta"]["source_url"] and payload["meta"]["retrieved_at"].endswith("Z")
        if isinstance(reply, nzfetch.RateLimited):
            assert payload["error"]["retry_after"] == "60"


def check_bad_input(main, *cases: tuple[str, ...], table: dict[str, object]) -> None:
    """Each of these questions must be refused with exit 2."""
    for arguments in cases:
        code, payload = call(main, *arguments, table=table)
        assert code == 2 and payload["error"]["type"] == "invalid_input" and payload["results"] == [], (arguments, payload)


def live(*arguments: str) -> tuple[str, dict]:
    """Ask the real source once: ('ok', answer), ('skip', error) when it cannot be reached from here, or ('fail', error)."""
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *arguments, "--json"],
                          capture_output=True, text=True, timeout=240, check=False)
    if not done.stdout.strip():
        return "fail", {"message": done.stderr[-500:]}
    payload = json.loads(done.stdout)
    if "error" not in payload:
        return "ok", payload
    return ("skip" if payload["error"]["code"] in (4, 5) else "fail"), payload["error"]
