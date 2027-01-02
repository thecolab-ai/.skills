#!/usr/bin/env python3
"""Repository contract plus offline checks against trimmed real source files."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

import cli  # noqa: E402
import core  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = SKILL_DIR / "tests" / "fixtures"


def ask(argv, replies, text=False):
    """Run a command against saved replies: {url fragment: bytes or exception}. Returns (exit code, output)."""
    def fetch_bytes(url, **_kw):
        for fragment, reply in replies.items():
            if fragment in url:
                if isinstance(reply, Exception):
                    raise reply
                return reply, "application/octet-stream", url
        raise AssertionError(f"unexpected request: {url}")

    out, err = io.StringIO(), io.StringIO()
    with patch.object(core.nzfetch, "fetch_bytes", fetch_bytes), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv if text else [*argv, "--json"])
    if text:
        return code, out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    payload = json.loads(out.getvalue())
    assert "status" not in payload and isinstance(payload["results"], list)
    assert payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z")
    assert ("error" in payload) == bool(code), payload
    return code, payload


def failure_checks(argv, url):
    """A blocked, unreachable or missing source is an error with its own exit code, never an empty answer."""
    limited = core.nzfetch.RateLimited("HTTP 429", retry_after="120")
    unreachable, missing = core.nzfetch.FetchError("timed out"), core.nzfetch.UnexpectedReply("HTTP 404")
    for reply, expected in ((limited, 4), (core.nzfetch.Blocked("challenge"), 4), (unreachable, 5), (missing, 6)):
        code, payload = ask(argv, {url: reply})
        assert code == expected == payload["error"]["code"] and payload["results"] == [], payload
    assert ask(argv, {url: limited})[1]["error"]["retry_after"] == "120"
    code, output = ask(argv, {url: limited}, text=True)
    assert code == 4 and "retry after: 120" in output and "Traceback" not in output, output
    print("[PASS] blocked, unreachable and missing sources are errors, not empty answers")


URL = "accessing-sustaining-tenancies"
# Metadata, access text and three of the eleven regional lists, captured 2026-12-30.
PAGE = (FIXTURES / "sustaining-tenancies-excerpt.html").read_bytes()


def edited(old, new):
    assert old in PAGE.decode(), old
    return {URL: PAGE.decode().replace(old, new).encode()}


def main() -> int:
    live = {URL: PAGE}
    joined = edited("LinkPeople", "LinkPeople (Northern/Southern Limited)")
    for term in ("Northern", "Southern", "Northern/Southern", "Northern Southern", "Limited"):
        code, data = ask(["providers", "--provider", term], joined)
        assert code == 0 and "LinkPeople (Northern/Southern Limited)" in [r["provider"] for r in data["results"]], term
    code, data = ask(["providers"], live)
    assert code == 0 and len(data["results"]) == 15 and data["meta"]["latest_data"] == "2026-01-23" and not data["meta"]["partial"], data
    first = data["results"][0]
    assert (first["provider"], first["region"], first["service_areas"]) == ("LinkPeople", "Waikato", ["Hamilton"]), first
    rows = ask(["providers", "--area", "porirua city"], live)[1]["results"]
    assert [(r["provider"], r["service_areas"]) for r in rows] == [("Emerge Aotearoa", ["Lower Hutt", "Porirua"]), ("Wesley Community Action", ["Porirua"])], rows
    assert ask(["providers", "--area", "Taupo"], live)[1]["results"][0]["service_areas"] == ["Turangi", "Taupō"]
    print("[PASS] fixture providers, places and macrons")

    code, data = ask(["providers", "--area", "Wellington"], live)
    assert [r["provider"] for r in data["results"]] == ["DCM", "Kahungunu Whānau Services"], data
    assert "5 more entries sit under the regional heading 'Wellington'" in data["meta"]["warnings"][1], data["meta"]
    assert len(ask(["providers", "--region", "Wellington"], live)[1]["results"]) == 7
    code, data = ask(["providers", "--area", "Levin"], live)
    assert code == 0 and data["results"] == [] and "does not prove" in data["meta"]["warnings"][-1], data
    assert "No matching entries." in ask(["providers", "--area", "Levin"], live, text=True)[1]
    code, data = ask(["providers", "--area", "Hamilton", "--provider", "Emerge"], live)
    assert [r["region"] for r in data["results"]] == ["Waikato"], data
    print("[PASS] a town the page does not name is an empty answer with a note; other entries in the region are pointed to")

    for argv in (["providers", "--region", "Narnia"], ["providers", "--provider", "Nobody"], ["providers", "--area", " "], ["providers", "--town", "x"], []):
        code, data = ask(argv, live)
        assert code == 2 and data["error"]["type"] == "invalid_input", (argv, data)
    assert len(ask(["regions"], live)[1]["results"]) == 3
    access = ask(["access"], live)[1]["results"]
    assert "Tenants can refer themselves" in access[1]["text"], access
    print("[PASS] unknown values are refused; access text is the page's own")

    code, data = ask(["providers"], edited("<p>LinkPeople - Hamilton</p>", "<p>Call us for more</p>"))
    assert code == 0 and len(data["results"]) == 14 and data["meta"]["partial"], data
    assert data["meta"]["skipped"] == ["Waikato: Call us for more"] and data["meta"]["warnings"][0].startswith("INCOMPLETE"), data["meta"]
    for old, new in (("find-sustaining-tenancies-support-services", "moved"), ("details__content", "other")):
        assert ask(["providers"], edited(old, new))[0] == 6, old
    code, data = ask(["providers"], edited("dateModified", "date"))
    assert code == 0 and "latest_data" not in data["meta"] and "does not say when" in data["meta"]["warnings"][0], data["meta"]
    assert ask(["providers"], {URL: PAGE[:2000]})[0] == 5
    print("[PASS] one odd line is skipped and named; a changed or cut-off page is an error")
    failure_checks(["providers"], URL)
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
