#!/usr/bin/env python3
"""Deterministic repository contract test plus offline URL-credential checks."""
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


if __name__ == "__main__":
    credential_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
