#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-gazette."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from gazette_notices import (  # noqa: E402
    notice_type_codes,
    parse_notice,
    parse_search,
)

STAMP = "2026-07-19T00:00:00Z"


def _run_cli(argv: list[str], fetch_side_effect=None) -> tuple[int, str, str, mock.MagicMock]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "argv", ["cli.py", *argv]), \
            mock.patch.object(cli, "fetch", side_effect=fetch_side_effect) as mock_fetch, \
            redirect_stdout(out), redirect_stderr(err):
        rc = cli.main()
    return rc, out.getvalue(), err.getvalue(), mock_fetch


def _make_search_page(
    ids: list[str],
    *,
    next_href: str | None = None,
    extra_nav: str = "",
    date_html: str = "<span>15</span><span>Jul</span><span>2026</span>",
) -> str:
    rows = [
        (
            '<tr class="group">'
            f"<td>{date_html}</td>"
            f'<td><a href="/notice/id/{nid}"><span>Title for {nid}</span></a></td>'
            "<td>Government Departments</td>"
            "<td><span>Public Service Act</span></td>"
            "</tr>"
        )
        for nid in ids
    ]
    nav = f'<a class="next" href="{next_href}">Next &raquo;</a>' if next_href else ""
    return f"<table>{''.join(rows)}</table>{nav}{extra_nav}"


def test_parse_notice_flat_and_nested_divs() -> None:
    flat_html = (FIXTURES / "notice.html").read_text(encoding="utf-8")
    flat = parse_notice(flat_html, "https://gazette.govt.nz/notice/id/2003-md644", STAMP)
    assert flat["id"] == "2003-md644", flat
    assert flat["published_on"] == "2003-01-30", flat
    assert "Meeting of Creditors" in flat["text"], flat
    assert flat["related_notices"][0]["id"] == "2003-md600", flat

    nested_html = (FIXTURES / "notice_nested.html").read_text(encoding="utf-8")
    nested = parse_notice(nested_html, "https://gazette.govt.nz/notice/id/2026-go1234", STAMP)
    assert nested["id"] == "2026-go1234", nested
    assert nested["published_on"] == "2026-07-05", nested
    assert nested["issuing_authority"] == "Ministry of Justice", nested
    for expected in ("Opening paragraph.", "Second line.", "Schedule item A", "Value 1", "Closing paragraph."):
        assert expected in nested["text"], (expected, nested["text"])
    assert nested["related_notices"] == [
        {
            "id": "2025-go9999",
            "relationship_text": "amends",
            "context": "This notice amends Gazette notice 2025-go9999.",
        }
    ], nested["related_notices"]

    unclosed_html = nested_html.replace("  </div>\n </div>\n</div><footer>", " </div>\n<footer>")
    try:
        parse_notice(unclosed_html, "https://gazette.govt.nz/notice/id/2026-go1234", STAMP)
        raise AssertionError("expected ValueError on unclosed content <div>")
    except ValueError:
        pass


def test_date_drift_fails_closed_and_valid_dates_pass() -> None:
    drift_html = (FIXTURES / "notice_date_drift.html").read_text(encoding="utf-8")
    try:
        parse_notice(drift_html, "https://gazette.govt.nz/notice/id/2026-go1234", STAMP)
        raise AssertionError("expected ValueError on drifted notice date")
    except ValueError:
        pass

    rc, out, err, _ = _run_cli(["notice", "2026-go1234", "--json"], fetch_side_effect=lambda _u: drift_html)
    assert rc == 6, (rc, out, err)
    assert out == "", out
    assert json.loads(err)["error"] == "invalid_input_or_source_schema", err

    for bad_date_dd in (
        "<span>15</span><span>Foo</span><span>2026</span>",
        "<span>31</span><span>Feb</span><span>2026</span>",
        "15 July 2026",
        "",
    ):
        mutated = drift_html.replace('<time datetime="2026-07-15">2026-07-15</time>', bad_date_dd)
        try:
            parse_notice(mutated, "https://gazette.govt.nz/notice/id/2026-go1234", STAMP)
            raise AssertionError(f"expected ValueError for bad date {bad_date_dd!r}")
        except ValueError:
            pass

    # Partial date drift in search results must fail closed rather than silently dropping rows.
    valid_row = (
        '<tr class="group">'
        "<td><span>01</span><span>DEC</span><span>2025</span></td>"
        '<td><a href="/notice/id/2025-go100"><span>Valid Row</span></a></td>'
        "<td>Government Departments</td><td><span>Act</span></td>"
        "</tr>"
    )
    drifted_row = (
        '<tr class="group">'
        "<td><time>2025-12-02</time></td>"
        '<td><a href="/notice/id/2025-go101"><span>Drifted Row</span></a></td>'
        "<td>Government Departments</td><td><span>Act</span></td>"
        "</tr>"
    )
    try:
        parse_search(f"<table>{valid_row}{drifted_row}</table>", cli.SEARCH_URL, STAMP)
        raise AssertionError("expected ValueError on search row with drifted date")
    except ValueError:
        pass

    # Valid neighbouring date (uppercase month, zero-padded day) passes cleanly.
    ok_rows = parse_search(f"<table>{valid_row}</table>", cli.SEARCH_URL, STAMP)
    assert ok_rows[0]["published_on"] == "2025-12-01", ok_rows

    # Legitimate zero results vs drifted blank HTML.
    empty_html = (FIXTURES / "search_empty.html").read_text(encoding="utf-8")
    assert parse_search(empty_html, cli.SEARCH_URL, STAMP) == []
    try:
        parse_search("<html><body>Unexpected layout</body></html>", cli.SEARCH_URL, STAMP)
        raise AssertionError("expected ValueError on drifted blank search HTML")
    except ValueError:
        pass


def test_notice_id_validation() -> None:
    notice_html = (FIXTURES / "notice.html").read_text(encoding="utf-8")
    valid_cases = {
        "2003-md644": "2003-md644",
        "2025-go1234": "2025-go1234",
        "2024-au5678": "2024-au5678",
        "2026-vr123": "2026-vr123",
        "2025-gs1234": "2025-gs1234",
        "2025-dl123": "2025-dl123",
        "2025-sl9": "2025-sl9",
        "2025-abcd42": "2025-abcd42",
        "2025-GO1234": "2025-go1234",
        "https://gazette.govt.nz/notice/id/2025-go1234": "2025-go1234",
        "https://gazette.govt.nz/notice/id/2025-go1234/": "2025-go1234",
    }
    for raw, expected in valid_cases.items():
        rc, out, err, mock_fetch = _run_cli(["notice", raw, "--json"], fetch_side_effect=lambda _u: notice_html)
        assert rc == 0, (raw, rc, err)
        mock_fetch.assert_called_once_with(f"https://gazette.govt.nz/notice/id/{expected}")
        assert json.loads(out)["data"]["source_url"] == f"https://gazette.govt.nz/notice/id/{expected}"

    invalid_ids = (
        "2025-go1234?foo=bar",
        "2025-go1234#frag",
        "..",
        "../2025-go1234",
        "2025-go1234/pdf",
        "2025-go1234/",
        "2025-go1234 ",
        " 2025-go1234",
        "2025-go1234\n",
        "https://evil.example/notice/id/2025-go1234",
        "https://gazette.govt.nz/notice/id/2025-go1234?x=1",
        "https://gazette.govt.nz/notice/id/2025-go1234//",
        "",
        "not-an-id",
        "2025-g1",
        "2025-go",
        "٢٠٢٥-go1234",
    )
    for bad_id in invalid_ids:
        rc, out, err, mock_fetch = _run_cli(["notice", bad_id, "--json"])
        assert rc == 2, (bad_id, rc, out, err)
        assert out == "", (bad_id, out)
        assert json.loads(err)["error"] == "invalid_input", (bad_id, err)
        mock_fetch.assert_not_called()


def test_search_pagination_and_limit_bounds() -> None:
    for bad_limit in ("0", "-1", "101"):
        rc, out, err, mock_fetch = _run_cli(["latest", "--limit", bad_limit, "--json"])
        assert rc == 2, (bad_limit, rc, out, err)
        assert json.loads(err)["error"] == "invalid_input", (bad_limit, err)
        mock_fetch.assert_not_called()

    # Single-page search fixture fetches exactly once even when --limit 100.
    single_html = (FIXTURES / "search.html").read_text(encoding="utf-8")
    assert notice_type_codes(single_html)["land notices"] == "ln"
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "100", "--json"], fetch_side_effect=lambda _u: single_html)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 1
    assert len(json.loads(out)["data"]) == 1

    # Multi-page search: 20 + 20 + 15 = 55 records across 3 pages.
    base = "https://gazette.govt.nz/home/search?sortField=publish_date&sortOrder=desc"
    pages = {
        base: _make_search_page(
            [f"2026-go{1000 + i}" for i in range(20)],
            next_href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=20",
        ),
        f"{base}&start=20": _make_search_page(
            [f"2026-go{1000 + i}" for i in range(20, 40)],
            next_href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=40",
        ),
        f"{base}&start=40": _make_search_page(
            [f"2026-go{1000 + i}" for i in range(40, 55)],
            next_href=None,
        ),
    }

    # --limit 10 stops after page 1.
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "10", "--json"], fetch_side_effect=pages.__getitem__)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 1
    assert len(json.loads(out)["data"]) == 10

    # --limit 50 paginates across 3 pages and returns 50 unique records.
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "50", "--json"], fetch_side_effect=pages.__getitem__)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 3
    rows_50 = json.loads(out)["data"]
    assert len(rows_50) == 50
    assert len({r["id"] for r in rows_50}) == 50

    # --limit 100 fetches all 3 pages and stops cleanly at 55 records.
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "100", "--json"], fetch_side_effect=pages.__getitem__)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 3
    assert len(json.loads(out)["data"]) == 55

    # Duplicate-ID overlap across pages deduplicates; all-duplicate page stops pagination.
    dup_pages = {
        base: _make_search_page(
            ["2026-go1", "2026-go2"],
            next_href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=2",
        ),
        f"{base}&start=2": _make_search_page(
            ["2026-go2", "2026-go3"],
            next_href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=4",
        ),
        f"{base}&start=4": _make_search_page(
            ["2026-go1", "2026-go2"],
            next_href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=6",
        ),
    }
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "10", "--json"], fetch_side_effect=dup_pages.__getitem__)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 3
    assert [r["id"] for r in json.loads(out)["data"]] == ["2026-go1", "2026-go2", "2026-go3"]

    # Numbered start= links without explicit class="next" still paginate, and disallowed hosts are ignored.
    numbered_pages = {
        base: _make_search_page(
            ["2026-go1", "2026-go2"],
            extra_nav='<a href="https://evil.example/home/search?start=2" rel="next">Next</a>'
                      '<a href="/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start=2">2</a>',
        ),
        f"{base}&start=2": _make_search_page(["2026-go3", "2026-go4"], next_href=None),
    }
    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "10", "--json"], fetch_side_effect=numbered_pages.__getitem__)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == 2
    assert [r["id"] for r in json.loads(out)["data"]] == ["2026-go1", "2026-go2", "2026-go3", "2026-go4"]

    # Safe page cap (MAX_SEARCH_PAGES) bounds unbounded pagination.
    def infinite_pages(url: str) -> str:
        start = int(url.split("start=")[1]) if "start=" in url else 0
        return _make_search_page(
            [f"2026-go{start + i}" for i in range(5)],
            next_href=f"/home/search?sortField=publish_date&amp;sortOrder=desc&amp;start={start + 5}",
        )

    rc, out, err, mock_fetch = _run_cli(["latest", "--limit", "100", "--json"], fetch_side_effect=infinite_pages)
    assert rc == 0, (rc, err)
    assert mock_fetch.call_count == cli.MAX_SEARCH_PAGES
    assert len(json.loads(out)["data"]) == cli.MAX_SEARCH_PAGES * 5


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_parse_notice_flat_and_nested_divs()
    test_date_drift_fails_closed_and_valid_dates_pass()
    test_notice_id_validation()
    test_search_pagination_and_limit_bounds()
    print("[PASS] nz-gazette nested-div, date-drift, notice-id, and pagination contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
