#!/usr/bin/env python3
"""Check listing completeness, omissions and error reporting offline."""
import re
import json
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    captured = (ROOT / "tests/fixtures/menu-from-old-price.html").read_text()
    query = ("--name", "Pick Your Own Dozen")
    active, = fixture(0, *query, page=captured)["results"]
    assert (active["qualifier"], active["price_aud"], active["pack_label"]) == ("From", 27, "Dozen")
    for bad in (captured.replace("$27.00", "$38.00"), captured.replace('class="old-price"', 'class="price-promo"'),
                captured.replace("old-price-1305", "from-1305")):
        fixture(6, *query, page=bad)
    assert len(fixture(0, "--name", "Éxample–1", "--section", "Éxamples")["results"]) == 1
    menu = (PAGE.replace("Example 1", "Berry With Crème Bites")
            .replace("Example 2", "Crème&reg; Bites")
            .replace("Example 3", "Jim’s Ham &amp; Cheese")
            .replace('addto "></div>', 'addto "><span>Available on same day</span></div>', 1))
    exact, other = fixture(0, "--name", "Creme–Bites", page=menu)["results"]
    assert exact["name"] == "Crème® Bites" and exact["order_label"] is None
    assert other["order_label"] == "Available on same day"
    for label in ("<span>Not Available on same day</span>", "<span hidden>Available on same day</span>"):
        changed = menu.replace("<span>Available on same day</span>", label)
        assert fixture(0, "--name", "Berry", page=changed)["results"][0]["order_label"] is None
    assert fixture(0, "--name", "Jims ham and cheese", page=menu)["results"][0]["price_aud"] == 27
    fixture(2, "--name", "®")
    report = audit_skill(ROOT)
    fixtures()
    args = ("--name", "example")
    for final, code in ((cli.URL + "/", 0), (cli.URL + "/maintenance", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert invoke(*args)[0] == code
    paged = PAGE.replace("</html>", '<link rel = "nofollow next" href="?page=2"></html>')
    fixture(6, *args, page=paged)
    empty = re.sub(r'<li class="item product .*?</ol>', "</ol>", PAGE, flags=re.S).replace(">3<", ">0<")
    none = fixture(0, *args, page=empty)
    assert none["results"] == [] and "No items listed" in none["meta"]["note"]
    fixture(6, *args, page=empty.replace("</html>", "Under maintenance</html>"))
    fixture(6, *args, page=PAGE.replace("</html>", "Service unavailable</html>"))
    fixture(6, *args, page=empty.replace("</ol>", "Unavailable</ol>"))
    fixture(6, *args, page=PAGE.replace(">3<", ">0<"))
    extra = empty[empty.index("<li"):empty.index("</ol>") + 5].replace("Examples", "Extras")
    mixed = PAGE.replace("</html>", extra + "</html>")
    assert len(fixture(0, *args, page=mixed)["results"]) == 3
    assert fixture(0, "--section", "Extras", page=mixed)["results"] == []
    fixture(2, "--name", "absent", page=mixed)
    fixture(6, "--section", "Extras", page=mixed.replace("</html>", "Under maintenance</html>"))
    for bad in ((), ("--page", "2"), ("--section", "Other"), ("--name", "  "), ("--name", "nope")):
        fixture(2, *bad)
    for page in ("", PAGE[:-20], PAGE.replace(">3<", ">4<"), PAGE + '<a rel="next">',
                 PAGE.replace("Examples", "Others", 1), PAGE.replace("Enter Postcode", "")):
        fixture(6, *args, page=page)
    for old, new in (("9.25", "0"), ("$9.25", "$8.25"), ("$9.25", ""), ("From", "Up to"),
                     ("$9.25", "<del>$9.25</del>"), ("finalPrice", "oldPrice"), ("Example 1", " "),
                     ("sample-1", "../x"), ("product-price-1", "product-price-2")):
        page = PAGE.replace(old, new, 1)
        result = fixture(0, *args, page=page)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert [r["price_aud"] for r in result["results"]] == [31, 27]
        fixture(6, "--name", "Example 1", page=page)
    page = PAGE.replace("sample-1", "sample-2")
    assert fixture(0, *args, page=page)["meta"]["skipped_count"] == 2
    page = PAGE.replace('<span class="from-label">From</span>', "")
    assert fixture(0, *args, page=page)["results"][0]["qualifier"] is None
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
