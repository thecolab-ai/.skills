#!/usr/bin/env python3
"""Offline AusPC Market Australia checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("1-unknown")[0] == 6
        for key in ("</html>", "InStock", "100 Items", "data-stock", "inc GST", "AUD", "2.90",
                    "2099", "Reference", "</dd>", "CB-C6-0.25GRY"):
            fetch.return_value = PAGE.replace(key, "2001" if key == "2099" else "changed", 1)
            assert run(ITEM)[0] == 6, key
        references = ('<p class="h6">Specific References</p><dl class="data-sheet">'
                      '<dt class="name">MPN</dt><dd class="value">CB-C6-0.25GRY</dd></dl>')
        fetch.return_value = PAGE.replace("</html>", references * 2 + "</html>")
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["data_sheet"] == [
            {"label": "Length", "value": "0.25 m"}, {"label": "Colour", "value": "Grey"},
            {"label": "MPN", "value": "CB-C6-0.25GRY"}]
        fetch.return_value = fetch.return_value.replace('class="data-sheet"', "class='data-sheet'", 1)
        assert run(ITEM)[1]["results"] == doc["results"]
        fetch.return_value = fetch.return_value.replace("class='data-sheet'", "class='extra data-sheet'")
        assert run(ITEM)[0] == 6
        for key in ("</dl>", "</dd>", "CB-C6-0.25GRY"):
            fetch.return_value = PAGE.replace("</html>", references.replace(key, " ") + "</html>")
            assert run(ITEM)[0] == 6, key
        cards = (Path(__file__).resolve().parents[1] / "tests/fixtures/category.html").read_text()
        fetch.return_value = cards
        args = ["4552-cat6-utp-patch-cable", "--page", "2"]
        code, doc = run(*args)
        assert not code and doc["meta"]["partial"] and doc["meta"]["paging_complete"]
        assert doc["results"][0]["price_aud"] == "2.90" and doc["meta"]["first"] == 13
        assert run(args[0])[0] == 6
        for key in ("13-13", "inc GST", "SKU:", "</article>", "product-title"):
            fetch.return_value = cards.replace(key, "changed", 1)
            assert run(*args)[0] == 6, key
        next_url = cli.ROOT + args[0] + "?page=3"
        head = f'<link rel="next" href="{next_url}">'
        anchor = f"<a href='{next_url}' rel='nofollow NEXT'>Next</a>"
        for link in (head, anchor, f"<a class='next' href='{next_url}'>&rarr;</a>"):
            fetch.return_value = cards.replace("</html>", link + "</html>")
            assert run(*args)[0] == 6
        card = cards[cards.index("<article"):cards.index("</article>") + len("</article>")]
        full = cards.replace(card, "".join(card.replace("GRY", f"GRY{i}") for i in range(12)))
        full = full.replace("13-13 of 13", "13-24 of 25").replace("</html>", head + anchor + "</html>")
        fetch.return_value = full
        code, doc = run(*args)
        assert not code and doc["meta"]["next_page"] == 3
        fetch.return_value = full.replace("?page=3", "?page=4", 1)
        assert run(*args)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["stock counter, validity and paging", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
