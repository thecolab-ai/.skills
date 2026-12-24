#!/usr/bin/env python3
"""Test fee mapping, numbered criteria, exception and errors."""
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import LIST, CARDS, check_fixture
from contract_test import audit_skill

# Abbreviated, synthetic condition text to exercise the page structure.
DOC = f"""<html><meta name="article:modified_time" property="article:modified_time" content="2024-08-26T03:22:18.000+00:00">
<main><h1>Get a recreational fishing licence</h1>
<p>Test receipt for your licence</p>
<a href="/siteassets/documents/fisheries/form.pdf">Download form</a>
<h2>What you need a licence for in Western Australia</h2>{LIST}<h2>Amend your licence</h2>
<span class="accordion__title">Licence fee discounts</span><p>10% single transaction</p>
<span class="accordion__title">Concessions</span><p>Test half the fee</p>
<ol><li>Under 16</li><li>Seniors Card</li><li>One of
<ol><li>pension A</li><li>pension B</li><li>pension C</li></ol></li>
<li>Partners referred to in 3</li></ol>
<p>Test under the age of 16 exception for south-west freshwater angling licence</p>
<span class="accordion__title">Customary fishing</span><p>Test customary law</p>
<p>Test personal use</p><p>Test identify gear</p><p>Test normal fees</p>
<span class="accordion__title">Recreational fishing by commercial fishing licence holders</span>
<p>Commercial fishing licence (CFL) holders test</p><p>Licences are valid test</p>
<p>Test must be carried</p></main></html>"""


def invoke(*args, expected=0, doc=DOC, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc, side_effect=failure):
        result = cli.lookup(list(args))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert bool(result["results"]) == (expected == 0)
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    out = invoke("--activity", "FRESHWater", "--json")
    assert out["meta"]["total"] == 6 and out["meta"]["returned"] == 1
    assert out["results"][0]["listed_fee_aud"] == 50
    terms = out["meta"]["conditions"]["concessions"]
    assert terms[3].endswith("pension A / pension B / pension C") and terms[4].startswith("4.")
    assert "under the age" in terms[-1]
    assert len(invoke("--activity", "fishing")["results"]) == 2
    for term in (" ", "nonexistent"):
        invoke("--activity", term, expected=2)
    for old, new in ((CARDS[0], ""), (CARDS[0], CARDS[1]), ("$40", "$40 or $60"),
                     ("2024-08", "2999-08"), ("pension A</li>", ""), ("</html>", ""),
                     ("under the age", "over age"), ("Seniors Card", ""), ("card__desc", "price")):
        assert old in DOC
        invoke(expected=6, doc=DOC.replace(old, new))
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
