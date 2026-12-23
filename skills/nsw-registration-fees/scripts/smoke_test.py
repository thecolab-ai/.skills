#!/usr/bin/env python3
"""Check all NSW vehicle charges and both live pages."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def invoke(source, code=0, section="cars"):
    out = io.StringIO()
    args = [section, "--json"]
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.REGO, cli.CHECKS) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def exercise_fixtures():
    docs = json.loads(SAMPLE.read_text())
    reg, fees = docs["rego"], docs["inspection"]
    data = invoke(reg)
    assert data["meta"]["registration_fee"] == "$84 annually"
    assert data["results"][8]["Business use fee"] == "$2,083+$343"
    assert "3,565kg" in str(data["meta"]["notes"]) and "$100" in str(data["meta"]["notes"])
    assert invoke(reg, section="motorcycles")["results"][0]["Vehicle tax amount"] == "$87"
    assert invoke(reg, section="campers")["results"][1]["With 40% discount"] == "$94"
    assert "1500 kg" in str(invoke(reg, section="trailers")["meta"]["notes"])
    assert invoke(reg, section="transfer")["results"][1]["Amount"] == "$193"
    for section, price in (("pink", "$52"), ("blue", "$82")):
        data = invoke(fees, section=section)
        assert data["results"][0]["Total fee (inc. GST)"] == price
        assert data["meta"]["effective"] == "2026-07-01" and data["meta"]["source_url"] == cli.CHECKS
    assert invoke(fees, section="viiu")["results"][1]["Inspection fee"] == "N/A"
    assert invoke(reg.replace("2026-08-03", "2020-08-03"))["meta"]["warning"]
    invoke(reg, 2, "unknown")
    for old, new in (("</html>", ""), ("2026-08-03", "2099-01-01"), ("Business use fee", "Charge"),
                     ("+$343", ""), ("3,565kg", ""), ("<html>", '<html><a rel="next">')):
        invoke(reg.replace(old, new, 1), 6)
    invoke(fees.replace("pink slip", "blue slip"), 6, "pink")
    invoke(fees.replace("There is no fee", ""), 6, "viiu")
    invoke("", 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    exercise_fixtures()
    for url in (cli.REGO, cli.CHECKS):
        try:
            page = cli.nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1_000_000)
        except cli.nzfetch.FetchError as exc:
            print("[SKIP] network error", exc)
            break
        for section in cli.TABLES:
            if (section in cli.INSPECTIONS) == (url == cli.CHECKS):
                meta = cli.parse(page, section, {})["meta"]
                print("[PASS]", section, meta["total"], meta["latest_data"])
