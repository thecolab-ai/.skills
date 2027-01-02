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


URL = "progressive-home-ownership-fund"
# Metadata, the fund statement, First Home Partner and 7 of the 23 providers, captured 2026-12-30.
PAGE = (FIXTURES / "progressive-home-ownership-excerpt.html").read_bytes()


def edited(old, new):
    assert old in PAGE.decode(), old
    return {URL: PAGE.decode().replace(old, new).encode()}


def main() -> int:
    live = {URL: PAGE}
    joined = edited("Habitat for Humanity Central Region Limited", "Habitat for Humanity (Northern/Southern Limited)")
    for term in ("Northern", "Southern", "Northern/Southern", "Northern Southern", "Limited"):
        code, data = ask(["providers", "--provider", term], joined)
        assert code == 0 and "Habitat for Humanity (Northern/Southern Limited)" in [r["provider"] for r in data["results"]], term
    code, data = ask(["providers"], live)
    assert code == 0 and len(data["results"]) == 7 and data["meta"]["latest_data"] == "2026-11-30" and not data["meta"]["partial"], data
    assert data["results"][0] == {"provider": "Bridge Housing Charitable Trust", "scheme": "Leasehold", "homes_contracted": 35, "homes_settled": 34,
                                  "locations": ["Cambridge", "Waipā", "Te Awamutu"]}, data["results"][0]
    assert data["meta"]["fund_statement"].startswith("This fund closed on 30 June 2024."), data["meta"]
    code, data = ask(["providers", "--area", "Hamilton City"], live)
    assert [(r["provider"], r["matched_locations"]) for r in data["results"]] == [
        ("Habitat for Humanity Central Region Limited", ["Hamilton"]), ("Habitat for Humanity New Zealand", ["Across New Zealand"]),
        ("Te Runanga o Kirikiriroa", ["Hamilton"])], data
    assert "for all of a provider's locations together" in " ".join(data["meta"]["warnings"])
    code, data = ask(["providers", "--area", "Auckland"], live)
    assert any("Flat Bush, Mangere" in line for line in data["meta"]["not_matched"]), data["meta"]
    print("[PASS] fixture providers, places, a nationwide provider and suburbs that the city name misses")

    rent = ask(["providers", "--scheme", "rent-to-buy"], live)[1]["results"]
    assert {"Rent to Own", "Shared Ownership and Rent to Buy"} <= {r["scheme"] for r in rent} and len(rent) == 5, rent
    zero = [r for r in rent if r["provider"].startswith("Whaakatu")][0]
    assert zero["homes_settled"] == 0 and zero["locations"] == ["Ōpōtiki"], zero
    code, data = ask(["providers", "--provider", "habitat", "--scheme", "leasehold"], live)
    assert code == 0 and data["results"] == [], data
    assert "No matching providers." in ask(["providers", "--provider", "habitat", "--scheme", "leasehold"], live, text=True)[1]
    for argv in (["providers", "--provider", "Zed"], ["providers", "--scheme", "gift"], ["providers", "--area", ""], ["other"]):
        assert ask(argv, live)[0] == 2, argv
    print("[PASS] schemes, a published zero, an empty match and refused values")

    row = ask(["first-home-partner"], live)[1]["results"][0]
    assert (row["homes_contracted"], row["homes_settled"]) == (1179, 1176) and "not accepting new applications" in row["page_says"], row
    print("[PASS] First Home Partner is kept apart")

    code, data = ask(["providers"], edited("<li>Number of homes settled: 34</li>", "<li>Number of homes settled: to be confirmed</li>"))
    assert code == 0 and data["results"][0]["homes_settled"] is None and data["meta"]["partial"], data
    assert "Bridge Housing Charitable Trust: homes_settled" in data["meta"]["warnings"][0], data["meta"]
    code, data = ask(["providers"], edited("<h3>Te Runanga o Kirikiriroa</h3>", "<h3>Another Trust</h3><h3>Te Runanga o Kirikiriroa</h3>"))
    assert code == 0 and len(data["results"]) == 7 and data["meta"]["skipped"] == ["Another Trust: no list of figures"], data["meta"]
    code, data = ask(["providers"], edited("(as at 30 November 2026)", ""))
    assert code == 0 and "latest_data" not in data["meta"] and "no longer gives a date" in data["meta"]["warnings"][-1], data["meta"]
    for old, new in (("is already helping", "has helped"), ("homes settled", "homes done")):
        assert ask(["providers"], edited(old, new))[0] == 6, old
    assert ask(["providers"], {URL: PAGE[:3000]})[0] == 5
    print("[PASS] a missing figure is null and named, never zero; a changed or cut-off page is an error")
    failure_checks(["providers"], URL)
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
