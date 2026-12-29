#!/usr/bin/env python3
"""Offline NSW council flag, scope and failure checks."""
import json
from unittest import TestCase
from unittest.mock import patch

from smoke_test import SAMPLE, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for value in (" ", "Missing"):
        assert invoke("--council", value)[0] == 2
    assert invoke(sample=SAMPLE + '<a href="?page=2" REL = "nofollow next">More</a>')[0] == 6
    assert invoke("--bad")[0] == 2
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("Fire Permit required", "Permit issued"),
                SAMPLE.replace("North Example", "Example"), SAMPLE.replace('class="', 'class="other-'),
                SAMPLE.replace("RFS districts", "districts"), SAMPLE.replace("automatically suspended", "valid"),
                SAMPLE + '<a rel="next">Next</a>'):
        assert invoke(sample=bad)[0] == 6
    assert "over 190 days" in invoke(year=2027)[1]["meta"]["warning"]
    assert invoke(year=2025)[0] == 6
    assert invoke(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


def council_checks():
    page = SAMPLE.replace("North Example", "City of North Example").replace(
        "<h2>", "<p>The statutory Bush Fire Danger Period runs from October to March, "
        "however it may vary due to local conditions.</p><h2>")
    for query, label in [("Nōrth–Example Council", "City of North Example"), ("Example City Council", "Example")]:
        code, data = invoke("--council", query, sample=page)
        assert code == 0 and data["results"][0]["council"] == label
        assert "vary due to local conditions" in data["meta"]["statutory_period"]
        assert data["meta"]["statutory_period"] in data["meta"]["warning"]
    assert invoke(sample=page.replace("may vary", "never varies"))[0] == 6
    regional = SAMPLE.replace("North Example", "Example Regional")
    assert invoke("--council", "Example", sample=regional)[1]["meta"]["returned"] == 1
    assert invoke("--council", "Example Council", sample=regional)[0] == 2
    code, data = invoke("--council", "Example", sample=regional.replace(">Example<", ">Other<"))
    assert code == 0 and data["results"][0]["council"] == "Example Regional"
    # The lost label could itself have been the exact match for this short name.
    for missing in ("", "<td></td>", "<td> — </td>"):
        damaged = regional.replace("<td>Example</td>", missing)
        assert invoke("--council", "Example", sample=damaged)[0] == 6
        exact = invoke("--council", "Example Regional", sample=damaged)
        assert exact[0] == 0 and exact[1]["meta"]["skipped"] == ["council row 1"]
    flag_only = regional.replace('<td>Example</td><td class="yes">', "<td>")
    assert invoke("--council", "Example", sample=flag_only)[0] == 6
    for token in ("Yes", "Unknown"):
        page = SAMPLE.replace(">No<", f">{token}<")
        code, data = invoke(sample=page)
        assert code == 0 and data["meta"]["skipped"] == ["North Example"]
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
        assert "Skipped 1" in data["meta"]["warning"]
        assert invoke("--council", "North Example", sample=page)[0] == 6
    assert invoke(sample="<!--" + SAMPLE + "-->")[0] == 6


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/other")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    council_checks()
    report["checks"].append("council_flags")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
