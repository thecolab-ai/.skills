#!/usr/bin/env python3
"""Deterministic repository contract test plus offline date-window checks."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402


def list_item(slug, day):
    # Synthetic row in the warnings-list markup the parser reads (live capture was HTTP 403).
    return (
        '<li class="search-results-semantic__result-item">'
        f'<h3><a href="/library/warnings-and-alerts/{slug}/">{slug.title()}</a></h3>'
        f"<p>Warning for {slug}</p>"
        f'<span class="search-results-semantic__date">{day}</span></li>'
    )


LIST_HTML = "<ul>" + "".join(
    list_item(slug, day)
    for slug, day in (
        ("new-year-2026", "1 January 2026"),
        ("year-end-2025", "31 December 2025"),
        ("mid-2025", "15 July 2025"),
        ("new-year-2025", "1 January 2025"),
        ("late-2024", "10 December 2024"),
    )
) + "</ul>"


def run_cli(argv, body):
    fetched = []

    def fake_fetch_text(url, **_kw):
        fetched.append(url)
        return body

    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["cli.py", *argv]), patch.object(cli.nzfetch, "fetch_text", fake_fetch_text), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main()
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), fetched


def date_window_checks():
    for until, want in (
        ("2025", ["year-end-2025", "mid-2025", "new-year-2025"]),
        ("2025-12-30", ["mid-2025", "new-year-2025"]),
        ("31/12/2025", ["year-end-2025", "mid-2025", "new-year-2025"]),
    ):
        code, out, _ = run_cli(["warnings", "list", "--since", "2025", "--until", until, "--json"], LIST_HTML)
        ids = [r["id"] for r in json.loads(out)["records"]]
        assert code == 0 and ids == want, (until, code, ids)
    print("[PASS] warnings list --until YYYY includes the whole year; explicit days unchanged")

    csv_body = "Date,Title,Content\n2025-07-15,T,C\n"
    for date_to, want in (("2025", "DateTo=2025-12-31"), ("2025-06-30", "DateTo=2025-06-30")):
        code, out, fetched = run_cli(
            ["warnings", "download", "--date-from", "2025", "--date-to", date_to, "--json"], csv_body
        )
        assert code == 0 and fetched and fetched[0].endswith(f"DateFrom=2025-01-01&{want}"), (date_to, fetched)
        assert json.loads(out)["meta"]["from"] == "2025-01-01"
    print("[PASS] warnings download --date-to YYYY requests through 31 December")


if __name__ == "__main__":
    date_window_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
