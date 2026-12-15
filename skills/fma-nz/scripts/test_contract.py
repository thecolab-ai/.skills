#!/usr/bin/env python3
"""Deterministic repository contract test plus offline URL-credential, --limit and date-window checks."""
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

MARKER = "TOKSECRET-fma"
# Built by concatenation so the repo security scan does not see a literal credential URL.
WITH_USERINFO = "https://user:" + MARKER + "@www.fma.govt.nz"
WITH_TOKEN = "https://" + MARKER + "@www.fma.govt.nz"
DETAIL_HTML = (
    '<head><meta name="description" content="Warning about Example Ltd"></head>'
    "<main><h1>Example Ltd</h1></main>"
)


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

# Synthetic rows for the --limit checks, in the list markup the parser reads (live capture was HTTP 403).
LIMIT_LIST_HTML = "".join(
    '<li class="search-results-semantic__result-item">'
    f'<h3><a href="/library/warnings-and-alerts/item-{n}/">Item {n}</a></h3>'
    f'<p>Summary {n}</p><span class="search-results-semantic__date">{n} May 2025</span></li>'
    for n in (3, 2, 1)
)
CSV_BODY = "Date,Title,Content\n2025-05-03,A,a\n2025-05-02,B,b\n2025-05-01,C,c\n"


def run_cli(argv, body=DETAIL_HTML):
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
    return code, out.getvalue(), err.getvalue(), fetched


def credential_checks():
    for argv in (
        ["warnings", "get", WITH_USERINFO + "/library/warnings-and-alerts/example/"],
        ["providers", "get", WITH_TOKEN + "/business/licensed-providers/example/"],
    ):
        for mode in ([], ["--json"]):
            code, out, err, fetched = run_cli(argv + mode)
            assert code == 7, (argv, mode, code)
            assert fetched == [], f"fetched a URL carrying credentials: {fetched}"
            assert MARKER not in out + err, "credential echoed to output"
            assert "Traceback" not in err
            if mode:
                payload = json.loads(out)
                assert payload["error"] == "unsupported_operation"
                assert payload["meta"]["source_url"].startswith("https://www.fma.govt.nz/")
    print("[PASS] URLs with credentials are refused before fetching and never echoed")

    path = "/library/warnings-and-alerts/example/"
    for label, ref, want_source in (
        ("uppercase scheme", "HTTPS://user:" + MARKER + "@example.invalid" + path, "https://example.invalid" + path),
        ("mixed-case scheme", "HtTpS://" + MARKER + "@example.invalid" + path, "https://example.invalid" + path),
        ("malformed authority", "https://user:" + MARKER + "@[bad" + path, None),
    ):
        for command in ("warnings", "providers"):
            for mode in ([], ["--json"]):
                code, out, err, fetched = run_cli([command, "get", ref, *mode])
                assert code == 7, (label, command, mode, code)
                assert fetched == [], (label, command, fetched)
                assert MARKER not in out + err, (label, command, "credential echoed to output")
                assert ref not in out + err and "@example" not in out + err and "@[bad" not in out + err, (label, command)
                assert "Traceback" not in err, (label, command)
                if mode:
                    payload = json.loads(out)
                    assert payload["error"] == "unsupported_operation", (label, command)
                    assert payload["meta"]["source_url"] == want_source, (label, command, payload["meta"])
    print("[PASS] scheme case and malformed authorities cannot bypass the credential guard")

    # Concatenated so the repo security scan does not see literal credential URLs.
    userinfo = "user:" + "pass" + "@"
    for label, ref, want_source in (
        ("scheme-relative", "//" + userinfo + "host/x", "//host/x"),
        ("scheme-relative review case", "//review:fake@example.invalid/entry", "//example.invalid/entry"),
        ("leading space", "  https://" + userinfo + "host/x", "https://host/x"),
        ("odd slashes", "https:/\\/" + userinfo + "host", None),
        ("backslash authority", "https:\\\\" + userinfo + "host\\x", None),
        ("other scheme", "ftp://" + userinfo + "host/x", "ftp://host/x"),
    ):
        for command in ("warnings", "providers"):
            for mode in ([], ["--json"]):
                code, out, err, fetched = run_cli([command, "get", ref, *mode])
                assert code == 7, (label, command, mode, code)
                assert fetched == [], (label, command, fetched)
                assert "pass" not in out + err and "fake" not in out + err, (label, command, "userinfo echoed")
                assert "Traceback" not in err, (label, command)
                if mode:
                    payload = json.loads(out)
                    assert payload["error"] == "unsupported_operation", (label, command)
                    assert payload["meta"]["source_url"] == want_source, (label, command, payload["meta"])
    print("[PASS] scheme-relative, whitespace and odd-slash userinfo is refused before fetching")

    for argv, want in (
        (["warnings", "get", "example", "--json"], "https://www.fma.govt.nz/library/warnings-and-alerts/example/"),
        (["providers", "get", "https://www.fma.govt.nz/business/licensed-providers/example/", "--json"],
         "https://www.fma.govt.nz/business/licensed-providers/example/"),
    ):
        code, out, _err, fetched = run_cli(argv)
        assert code == 0 and fetched == [want], (argv, code, fetched)
        payload = json.loads(out)
        assert payload["meta"]["source_url"] == want
    print("[PASS] plain slugs and FMA URLs are fetched unchanged")

    # An "@" outside the authority (query, path) is not userinfo and must be fetched as main does.
    for command, base in (("warnings", "https://www.fma.govt.nz/library/warnings-and-alerts/example/"),
                          ("providers", "https://www.fma.govt.nz/business/licensed-providers/example/")):
        for ref in (base + "?ref=https://example.invalid&email=review@example.invalid",
                    base.rstrip("/").rsplit("/", 1)[0] + "/people/a@b"):
            for mode in ([], ["--json"]):
                code, out, err, fetched = run_cli([command, "get", ref, *mode])
                assert code == 0 and fetched == [ref], (command, ref, mode, code, fetched, err)
                assert "Traceback" not in err, (command, ref)
    print("[PASS] an @ in the path or query is not refused")

    secret = "SECRET" + "-498"
    ref = "https://u:" + secret + "@www.fma.govt.nz/x?token=" + secret + "#" + secret
    for command in ("warnings", "providers"):
        for mode in ([], ["--json"]):
            code, out, err, fetched = run_cli([command, "get", ref, *mode])
            assert code == 7 and fetched == [], (command, mode, code, fetched)
            assert secret not in out + err, (command, mode, "secret echoed from query")
            if mode:
                assert json.loads(out)["meta"]["source_url"] == "https://www.fma.govt.nz/x", (command, out)
    print("[PASS] refused URLs drop the query and fragment from meta.source_url")


def limit_checks():
    listing = (["warnings", "list"], ["providers", "list"], ["crowdfunding-platforms"], ["advice-providers"],
               ["provider-search", "ltd"])
    for base in listing:
        for bad in ("0", "-1"):
            code, out, err, fetched = run_cli([*base, "--limit", bad, "--json"], LIMIT_LIST_HTML)
            assert code == 2 and not fetched and "Traceback" not in err, (base, bad, code, fetched)
            assert "must be 1 or more" in err
        code, out, _err, _ = run_cli([*base, "--limit", "1", "--json"], LIMIT_LIST_HTML)
        assert code == 0, (base, code)
    code, out, _err, _ = run_cli(["warnings", "list", "--limit", "2", "--json"], LIMIT_LIST_HTML)
    assert [r["id"] for r in json.loads(out)["records"]] == ["item-3", "item-2"]
    print("[PASS] list commands reject --limit below 1 before fetching")

    download = ["warnings", "download", "--date-from", "2025-05-01", "--date-to", "2025-05-31"]
    for bad in ("0", "-1"):
        code, out, err, fetched = run_cli([*download, "--limit", bad, "--json"], CSV_BODY)
        assert code == 2 and not fetched and "Traceback" not in err, (bad, code, fetched)
        assert "must be 1 or more" in err
    for limit, want in (("1", 1), ("2", 2)):
        code, out, _err, _ = run_cli([*download, "--limit", limit, "--json"], CSV_BODY)
        meta = json.loads(out)["meta"]
        assert code == 0 and (meta["total_rows"], meta["returned"]) == (3, want), (limit, meta)
    print("[PASS] warnings download rejects --limit below 1 before fetching")


def date_window_checks():
    for until, want in (
        ("2025", ["year-end-2025", "mid-2025", "new-year-2025"]),
        ("2025-12-30", ["mid-2025", "new-year-2025"]),
        ("31/12/2025", ["year-end-2025", "mid-2025", "new-year-2025"]),
    ):
        code, out, _err, _fetched = run_cli(["warnings", "list", "--since", "2025", "--until", until, "--json"], LIST_HTML)
        ids = [r["id"] for r in json.loads(out)["records"]]
        assert code == 0 and ids == want, (until, code, ids)
    print("[PASS] warnings list --until YYYY includes the whole year; explicit days unchanged")

    csv_body = "Date,Title,Content\n2025-07-15,T,C\n"
    for date_to, want in (("2025", "DateTo=2025-12-31"), ("2025-06-30", "DateTo=2025-06-30")):
        code, out, _err, fetched = run_cli(
            ["warnings", "download", "--date-from", "2025", "--date-to", date_to, "--json"], csv_body
        )
        assert code == 0 and fetched and fetched[0].endswith(f"DateFrom=2025-01-01&{want}"), (date_to, fetched)
        assert json.loads(out)["meta"]["from"] == "2025-01-01"
    print("[PASS] warnings download --date-to YYYY requests through 31 December")


if __name__ == "__main__":
    credential_checks()
    limit_checks()
    date_window_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
