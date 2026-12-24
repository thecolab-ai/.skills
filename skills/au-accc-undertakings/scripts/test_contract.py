#!/usr/bin/env python3
"""Check trimmed Section 87B register responses and failure handling."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
NAME = "Petstock"
JOINT = cli.SOURCE + "/petstock-pty-limited-and-woolworths-group-limited"
VARIATION = cli.ROOT + "/public-registers/undertakings-registers/variation-of-vacaciones-edreams-sl-trading-as-edreams"


def fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(key="search", page=None, args=None):
        data = samples[key] if page is None else page
        if args is None:
            args = {"search": ["--query", NAME], "joint": ["--entry", JOINT],
                    "variation": ["--entry", VARIATION]}[key]
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[data]) as fetch:
            result = cli.run([*args, "--json"])
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
                if "--entry" not in args:
                    assert "acccgov_undertaking_type%3A509" in fetch.call_args.args[0]
            return result

    data = run()
    assert data["meta"]["total"] == 1 and data["results"][0]["entry_url"] == JOINT
    last = samples["search"].replace("1 result, showing 1 to 1", "21 results, showing 21 to 21")
    assert run(page=last, args=["--query", NAME, "--page", "2"])["meta"]["pages"] == 2
    mixed = samples["search"].replace("</main>", samples["undated"] + "</main>")
    mixed = mixed.replace("1 result, showing 1 to 1", "2 results, showing 1 to 2")
    data = run(page=mixed)
    assert data["meta"]["unknown_dates"] == 1 and data["meta"]["latest_data"] == "2023-12-13"
    assert data["results"][1]["undertaking_date"] is None
    print("[PASS] fixture correct facet, counts, second page and undated variation")

    row, = run("joint")["results"]
    assert row["section"] == ["Mergers"] and row["end_date"] is None
    assert row["industry"] == ["Pet food, pet supplies and pet services"]
    assert [a["title"].split()[0] for a in row["attachments"]] == ["Petstock", "Woolworths"]
    assert row["attachments"][0]["url"].endswith("undertaking_0.pdf")
    print("[PASS] fixture joint entry with both undertaking links")

    row, = run("variation")["results"]
    assert row["undertaking_date"] is None and row["end_date"] == "2029-06-24"
    assert row["reference_number"] is None
    print("[PASS] fixture end date without undertaking date")

    for key, old, new in (("search", 'value="Petstock"', 'value="Wrong"'), ("search", "509", "508"),
                          ("search", "1 result", "2 results"), ("search", "pub-reg-date", "other"),
                          ("search", "13 December", "15 December"), ("joint", JOINT, "other"),
                          ("joint", "Undertaking date", "Issued"), ("joint", "</html>", ""),
                          ("joint", "accc-document-title", "removed"), ("joint", "s.87B undertaking", "other"),
                          ("variation", "Undertaking end date", "Date"), ("joint", "2023", "2099")):
        assert old in samples[key]
        assert run(key, samples[key].replace(old, new))["error"]["code"] == 6, old
    assert run(page="")["error"]["code"] == 6
    print("[PASS] fixture truncated, redirected, future, ignored filter and changed fields")

    for args in (["--entry", "../"], ["--query", "  "], ["--page", "0"], ["--entry", JOINT, "--page", "1"]):
        assert run(args=args)["error"]["code"] == 2
    prefix = samples["search"].split("<article")[0]
    marker = '<div class="view-empty"><p>No public registers found.</p></div>'
    for invalid in (prefix + marker, prefix.split('<div class="accc-search-performance">')[0] + "<!--" + marker + "-->"):
        assert run(page=invalid + "</main></html>")["error"]["code"] == 6
    empty = prefix.replace("1 result, showing 1 to 1", "0 results, showing 0 to 0") + marker + "</main></html>"
    data = run(page=empty)
    assert "error" not in data and data["results"] == []
    advice = "<ul> <li>Check if your spelling is correct.</li> <li>Use fewer keywords.</li> </ul>"
    real = empty.replace(marker, marker.replace("</div>", advice + "</div>"))
    real = real.replace("<main>", '<main><article class="accc-full-view node__content">').replace(
        "</main>", "</article></main>")
    assert run(page=real)["results"] == [] and "error" not in run(page=real)
    following = "<a rel='next' href='?page=1'>More</a>"
    for damage in ("<p>Unable to load results.</p>", "<tr><td>", "<div><a href=", following):
        assert run(page=real.replace("<main>", "<main>" + damage))["error"]["code"] == 6, damage
    assert run(page=real.replace(marker[:24], "<template>" + marker[:24]).replace("</main>", "</template></main>")
               )["error"]["code"] == 6
    assert run(page=samples["search"].replace("</main>", following + "</main>"))["error"]["code"] == 6
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=data):
        assert_empty_text(cli.main, [], "Current legal status is unknown")
    assert run(page=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(page=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(page=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture invalid input, no results, blocked, timeout and retry delay")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
