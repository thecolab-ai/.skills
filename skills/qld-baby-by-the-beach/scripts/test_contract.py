#!/usr/bin/env python3
"""Offline coverage, date checks, fee conflicts and upstream errors."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from smoke_test import DATES, FAQ, INDEX, NOW, PAGE, ROOT, fixture, trimmed
from contract_test import run_contract_test


def run(query, code, sources):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, trimmed(), redirect_stdout(out):
        clock.now.return_value = NOW
        with patch.object(cli.nzfetch, "fetch_text", side_effect=sources):
            assert cli.main([query, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    sources = [PAGE, FAQ, INDEX, DATES]
    info = run("Carseat", 0, sources)["meta"]
    assert info["paging_complete"] and info["total"] == 3 and info["returned"] == 2
    assert info["latest_data"].startswith("2026-04") and info["currency"] == "AUD" and info["source_url"] == cli.URL
    assert info["minimum_order_delivery"] == "$30" and info["faq_modified"].startswith("2025")
    assert run("capsule", 0, sources)["results"][0]["rates"]["12mths"] == "$300"
    run("missing", 2, [PAGE])
    run("", 2, [])
    run("--page", 2, [])
    for bad in ("", PAGE[:-10], PAGE.replace("$70", "$0"), PAGE.replace("3mths", "6mths"),
                PAGE.replace("not per night", "per night"), PAGE.replace("9 nights", "10 nights"),
                PAGE.replace("<html>", '<html><link rel="next">'), PAGE.replace("<td>$110.00</td>", ""),
                PAGE.replace("BEDDING", "LINEN"), PAGE.replace("for up to 2", "per seat")):
        run("cot", 6, [bad])
    for bad in ("", FAQ.replace("$30", "$20", 1), FAQ.replace("no minimum", "a minimum")):
        assert run("cot", 6, [PAGE, bad])["meta"]["source_url"] == cli.FAQ
    run("cot", 6, [PAGE, FAQ, INDEX.replace(cli.BASE, cli.BASE + "/changed")])
    for bad in ("", DATES.replace("faq", "faq2"), DATES.replace("2026", "2027")):
        run("cot", 6, [PAGE, FAQ, INDEX, bad])
    old = run("cot", 0, [PAGE, FAQ, INDEX, DATES.replace("2026", "2024")])
    assert "Stale" in old["meta"]["note"]
    for i in range(4):
        run("cot", 5, sources[:i] + [cli.nzfetch.FetchError("timeout")])
        run("cot", 4, sources[:i] + [cli.nzfetch.Blocked("403")])
        limited = cli.nzfetch.RateLimited("429", retry_after="20")
        assert run("cot", 4, sources[:i] + [limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
