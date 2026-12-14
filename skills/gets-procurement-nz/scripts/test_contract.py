#!/usr/bin/env python3
"""Deterministic repository contract and offline parser/error tests for gets-procurement-nz."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
FIXTURES_DIR = SKILL_DIR / "tests" / "fixtures"

sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SCRIPTS_DIR))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def build_xlsx(target: str, sheet_xml: str, *, include_sheet: bool = True, shared_strings: list[str] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Dashboard" sheetId="1" r:id="rId1"/></sheets>'
            "</workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="{target}"/>'
            "</Relationships>",
        )
        if shared_strings is not None:
            items = "".join(f"<si><t>{s}</t></si>" for s in shared_strings)
            zf.writestr(
                "xl/sharedStrings.xml",
                f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{items}</sst>',
            )
        if include_sheet:
            zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def run_cli_inprocess(argv: list[str]) -> tuple[int, str, str]:
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    code = 0
    with patch.object(sys, "argv", ["cli.py", *argv]):
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            try:
                cli.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
    return code, stdout_buf.getvalue(), stderr_buf.getvalue()


def assert_skill_error(fn, expected_code: int, label: str) -> None:
    try:
        fn()
    except cli.SkillError as exc:
        actual = getattr(exc, "code", None)
        assert actual == expected_code, f"{label}: expected exit code {expected_code}, got {actual!r} ({exc})"
    else:
        raise AssertionError(f"{label}: expected SkillError(code={expected_code}), but succeeded")


def test_redshield_and_fallback() -> None:
    redshield_html = (FIXTURES_DIR / "redshield_block.html").read_text(encoding="utf-8")
    redshield_bytes = redshield_html.encode("utf-8")
    index_html = (FIXTURES_DIR / "external_index.html").read_text(encoding="utf-8")
    rss_bytes = (FIXTURES_DIR / "rss_open_prolog.xml").read_bytes()

    # Direct parser RedShield classification -> exit 4
    assert_skill_error(lambda: cli.parse_rss_items(redshield_bytes), 4, "parse_rss_items RedShield")
    assert_skill_error(
        lambda: cli.parse_gets_list(redshield_html, "https://www.gets.govt.nz/ExternalIndex.htm", "open"),
        4,
        "parse_gets_list RedShield",
    )
    assert_skill_error(
        lambda: cli.parse_detail(redshield_html, "https://www.gets.govt.nz/ExternalTenderDetails.htm?id=35510966"),
        4,
        "parse_detail RedShield",
    )

    # Both ExternalRSSFeed.htm (HTTP 403 Blocked) and ExternalIndex.htm blocked -> exit 4
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.Blocked("HTTP 403")),
    ):
        code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
        assert code == 4, f"expected exit 4 when both RSS and ExternalIndex are blocked, got {code}: {err}"

    # Both return HTTP 200 RedShield HTML -> exit 4
    with (
        patch.object(cli.nzfetch, "fetch_bytes", return_value=(redshield_bytes, "text/html", cli.GETS_RSS_URL)),
        patch.object(cli.nzfetch, "fetch_text", return_value=redshield_html),
    ):
        code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
        assert code == 4, f"expected exit 4 on HTTP 200 RedShield pages, got {code}: {err}"

    # RSS blocked (HTTP 403) while ExternalIndex.htm succeeds -> fallback cleanly
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        patch.object(cli.nzfetch, "fetch_text", return_value=index_html) as mock_text,
    ):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--limit", "2", "--json"])
        assert code == 0, f"expected fallback exit 0, got {code}: {err}"
        payload = json.loads(out)
        assert payload["source_url"] == "https://www.gets.govt.nz/ExternalIndex.htm", payload
        assert payload.get("fallback_from") == cli.GETS_RSS_URL, payload
        assert len(payload["records"]) == 2
        assert payload["records"][0]["rfx_id"] == "35510966"
        assert payload["records"][1]["reference"] is None
        assert mock_text.call_args.kwargs.get("allowed_hosts") == cli.GETS_ALLOWED_HOSTS

    # RSS returns HTTP 200 RedShield HTML while ExternalIndex.htm succeeds -> fallback cleanly
    with (
        patch.object(cli.nzfetch, "fetch_bytes", return_value=(redshield_bytes, "text/html", cli.GETS_RSS_URL)),
        patch.object(cli.nzfetch, "fetch_text", return_value=index_html),
    ):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--limit", "2", "--json"])
        assert code == 0, f"expected fallback exit 0 after 200 RedShield RSS, got {code}: {err}"
        payload = json.loads(out)
        assert payload["source_url"] == "https://www.gets.govt.nz/ExternalIndex.htm"
        assert payload.get("fallback_from") == cli.GETS_RSS_URL

    # RSS blocked and ExternalIndex.htm returns empty/non-tender HTML -> fail closed exit 6
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        patch.object(cli.nzfetch, "fetch_text", return_value="<html><body><p>Maintenance</p></body></html>"),
    ):
        code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
        assert code == 6, f"expected exit 6 on empty ExternalIndex fallback HTML, got {code}: {err}"

    # Valid RSS with UTF-8 BOM + XML prolog + DOCTYPE works without fallback
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"\xef\xbb\xbf" + rss_bytes, "application/rss+xml", cli.GETS_RSS_URL)):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--limit", "2", "--json"])
        assert code == 0, f"expected RSS exit 0, got {code}: {err}"
        payload = json.loads(out)
        assert payload["source_url"] == cli.GETS_RSS_URL
        assert "fallback_from" not in payload
        assert len(payload["records"]) == 2
        assert payload["records"][0]["rfx_id"] == "901001"
        assert payload["records"][1]["reference"] is None

    # RateLimited -> exit 4; FetchError transport -> exit 5
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.RateLimited("HTTP 429", retry_after="30")),
        patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.RateLimited("HTTP 429", retry_after="30")),
    ):
        code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
        assert code == 4, f"expected exit 4 on RateLimited, got {code}: {err}"

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.FetchError("network error: timed out")):
        code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
        assert code == 5, f"expected exit 5 on FetchError transport, got {code}: {err}"

    print("[PASS] RedShield WAF classification and ExternalIndex.htm fallback")

STD_HEADERS = ["RFx ID", "Reference #", "Title", "Tender Type", "Close Date", "Organisation"]
STD_ROW = {
    "RFx ID": "35510966",
    "Reference #": "5380",
    "Title": '<a href="NZFSC/ExternalTenderDetails.htm?id=35510966">Synthetic Station Upgrade</a>',
    "Tender Type": '<abbr title="Request for Proposals">RFP</abbr>',
    "Close Date": "10:00 AM 15 Dec 2026",
    "Organisation": "Te Puni K&#333;kiri",
}


def build_index(headers: list[str] | None, rows: list[list[str]], header_tag: str = "th") -> str:
    head = ""
    if headers is not None:
        head = "<thead><tr>" + "".join(f"<{header_tag}>{h}</{header_tag}>" for h in headers) + "</tr></thead>"
    body = "".join("<tr class=\"tender\">" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<html><body><table id="treetbl" class="treetbl">{head}<tbody>{body}</tbody></table></body></html>'


def run_open_fallback(index_html: str, extra: list[str] | None = None) -> tuple[int, str, str]:
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        patch.object(cli.nzfetch, "fetch_text", return_value=index_html),
    ):
        return run_cli_inprocess(["tenders", "list", "--status", "open", "--json", *(extra or [])])


def test_external_index_header_mapping() -> None:
    """ExternalIndex.htm fallback maps columns by header label and fails closed on drift (review #485)."""
    expected = {
        "rfx_id": "35510966",
        "reference": "5380",
        "title": "Synthetic Station Upgrade",
        "tender_type": "RFP",
        "close_date": "10:00 AM 15 Dec 2026",
        "organisation": "Te Puni K\u014dkiri",
        "url": "https://www.gets.govt.nz/NZFSC/ExternalTenderDetails.htm?id=35510966",
    }

    failures: list[str] = []
    cases = 0

    def case(fn, *args, **kwargs) -> None:
        nonlocal cases
        cases += 1
        try:
            fn(*args, **kwargs)
        except (AssertionError, cli.SkillError, KeyError, IndexError, ValueError) as exc:
            failures.append(f"{type(exc).__name__}: {exc}")

    def assert_parses(headers: list[str], label: str, header_tag: str = "th", row_keys: list[str] | None = None) -> None:
        keys = row_keys or headers
        html_doc = build_index(headers, [[STD_ROW[k] for k in keys]], header_tag=header_tag)
        code, out, err = run_open_fallback(html_doc)
        assert code == 0, f"{label}: expected exit 0, got {code}: {err}"
        payload = json.loads(out)
        assert payload.get("fallback_from") == cli.GETS_RSS_URL, (label, payload)
        assert len(payload["records"]) == 1, (label, payload)
        record = payload["records"][0]
        for key, value in expected.items():
            assert record[key] == value, f"{label}: {key}={record[key]!r}, expected {value!r}"

    # Reordered columns (Organisation and Close Date swapped) map correctly by header.
    swapped = ["RFx ID", "Reference #", "Title", "Tender Type", "Organisation", "Close Date"]
    case(assert_parses, swapped, "reordered columns")
    # Fully shuffled columns, td-tagged header cells, case/spacing variants.
    shuffled = ["Organisation", "Close Date", "Title", "RFx ID", "Tender Type", "Reference #"]
    case(assert_parses, shuffled, "shuffled columns")
    case(assert_parses, shuffled, "td header cells", header_tag="td")
    case(
        assert_parses,
        ["  rfx id ", "REFERENCE", "Title", "Tender  Type", "Organisation", "Close Date"],
        "label case/spacing variants",
        row_keys=["RFx ID", "Reference #", "Title", "Tender Type", "Organisation", "Close Date"],
    )
    # Standard order still parses.
    case(assert_parses, STD_HEADERS, "standard order")

    std_cells = [STD_ROW[k] for k in STD_HEADERS]
    fail_cases = [
        (
            "extra Region column",
            build_index(
                ["RFx ID", "Reference #", "Title", "Region", "Tender Type", "Close Date", "Organisation"],
                [std_cells[:3] + ["Auckland"] + std_cells[3:]],
            ),
        ),
        (
            "renamed headers",
            build_index(["Tender No", "Ref", "Name", "Kind", "Deadline", "Buyer"], [std_cells]),
        ),
        ("no header row", build_index(None, [std_cells])),
        ("empty treetbl (header only)", build_index(STD_HEADERS, [])),
        ("missing column", build_index(STD_HEADERS[:4] + STD_HEADERS[5:], [std_cells[:4] + std_cells[5:]])),
        ("duplicate column", build_index(STD_HEADERS[:5] + ["Close Date"], [std_cells])),
        ("row wider than header", build_index(STD_HEADERS, [std_cells + ["Auckland"]])),
        ("row narrower than header", build_index(STD_HEADERS, [std_cells[:5]])),
        ("unrelated HTML", "<html><body><h1>Down for maintenance</h1></body></html>"),
        ("empty body", ""),
    ]

    def assert_fails_closed(label: str, html_doc: str) -> None:
        code, out, err = run_open_fallback(html_doc)
        assert code == 6, f"{label}: expected exit 6, got {code}: {out[:200]}{err}"
        assert "Traceback" not in err, f"{label}: traceback leaked: {err}"

    for label, html_doc in fail_cases:
        case(assert_fails_closed, label, html_doc)

    # Realistic 4-row table: entities, macrons, multi-line whitespace, [None]/empty refs,
    # spaced attributes, root-relative and query-string hrefs.
    realistic = """<html><body><table id = "treetbl" class = "treetbl">
<tr><th>RFx ID</th><th>Reference #</th><th>Title</th><th>Tender Type</th><th>Close Date</th><th>Organisation</th></tr>
<tr class = "tender"><td>30000001</td><td>A&amp;B-1</td>
<td><a href = "/MBIE/ExternalTenderDetails.htm?id=30000001">
   Roads &amp;
   Bridges</a></td><td>RFP</td><td>10:00 AM 15 Dec 2026</td><td>Te Puni K&#333;kiri</td></tr>
<tr class="tender"><td>30000002</td><td>[None]</td><td><a href="ExternalTenderDetails.htm?id=30000002&amp;foo=bar">&quot;Quoted&quot; &lt;title&gt;</a></td><td>RFQ</td><td>11:00 AM 16 Dec 2026</td><td>Waka Kotahi</td></tr>
<tr class="tender"><td>30000003</td><td></td><td><a href="HNZ/ExternalTenderDetails.htm?id=30000003">M\u0101ori Health Services</a></td><td>RFT</td><td>12:00 PM 17 Dec 2026</td><td>Health NZ</td></tr>
<tr class="tender"><td>30000004</td><td>R-4</td><td><a href="ExternalTenderDetails.htm?id=30000004">Fourth</a></td><td>ROI</td><td>1:00 PM 18 Dec 2026</td><td>[None]</td></tr>
</table></body></html>"""

    def check_realistic() -> None:
        code, out, err = run_open_fallback(realistic)
        assert code == 0, f"realistic table: expected exit 0, got {code}: {err}"
        payload = json.loads(out)
        assert payload.get("fallback_from") == cli.GETS_RSS_URL, payload
        records = payload["records"]
        assert [r["rfx_id"] for r in records] == ["30000001", "30000002", "30000003", "30000004"], records
        assert records[0]["reference"] == "A&B-1" and records[0]["title"] == "Roads & Bridges", records[0]
        assert records[0]["organisation"] == "Te Puni K\u014dkiri", records[0]
        assert records[0]["url"] == "https://www.gets.govt.nz/MBIE/ExternalTenderDetails.htm?id=30000001", records[0]
        assert records[1]["reference"] is None and records[1]["title"] == '"Quoted" <title>', records[1]
        assert records[1]["url"] == "https://www.gets.govt.nz/ExternalTenderDetails.htm?id=30000002&foo=bar", records[1]
        assert records[2]["reference"] is None and records[2]["title"] == "M\u0101ori Health Services", records[2]
        assert records[3]["organisation"] is None and records[3]["close_date"] == "1:00 PM 18 Dec 2026", records[3]

    case(check_realistic)

    def check_unreachable() -> None:
        # Index unreachable after RSS block -> transport exit 5, no traceback.
        with (
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
            patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.FetchError("network error: connection refused")),
        ):
            code, _out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--json"])
            assert code == 5, f"index unreachable: expected exit 5, got {code}: {err}"

    case(check_unreachable)

    def check_page_two() -> None:
        # --page 2 of open reads ExternalIndex.htm directly; reordered columns still map by header.
        with patch.object(cli.nzfetch, "fetch_text", return_value=build_index(swapped, [[STD_ROW[k] for k in swapped]])):
            code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--page", "2", "--json"])
            assert code == 0, err
            record = json.loads(out)["records"][0]
            assert record["organisation"] == expected["organisation"] and record["close_date"] == expected["close_date"], record

    case(check_page_two)

    if failures:
        raise AssertionError(f"ExternalIndex header mapping: {len(failures)}/{cases} cases failed: " + " | ".join(failures))
    print(f"[PASS] ExternalIndex.htm header-mapped columns and fail-closed header drift ({cases} cases)")


def test_keyword_filter_before_limit() -> None:
    rss_bytes = (FIXTURES_DIR / "rss_open_prolog.xml").read_bytes()
    index_html = (FIXTURES_DIR / "external_index.html").read_text(encoding="utf-8")

    # RSS: matching tender is item #3; --limit 1 must still find it
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(rss_bytes, "application/rss+xml", cli.GETS_RSS_URL)):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--keyword", "bridge", "--limit", "1", "--json"])
        assert code == 0, err
        records = json.loads(out)["records"]
        assert len(records) == 1 and records[0]["rfx_id"] == "901003", records

    # ExternalIndex.htm fallback: matching tender is row #3; --limit 1 must still find it
    with (
        patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        patch.object(cli.nzfetch, "fetch_text", return_value=index_html),
    ):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "open", "--keyword", "hospital", "--limit", "1", "--json"])
        assert code == 0, err
        records = json.loads(out)["records"]
        assert len(records) == 1 and records[0]["rfx_id"] == "35532440", records

    # HTML-backed status (closed): matching tender is row #3; --limit 1 must still find it
    with patch.object(cli.nzfetch, "fetch_text", return_value=index_html):
        code, out, err = run_cli_inprocess(["tenders", "list", "--status", "closed", "--keyword", "hospital", "--limit", "1", "--json"])
        assert code == 0, err
        records = json.loads(out)["records"]
        assert len(records) == 1 and records[0]["rfx_id"] == "35532440", records

    print("[PASS] tenders list --keyword filters before --limit truncation")


def test_tender_get_allowlist_and_fail_closed() -> None:
    bad_urls = [
        "https://evil.example/ExternalTenderDetails.htm?id=123456",
        "http://www.gets.govt.nz/ExternalTenderDetails.htm?id=123456",
        "https://user:pass@www.gets.govt.nz/ExternalTenderDetails.htm?id=123456",
        "https://www.gets.govt.nz:8443/ExternalTenderDetails.htm?id=123456",
        "file:///etc/passwd",
        "https://catalogue.data.govt.nz/api/3/action/package_show",
    ]
    for bad_url in bad_urls:
        with patch.object(cli.nzfetch, "fetch_text") as mock_fetch:
            code, _out, err = run_cli_inprocess(["tender", "get", bad_url, "--json"])
            assert code == 7, f"expected exit 7 for {bad_url!r}, got {code}: {err}"
            assert not mock_fetch.called, f"network was called for rejected URL {bad_url!r}"

    # Empty / error HTML fails closed with exit 6
    for empty_doc in ["", "<html><body></body></html>", "<html><head><title>404</title></head><body>Not found</body></html>"]:
        with patch.object(cli.nzfetch, "fetch_text", return_value=empty_doc) as mock_fetch:
            code, _out, err = run_cli_inprocess(["tender", "get", "35510966", "--json"])
            assert code == 6, f"expected exit 6 for empty/error detail HTML, got {code}: {err}"
            assert mock_fetch.call_args.kwargs.get("allowed_hosts") == cli.GETS_ALLOWED_HOSTS

    # PR #331 overview boundary preserved
    detail = cli.parse_detail(
        '<span class="legend">Overview</span><p>Inspect the bridge.</p>'
        '<span class="legend">RFx Outcome</span><p>Awarded to Example Ltd.</p>',
        "https://www.gets.govt.nz/ExternalTenderDetails.htm?id=123456",
    )
    assert detail["overview"] == "Inspect the bridge.", detail["overview"]
    assert detail["rfx_id"] == "123456"

    print("[PASS] tender get allowlist enforcement, empty-HTML fail-closed, and PR #331 overview boundary")


def test_datasets_sources_ckan_errors() -> None:
    # Blocked -> exit 4
    with patch.object(cli.nzfetch, "fetch_json", side_effect=cli.nzfetch.Blocked("bot-challenge")):
        code, _out, err = run_cli_inprocess(["datasets", "sources", "--json"])
        assert code == 4, f"expected exit 4 when CKAN is blocked, got {code}: {err}"

    # Transport error -> exit 5
    with patch.object(cli.nzfetch, "fetch_json", side_effect=cli.nzfetch.FetchError("network error: timed out")):
        code, _out, err = run_cli_inprocess(["datasets", "sources", "--json"])
        assert code == 5, f"expected exit 5 when CKAN transport fails, got {code}: {err}"

    # Schema / invalid JSON / success=false -> exit 6
    for bad_side_effect in [
        cli.nzfetch.FetchError("invalid JSON from https://catalogue.data.govt.nz/..."),
        lambda *a, **kw: {"success": False, "error": {"message": "Not found"}},
        lambda *a, **kw: {"success": True, "result": "unexpected"},
    ]:
        with patch.object(cli.nzfetch, "fetch_json", side_effect=bad_side_effect):
            code, _out, err = run_cli_inprocess(["datasets", "sources", "--json"])
            assert code == 6, f"expected exit 6 on invalid CKAN payload, got {code}: {err}"

    # Valid CKAN response -> exit 0 and allowed_hosts passed
    valid_ckan = {
        "success": True,
        "result": {
            "resources": [
                {
                    "name": "Award notices CSV",
                    "format": "CSV",
                    "url": "https://www.mbie.govt.nz/assets/Data-Files/NZGPP-GETS-Open-Data/awards.csv",
                    "id": "res-1",
                    "mimetype": "text/csv",
                }
            ]
        },
    }
    with patch.object(cli.nzfetch, "fetch_json", return_value=valid_ckan) as mock_json:
        code, out, err = run_cli_inprocess(["datasets", "sources", "--json"])
        assert code == 0, err
        payload = json.loads(out)
        assert payload["ckan_error"] is None
        assert any(s.get("resource_id") == "res-1" for s in payload["sources"])
        assert mock_json.call_args.kwargs.get("allowed_hosts") == cli.CKAN_ALLOWED_HOSTS

    print("[PASS] datasets sources CKAN error classification and valid parsing")


def test_nested_table_parser() -> None:
    nested_html = (FIXTURES_DIR / "nested_table.html").read_text(encoding="utf-8")
    records = cli.parse_gets_list(nested_html, "https://www.gets.govt.nz/ExternalIndex.htm", "open")
    assert len(records) == 1, f"expected 1 tender row from nested_table.html, got {records}"
    rec = records[0]
    assert rec["rfx_id"] == "44455566", rec
    assert rec["reference"] == "REF-900", rec
    assert rec["title"] == "Harbour Bridge Strengthening", rec
    assert rec["tender_type"] == "RFP", rec
    assert rec["close_date"] == "31 Jul 2026", rec
    assert rec["organisation"] == "Example Infrastructure Agency", rec
    assert rec["url"] == "https://www.gets.govt.nz/NZFSC/ExternalTenderDetails.htm?id=44455566", rec

    print("[PASS] TableHTMLParser nested tables")


def test_xlsx_targets_and_non_finite() -> None:
    valid_sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1">'
        '<c r="C1"><v>43921</v></c>'
        '<c r="D1"><v>1250000.5</v></c>'
        '<c r="E1"><v>42</v></c>'
        "</row>"
        "</sheetData></worksheet>"
    )
    for target in (
        "/xl/worksheets/sheet1.xml",
        "xl/worksheets/sheet1.xml",
        "worksheets/sheet1.xml",
        "./worksheets/sheet1.xml",
        "../xl/worksheets/sheet1.xml",
    ):
        wb = build_xlsx(target, valid_sheet)
        rows = cli.read_xlsx_rows(wb, "Dashboard")
        assert len(rows) == 1 and rows[0]["C"] == "43921" and rows[0]["D"] == "1250000.5", (target, rows)

    # Full ssc summary with /xl/worksheets/sheet1.xml
    wb = build_xlsx("/xl/worksheets/sheet1.xml", valid_sheet)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(wb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", cli.SSC_DASHBOARD_URL)):
        code, out, err = run_cli_inprocess(["ssc", "summary", "--json"])
        assert code == 0, err
        payload = json.loads(out)
        assert payload["key_figures"] == [
            {"reporting_period": "2020-03-31", "total_contracts_value": 1250000.5, "contracts": 42}
        ], payload

    # Corrupt zip / missing sheet / path traversal -> exit 6
    assert_skill_error(lambda: cli.read_xlsx_rows(b"not a zip", "Dashboard"), 6, "corrupt zip")
    assert_skill_error(
        lambda: cli.read_xlsx_rows(build_xlsx("/xl/worksheets/sheet1.xml", valid_sheet, include_sheet=False), "Dashboard"),
        6,
        "missing sheet XML",
    )
    assert_skill_error(
        lambda: cli.read_xlsx_rows(build_xlsx("../../etc/passwd", valid_sheet), "Dashboard"),
        6,
        "traversal target",
    )

    # Non-finite number in SSC workbook -> exit 6
    nan_sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="C1"><v>43921</v></c><c r="D1"><v>NaN</v></c><c r="E1"><v>42</v></c></row>'
        "</sheetData></worksheet>"
    )
    nan_wb = build_xlsx("/xl/worksheets/sheet1.xml", nan_sheet)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(nan_wb, "application/octet-stream", cli.SSC_DASHBOARD_URL)):
        code, _out, err = run_cli_inprocess(["ssc", "summary", "--json"])
        assert code == 6, f"expected exit 6 on NaN in SSC workbook, got {code}: {err}"

    # output_json rejects non-finite numbers
    assert_skill_error(lambda: cli.output_json({"v": float("nan")}), 6, "output_json NaN")
    assert_skill_error(lambda: cli.output_json({"v": float("inf")}), 6, "output_json Inf")

    print("[PASS] XLSX /xl/... targets, corrupt workbooks, and non-finite guards")


def test_cli_input_validation() -> None:
    invalid_cases = [
        ["tenders", "list", "--limit", "0"],
        ["tenders", "list", "--limit", "-5"],
        ["tenders", "list", "--page", "0"],
        ["tenders", "list", "--timeout", "0"],
        ["tenders", "search", "   "],
        ["tenders", "search", "roads", "--limit", "0"],
        ["awards", "--pages", "0"],
        ["awards", "--limit", "0"],
        ["tender", "get", "   "],
        ["tender", "get", "not-a-numeric-id"],
    ]
    for argv in invalid_cases:
        code, _out, err = run_cli_inprocess(argv)
        assert code == 2, f"expected exit 2 for {argv}, got {code}: {err}"

    print("[PASS] CLI positive-integer and input validation (exit 2)")


def run_fixture_tests() -> None:
    test_redshield_and_fallback()
    test_external_index_header_mapping()
    test_keyword_filter_before_limit()
    test_tender_get_allowlist_and_fail_closed()
    test_datasets_sources_ckan_errors()
    test_nested_table_parser()
    test_xlsx_targets_and_non_finite()
    test_cli_input_validation()


if __name__ == "__main__":
    try:
        run_fixture_tests()
    except (AssertionError, cli.SkillError, KeyError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
