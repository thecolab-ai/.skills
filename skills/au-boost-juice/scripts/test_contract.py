#!/usr/bin/env python3
"""Check listing completeness, omissions and error reporting offline."""
import cli
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

from smoke_test import SAMPLE, render, ROOT, fixture, fixtures, invoke
from contract_test import audit_skill


def check_empty():
    fixture(2, "--name", "Fruit\ufffd")
    fixture(2, "--section", "\ufffd")
    huge = dict(SAMPLE["variations"][0], price=10**400)
    data = dict(SAMPLE, variations=[huge, *SAMPLE["variations"][1:]])
    assert fixture(0, "--name", "Fruit", data=data)["results"][0]["price_aud"] is None
    category = dict(SAMPLE["categories"][0], productIds=[])
    empty = render(dict(SAMPLE, categories=[category], products=[], variations=[]))
    args = ["--section", "SAMPLE"]
    fixture(6, *args, page=empty)
    for final, status in ((cli.URL + "/", 0), (cli.URL + "/store", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(render(SAMPLE).encode(), "", final)):
            assert invoke(*args)[0] == status
    fixture(6, *args, page=empty.replace("</html>", "Unable to load</html>"))
    other = dict(category, displayName="OTHER")
    mixed = render(dict(SAMPLE, categories=[*SAMPLE["categories"], other])).replace(
        "<script>", '<button role="tab">OTHER</button><script>')
    result = fixture(0, "--name", "Fruit", page=mixed)
    assert result["results"] and result["meta"]["partial"] and "OTHER" in result["meta"]["note"]
    fixture(6, "--section", "OTHER", page=mixed)
    no_tabs = render(dict(SAMPLE, categories=[], products=[], variations=[])).replace(
        '<button role="tab"><span>SAMPLE</span></button>', "")
    fixture(6, "--name", "Fruit", page=no_tabs)


def check_pagination():
    for link in ('<a href="?page=2">2</a>', '<link rel="nofollow next" href="?offset=12">'):
        fixture(6, "--name", "Fruit", page=render(SAMPLE).replace("</html>", link + "</html>"))


def check_sizes_and_descriptions():
    description = "Fruit, yoghurt & ice."
    product, single = SAMPLE["products"]
    orig, med, one = SAMPLE["variations"]
    special = "Med Sample Fruit"
    data = dict(SAMPLE, products=[dict(product, description=description), dict(single, displayName=special)],
                variations=[orig, med, dict(one, displayName=special, energy="1050 KJ")])
    args = ("--name", "Fruit", "--size")
    for size in ("Med", "MEDIUM"):
        regular, offer = fixture(0, *args, size, data=data)["results"]
        assert regular["energy_kj"] == 1049 and regular["description"] == description
        assert offer["variant"] == special and offer["energy_kj"] == 1050 and offer["description"] is None
    assert fixture(0, *args, "original", data=data)["results"][0]["price_aud"] == 9.55
    small = dict(data, variations=[orig, dict(med, displayName="Sml"), one])
    assert fixture(0, *args, "Small", data=small)["results"][0]["variant"] == "Sml"
    with patch.object(cli, "fetch_text", return_value=render(data)), redirect_stdout(StringIO()) as out:
        assert cli.main(["--name", "Fruit"]) == 0
        assert out.getvalue().count(description) == 1
    fixture(6, "--name", "absent", page=render(SAMPLE).replace("</html>", "<a rel='next'>Next</a></html>"))


if __name__ == "__main__":
    check_empty()
    check_pagination()
    check_sizes_and_descriptions()
    import cli
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    args = ("--name", "fruit")
    for bad in ((), ("--page", "2"), ("--section", "Other"), ("--name", "  "), ("--name", "nope"),
                (*args, "--size", "sml"), (*args, "--size", "other")):
        fixture(2, *bad)
    page = render(SAMPLE)
    for bad in ("", page[:-20], page.replace("SAMPLE", "OTHER", 1), page.replace("Choose", "Chosen"),
                page.replace("categories", "groups"), page + page):
        fixture(6, *args, page=bad)
    products, variants = SAMPLE["products"], SAMPLE["variations"]
    for bad in ({}, None, dict(SAMPLE, products=[]), dict(SAMPLE, categories=[]),
                dict(SAMPLE, variations=[]), dict(SAMPLE, variations=[None])):
        fixture(6, *args, data=bad)
    for items in (variants[1:], variants + [variants[0]], [None, *variants[1:]]):
        data = dict(SAMPLE, variations=items)
        partial = fixture(0, *args, data=data)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"][0]["variant"] == "Med"
        fixture(6, *args, "--size", "orig", data=data)
    for items in (products[:1], products + [products[1]], [products[0], {}]):
        data = dict(SAMPLE, products=items)
        assert fixture(0, *args, data=data)["meta"]["skipped_count"] == 1
        fixture(6, "--name", "Bar", data=data)
    for price in (0, True, None, "945", -1, 8.65):
        bad = dict(variants[0], price=price, energy="444 kcal")
        data = dict(SAMPLE, variations=[bad, *variants[1:]])
        result = fixture(0, *args, data=data)
        assert result["meta"]["partial"]
        assert result["results"][0]["price_aud"] is result["results"][0]["energy_kj"] is None
    unavailable = cli.nzfetch.FetchError("503")
    unavailable.retry_after = "20"
    for failure, expected in ((unavailable, 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.UnexpectedReply("invalid JSON"), 6),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_text", side_effect=failure):
            code, data = invoke(*args)
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
