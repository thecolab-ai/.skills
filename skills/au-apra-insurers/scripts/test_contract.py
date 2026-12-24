#!/usr/bin/env python3
"""Check APRA's three insurer table layouts offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(kind, term, page=None):
        data = samples.get(kind) if page is None else page
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[data]) as fetch:
            result = cli.run([kind, term, "--json"])
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {"www.apra.gov.au"}
            return result

    general = samples["general"]
    data = run("general", "ALLIANZ australia")
    active, old = data["results"]
    assert active["name"] == "Allianz Australia Insurance Limited"
    assert active["notices"][0]["url"].endswith("Allianz-Australia-conditions-20080701.pdf")
    assert old["revoked"] == "2023-12-21" and data["meta"]["total"] == 2
    assert data["meta"]["latest_data"] == "2026-09-23" and data["meta"]["paging_finished"]
    assert run("general", "rural & general")["results"][0]["deregistered"] == "2015-11-15"
    assert run("general", "A.F.G.")["results"][0]["revoked"] == "2015-08-13"
    rows = run("general", "steamship")["results"]
    assert [r["run_off_year"] for r in rows] == ["1992", "2020"] and rows[0]["name"] == rows[1]["name"]
    print("[PASS] fixture four general sections, duplicate names, notices and dates")

    life = run("life", "QInsure")
    assert life["results"][0]["section"] == "Life insurance companies"
    assert life["meta"]["latest_data"] == "2025-10-07" and "unknown" in life["meta"]["warning"]
    assert run("life", "Centuria")["results"][0]["section"] == "Friendly societies"
    assert run("health", "Medibank")["results"][0]["restriction_text"] is None
    fund, = run("health", "National Health")["results"]
    assert fund["membership"] == "Restricted Membership Insurer" and "16 November 2026" in fund["restriction_text"]
    assert fund["states"].endswith("WA, NT")
    print("[PASS] fixture dated life register, former names and open versus restricted membership")

    for old, new in (("Updated:", "Edited:"), ("2026", "2099"), ("23 September", "31 September"),
                     ("Entity name", "Agent"), ("</tr>", ""), ("</main>", ""), ("1992", ""),
                     ("Date of revocation", "Reason"), ("<main>", '<main><a rel="next">Next</a>')):
        assert old in general
        assert run("general", "Allianz", general.replace(old, new, 1))["error"]["code"] == 6
    for link in ("<link href='/registers/2' rel=next>", "<a class='next' href='/registers/2'>2</a>",
                 '<a href="/registers/2"><span>Next</span></a>'):
        assert run("general", "Allianz", general.replace("<main>", "<main>" + link, 1))["error"]["code"] == 6
    assert run("health", "Medibank", samples["health"].replace(">Restriction<", ">Note<"))["error"]["code"] == 6
    print("[PASS] fixture changed columns, paging, malformed dates, missing restriction and partial response")

    for kind, term in (("other", "abc"), ("health", " "), ("life", "unknown")):
        assert run(kind, term)["error"]["code"] == 2
    assert run("life", "abc", cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run("life", "abc", cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run("life", "abc", cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "30"
    print("[PASS] fixture unknown register, no match, blocked, timeout and rate limit")


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
