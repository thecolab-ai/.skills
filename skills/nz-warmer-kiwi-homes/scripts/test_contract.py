#!/usr/bin/env python3
"""Verify grant blocks and missing or changed conditions offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/grants.html").read_text(encoding="utf-8")


def check(reply, code=0, topic="heating"):
    out = io.StringIO()
    with patch.object(cli, "fetch_page", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([topic, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] == meta["total"]
    return data


def check_fixtures():
    check('<link rel="next">' + PAGE, 6)
    check('<a href="?page=2" rel="nofollow NEXT">More</a>' + PAGE, 6)
    check('<div data-rel="next"></div>' + PAGE, 0)
    data = check(PAGE)
    assert data["meta"]["currency"] == "NZD" and "latest_data" not in data["meta"]
    rates, criteria, conditions, change, community, access = data["results"]
    assert not data["meta"]["partial"]
    assert community["items"] == ["Sample community top-up", "Subject to local availability"]
    assert access["items"][-2:] == ["Earthing work", "Only if assessed for installation"]
    assert "$250" in rates["items"][1] and "Existing heater rule" in criteria["items"]
    assert len(conditions["items"]) == 10 and change["items"][0] == "Example burner notice"
    tiers, rules, common, support, works, leds = check(PAGE, topic="insulation")["results"]
    assert support == community and works == access
    assert leds["items"] == ["Downlight replacement", "Only if assessed for installation"]
    assert check(PAGE, topic="‘Heat–pūmp’")["results"] == data["results"]
    assert check(PAGE.replace("heat pumps", "Heat‑pumps"), topic="“Insulātion”")["results"][0] == tiers
    missing = check(PAGE.replace("<p>Example timing</p>", ""))
    assert missing["results"] == [rates, criteria, conditions, community, access]
    assert missing["meta"]["skipped_count"] == 1 and change["section"] in missing["meta"]["issues"][0]
    for old in ("Only if assessed for installation", "<li>Minor leaks</li>"):
        partial = check(PAGE.replace(old, "", 1), topic="insulation")
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Funding for access work" in meta["issues"][0]
        assert partial["results"] == [tiers, rules, common, support, leds]
    check(PAGE.replace("25%", "TBC%"), 6)
    check(PAGE.replace("$250", "$TBC"), 6)
    for bad in ("$3,4XX", "$3,45", "$12.3.4", "$2TBC"):
        check(PAGE.replace("$250", bad), 6)
    check(PAGE.replace("$250", "$3,450"))
    check(PAGE.replace("25%", "12.5%"))
    check(PAGE.replace("15%", "15.5%"), topic="insulation")
    for bad in ("-25%", "125%", "TBC5%"):
        check(PAGE.replace("25%", bad), 6)
        check(PAGE.replace("15%", bad), 6, "insulation")
    hidden = PAGE.replace("<h2>Community support", "<!--<h2>Community support").replace(
        "availability</p>\n</div>", "availability</p>\n</div>-->")
    assert check(hidden)["results"] == [rates, criteria, conditions, change, access]
    assert check(PAGE.replace("assessed", "unassessed"))["meta"]["skipped_count"] == 1
    check(PAGE.replace("15%", "TBC%"), 6, "insulation")
    assert tiers["items"][-3:] == ["15% tier A", "10% tier B", "5% tier C"]
    assert "Card A or area A" in rules["items"] and common == conditions
    for a, b in (("25%", "25"), ("$250", "250"), ("<li>Sample rentals</li>", ""),
                 ("<li>Existing heater rule</li>", ""), ("General considerations", "Other"),
                 ("Sample funding cap", "Sample wait"), ("</html>", ""),
                 ("<li>Sample checks</li>", "<br>Another restriction<li>Sample checks</li>")):
        check(PAGE.replace(a, b), 6)
    check(PAGE.replace("<li>5% tier C</li>", ""), 6, "insulation")
    check(PAGE, 2, "unknown")
    check("", 6)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


def check_redirects():
    url = cli.URL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", alternate)
        assert cli.fetch_page(url) == "sample"
        for final in (url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


if __name__ == "__main__":
    check_redirects()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("grant conditions, restrictions, missing data and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
