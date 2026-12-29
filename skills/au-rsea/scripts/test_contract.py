#!/usr/bin/env python3
"""Offline RSEA product checks."""
import json
import sys
from urllib.error import HTTPError
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import MAP, ITEM, PAGE, fixture_checks, reply, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


VARIANT = (Path(__file__).resolve().parents[1] / "tests/fixtures/variant.html").read_bytes()
GLOVES = "ppe/disposable/gloves"


def variant_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(VARIANT, "text/html", cli.ROOT + GLOVES)) as fetch:
        code, doc = run("product", GLOVES)
        assert not code and doc["results"][0]["price_aud"] == "19.99"
        assert doc["results"][0]["sku"] == "2001A___" and doc["results"][0]["was_aud"] is None
        assert doc["meta"]["price_scope"] == "parent"
        for key in (b"$19.99", b"2001A___", b"attributedProductsPriceRange", b"AUD"):
            fetch.return_value = (VARIANT.replace(key, b"changed", 1), "text/html", cli.ROOT + GLOVES)
            assert run("product", GLOVES)[0] == 6, key


def redirect_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(VARIANT, "text/html", cli.ROOT + "ppe/disposable/Gloves")) as fetch:
        code, doc = run("product", GLOVES + "-small")
        assert not code and doc["meta"]["canonical_url"] == cli.ROOT + GLOVES
        assert doc["meta"]["source_url"].endswith("-small") and "redirect" in doc["meta"]["note"].lower()
        fetch.return_value = (VARIANT, "text/html", cli.ROOT + ITEM)
        assert run("product", GLOVES)[0] == 6


def missing_checks():
    error = cli.nzfetch.FetchError("HTTP 301")
    error.status = 301
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=error):
        error.__cause__ = HTTPError(cli.ROOT + "page-not-found?r=%2fhardware%2fmissing", 301, "", {}, None)
        assert run("product", "hardware/missing")[0] == 2
        error.__cause__ = HTTPError(cli.ROOT + ITEM, 301, "", {}, None)
        assert run("product", ITEM)[0] == 5


def answer_checks():
    branded = MAP.replace("hearing-protection/earmuffs", "3m-peltor-h10")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(branded, cli.INDEX)) as fetch:
        for words, suffix in (("“3M™ Pēltor®” – H10", "3m-peltor-h10"),
                              ("black 190 × 4.8 mm cable ties 100", "190x4-8mm-black-pk-100")):
            code, doc = run("search", words)
            assert not code and len(doc["results"]) == 1 and doc["results"][0]["path"].endswith(suffix)
        duplicate = f"<url><loc>{cli.ROOT}{ITEM}</loc></url>"
        mixed = MAP.replace("</urlset>", duplicate + "<url/><url><loc>" + cli.ROOT + "ppe/bad path</loc></url></urlset>")
        fetch.return_value = reply(mixed, cli.INDEX)
        code, doc = run("search", "torch")
        assert code == 0 and len(doc["results"]) == 1
        assert doc["meta"]["skipped_count"] == 3 and ITEM in doc["meta"]["note"]
        assert "entry 8" in doc["meta"]["note"] and "entry 9" in doc["meta"]["note"]
        assert run("search", "garden")[0] == 6
        fetch.return_value = reply(MAP.replace("hearing-protection/earmuffs", "bad path"), cli.INDEX)
        assert run("search", "torch")[0] == 6
        fetch.return_value = reply(MAP.replace("<url>", '<url><link rel="next" href="?page=2"/>', 1), cli.INDEX)
        assert run("search", "torch")[0] == 6
        fetch.return_value = reply(PAGE.replace("$29.95", "$2,9.95"))
        assert run("product", ITEM)[0] == 6
        fetch.return_value = reply(PAGE.replace("<html>", "<html><title>Service unavailable</title>"))
        assert run("product", ITEM)[0] == 6
        logo = '<div class="brandlogo  "><div><img alt="A &amp; B" src="/images/BrandLogos/a.png"></div></div>'
        fetch.return_value = reply(PAGE.replace("</h4>", "</h4>" + logo))
        assert run("product", ITEM)[1]["results"][0]["brand"] == "A & B"
        fetch.return_value = reply(PAGE.replace("</html>", logo + "</html>"))
        assert run("product", ITEM)[1]["results"][0]["brand"] is None


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(MAP, cli.INDEX)) as fetch:
        for args in (["product", "workwear/shoes"], ["product", "ppe/../x"], ["search", "---"],
                     ["product", "https://example.org/" + ITEM], ["search", "ppe", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("search", "garden")[0] == 2
        fetch.return_value = reply(MAP, cli.ROOT)
        assert run("search", "torch")[0] == 6
        fetch.return_value = reply(MAP, cli.INDEX + "/")
        assert run("search", "torch")[0] == 0
        for bad in ("", MAP[:-20], MAP.replace("/ppe/", "/other/"), MAP.replace("loc>", "link>")):
            fetch.return_value = reply(bad, cli.INDEX)
            assert run("search", "torch")[0] == 6
        relative = MAP.replace(cli.ROOT + "hardware/electrical/torch", "hardware/electrical/torch")
        fetch.return_value = reply(relative, cli.INDEX)
        assert run("search", "torch")[0] == 6
        fetch.return_value = reply(PAGE.replace("<html>", "<html><template>").replace("</html>", "</template></html>"))
        assert run("product", ITEM)[0] == 6
        fetch.return_value = reply(PAGE, cli.ROOT + ITEM + "-other")
        assert run("product", ITEM + "-other")[0] == 6
        for key in ("</html>", "AUD", "Was:", "Now:", "product-subtitle", "Sku: COMP0834",
                    "5.00", "showAltPrice", "29.95", "priceCurrency"):
            fetch.return_value = reply(PAGE.replace(key, "changed", 1))
            assert run("product", ITEM)[0] == 6, key
        fetch.return_value = reply("\n".join(line for line in PAGE.splitlines() if "widget-productlist-" not in line))
        code, doc = run("product", cli.ROOT + ITEM)
        assert not code and doc["results"][0]["was_aud"] is None
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run("product", ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("product", ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("product", ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("product", ITEM)[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        variant_checks()
        redirect_checks()
        missing_checks()
        answer_checks()
        hostile_checks()
        result["checks"].extend(["sitemap", "sale prices", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
