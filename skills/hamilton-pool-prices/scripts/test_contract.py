#!/usr/bin/env python3
"""Check section, price, qualifier and centre alignment offline."""
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import run_contract_test


def check(code, args=("gallagher",), page=PAGE):
    reply = (page.encode(), "text/html", cli.url_for("gallagher")) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.run([*args, "--json"])
    assert data["meta"]["retrieved_at"].endswith("Z")
    assert data.get("error", {}).get("code", 0) == code, data
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    data = check(0, ["gallagher", "--search", "FAMILY"])
    assert data["meta"]["total"] == 7 and data["meta"]["returned"] == 2
    assert data["meta"]["latest_data"] is None and data["meta"]["paging_complete"]
    assert data["results"][0]["prices"][1]["label"] == "Family (A & B)"
    assert data["results"][0]["notes"] == ["* Concessionary - Example ID required."]
    assert check(0, ["gallagher", "--search", "Swimming"])["meta"]["returned"] == 1
    for args in (["missing"], ["gallagher", "--search", ""], ["gallagher", "--search", "unknown"],
                 ["waterworld", "--page", "2"]):
        check(2, args)
    check(6, ["waterworld"])
    for old, new in (("</span>", ""), ("</p>", ""), ("</section>", ""),
                     ("required", "none"), ("valid for", "expired"), ("<strong>Sample", "<strong>Hydroslides"),
                     ("</html>", ""), ("Swimming", "Private"), ("<main>", '<main><a rel="next">')):
        check(6, page=PAGE.replace(old, new))
    check(6, page="")
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


def check_conditions():
    page = PAGE.replace("Example ID", "Students ID").replace("Sample", "Inflatble")
    student = check(0, ["gallagher", "--search", "student"], page)
    assert check(0, ["“Gāllagher”"])["meta"]["centre"] == "Gallagher Aquatic Centre"
    similar = PAGE.replace("Family </strong>", "Fāmily’ </strong>")
    assert all(r["ambiguous"] for r in check(0, page=similar)["results"][0]["prices"][:2])
    assert student["meta"]["returned"] == 1
    assert student["results"][0]["prices"][0]["label"] == "Test*"
    assert check(0, ["gallagher", "--search", "valid for"])["meta"]["returned"] == 2
    mixed = PAGE.replace("<span>Example valid for", "<span>Group fitness concession cards are valid for").replace(
        "<p><strong>Trial", "<p><strong>Group Fitness</strong> (10 visits)</p><span>$20</span><p><strong>Trial")
    cards = check(0, ["gallagher", "--search", "group fitness concession cards"], mixed)
    assert [p["label"] for g in cards["results"] for p in g["prices"]] == ["Group Fitness (10 visits)"]
    assert check(0, ["gallagher", "--search", "Trial"], mixed)["meta"]["returned"] == 1
    hydro = mixed.replace("Group fitness concession cards are", "The hydrotherapy concession is").replace(
        "Trial", "1 Month Pass")
    assert check(0, ["gallagher", "--search", "hydrotherapy concession"], hydro)["meta"]["returned"] == 1
    hits = check(0, ["gallagher", "--search", "inflatable"], page)
    assert hits["meta"]["returned"] == 2 and hits["results"][1]["prices"][0]["label"].startswith("Inflatble")
    slide = page.replace("Inflatble", "Hydroslides").replace(
        "<span>$3.30</span>", "<span>$3.30</span><p>1m tall to use the hydroslide</p>")
    assert check(0, ["gallagher", "--search", "1m tall"], slide)["meta"]["returned"] == 1
    for old, new in (("$1.20", ""), ("$1.20", "$1.205"), ("<span>$3</span>", ""),
                     ("<span>3.70</span>", ""), ("Trial", "Tr\ufffdal")):
        data = check(0, page=PAGE.replace(old, new))
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 7 and m["returned"] == 6
        assert "/" in m["skipped"][0]
        if "Family" in m["skipped"][0]:
            assert data["results"][0]["prices"][0]["ambiguous"]
    check(6, ["gallagher", "--search", "trial"], PAGE.replace("$8", "tbc"))
    damaged = PAGE.replace("$1.20", "tbc")
    assert check(0, page=damaged)["meta"]["skipped"] == ["Casual Entry Fees / Family (A & B)"]
    check(6, page=PAGE.replace("Example ID", "Exa\ufffdmple ID"))
    url = cli.url_for("gallagher")
    for final in (url + "/maintenance", url + "?other", cli.url_for("waterworld")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert cli.run(["gallagher"])["error"]["code"] == 6
    check(6, page=PAGE.replace("<main>", "<main><a rel='next'>"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    check_conditions()
    checks()
    raise SystemExit(run_contract_test(ROOT))
