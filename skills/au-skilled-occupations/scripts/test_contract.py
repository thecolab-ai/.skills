#!/usr/bin/env python3
"""Check the occupation table and failures."""
import json
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke, page
from contract_test import audit_skill


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    assert fixture(page(BLOCK.replace("Arborist", "Maori Ship's Master")), 0,
                   "--occupation", "Māori Ship’s Master")["meta"]["returned"] == 1
    report = audit_skill(ROOT)
    fixtures()
    fixture(page(BLOCK).replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'), 6)
    fixture(page(BLOCK), 6, final=cli.URL + "/archive")
    source = page(BLOCK)
    link = f'<a href="{cli.LAW_PATH}">legislative instrument</a>'
    assert link in source
    fixture(source.replace(link, f"<script>{link}</script>"), 6)
    accountant, = fixture(source, 0, "--occupation", "‘Āccountant–General’")["results"]
    assert accountant["occupation"] == "Accountant (General)"
    assert accountant["authority_names"] == {"CPAA": "CPA Australia Ltd"}
    nurse = page(BLOCK.replace("Arborist", "Registered Nurse (Aged Care)"))
    assert fixture(nurse, 0, "--occupation", "registered nurse aged care")["meta"]["returned"] == 1
    fixture(source, 2, "--occupation", "()")

    # A nested list in the caveat panel is not another visa stream.
    sample = json.loads(BLOCK)
    training = "407 - Training visa (subclass 407)"
    core = "482 - Skills in Demand (subclass 482) - Core Skills stream"
    sample[0].update(visas=f"{training};{core};", visacaveats=(
        f"<div><ul class='table-search-skill'><li>{training}</li><li>{core}<br/>"
        "<span class='table-search-caveat-link'><a>caveats apply</a></span>"
        "<div><ol><li>example</li></ol></div></li></ul></div>"))
    sample[1].update(visas="", visacaveats="<div><ul class='table-search-skill'></ul></div>")
    items = fixture(page(json.dumps(sample)), 0)["results"]
    assert items[0]["visa_entries"] == [{"printed": training, "caveat_marked": False},
                                        {"printed": core, "caveat_marked": True}]
    assert items[1]["visa_entries"] == [] and items[2]["visa_entries"] is None
    assert any("Multiple entries labelled" in w for w in items[4]["warnings"])
    changed = page(json.dumps(sample).replace("caveats apply", "details"))
    assert fixture(changed, 0)["results"][0]["visa_entries"] is None
    nested = page(json.dumps(sample).replace("<li>example</li>", f"<li>{training}</li>"))
    assert fixture(nested, 0)["results"][0]["visa_entries"] == items[0]["visa_entries"]
    for markup in (sample[0]["visacaveats"][:-17],
                   sample[0]["visacaveats"].replace("</ul>", "<li>unknown stream</li></ul>")):
        assert cli.visa_entries(dict(sample[0], visacaveats=markup)) is None
    general = page(BLOCK.replace("Arborist", "General Practitioner"))
    assert fixture(general, 0, "--occupation", "(General)")["meta"]["returned"] == 1
    assert fixture(general, 0, "--occupation", "General")["meta"]["returned"] == 2
    assert fixture(general, 0, "--occupation", "Accountant(General)")["results"] == [accountant]
    miss = fixture(source, 2, "--code", "999999")["meta"]
    assert miss["latest_data"] == "2025-08-06" and miss["returned"] == 0 and miss["total_rows"] == 6
    sample[0]["visas"] = training + ";"
    item = fixture(page(json.dumps(sample)), 0, "--code", "221111")["results"][0]
    assert item["visa_entries"] is None and "visa" in str(item["warnings"]).lower()
    for blank in (None, "", "  "):
        rows = json.loads(BLOCK)
        rows[0]["assessauth"] = blank
        changed = page(json.dumps(rows))
        assert fixture(changed, 0, "--code", "362511")["results"][0]["occupation"] == "Arborist"
        item = fixture(changed, 0, "--code", "221111")["results"][0]
        assert item["assessing_authorities"] is None and item["warnings"]
    missing = fixture(source.replace("assessauth", "authorities"), 0)
    assert all(r["assessing_authorities"] is None and r["warnings"] for r in missing["results"])
    for changed in (source.replace("362511", "36251"), source.replace("CSOL", "NEW"), source.replace("CAANZ", "")):
        meta = fixture(changed, 0)["meta"]
        assert meta["partial"] and meta["skipped_count"] > 0 and "row " in meta["warning"]
    fixture(source.replace("362511", "36251"), 6, "--code", "362511")
    for changed in ("", source[:-10], page("[]"), page(BLOCK[:-4]), page("[null]"),
                    source.replace("anzscocode", "occupationcode"),
                    source.replace("6/08/2025", "24/12/2026"),
                    source.replace("Arborist", "Software Engineer"), source + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    for args in (("--invalid",), ("--occupation", "  "), ("--occupation", "Nonexistent"),
                 ("--code", "AX1234"), ("--code", "000000"), ("--occupation", "Arborist", "--code", "221111")):
        fixture(source, 2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
