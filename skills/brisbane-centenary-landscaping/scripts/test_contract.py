#!/usr/bin/env python3
"""Offline Centenary Landscaping Supplies Brisbane checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def visibility_checks():
    start = '<p class="price">'
    marker = '<div data-elementor-type="loop-item"'
    prefix, card, footer = PAGE.split(marker)
    with patch.object(cli.nzfetch, "fetch_text", return_value=prefix.replace(">1 ", ">0 ") + "</html>"):
        code, doc = run(ITEM)
        assert code == 0 and doc["results"] == [] and doc["meta"]["total"] == 0
    empty = prefix.replace(">1 ", ">0 ")
    count = '<span class="v26-count">0 <span>products</span></span>'
    assert count in empty
    for bad in (empty + '<a aria-label="Next page" href="?page=2">&gt;</a></html>', empty + "<p>Unable to load products</p></html>", empty + "<div></html>",
                empty.replace(count, "<template>" + count + "</template>") + "</html>"):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert run(ITEM)[0] == 6, bad[-60:]
    good = marker + card.replace("sample/", "good/").replace("Example Sand", "Good Sand")
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        for tag in ("del", "s", "strike", "div hidden", 'div aria-hidden="true"',
                    'div style="display: none"', 'span style="text-decoration:line-through"',
                    'div style="opacity:0.0;"', 'div style="opacity:0%"',
                    'div style="color:red; opacity: 0.00 !important;"', 'div style="opacity:.0"'):
            wrapped = card.replace(start, f"<{tag}>" + start).replace("</p>", f"</p></{tag.split()[0]}>")
            fetch.return_value = prefix + marker + wrapped + marker + footer
            assert run(ITEM)[0] == 6, tag
            fetch.return_value = prefix.replace(">1 ", ">2 ") + marker + wrapped + good + marker + footer
            code, doc = run(ITEM)
            assert not code and [r["name"] for r in doc["results"]] == ["Good Sand"]
            meta = doc["meta"]
            assert meta["partial"] and meta["returned"] == meta["omitted"] == 1
            assert meta["skipped"] == ["Example Sand"] and meta["paging_finished"]
        for style in ("opacity:0.5", "opacity:0.01%", "fill-opacity:0"):
            fetch.return_value = PAGE.replace(start, f'<div style="{style}">' + start).replace("</p>", "</p></div>")
            assert run(ITEM)[0] == 0, style
        fetch.return_value = PAGE.replace(marker, "<div hidden>" + marker, 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace(start, "</div>" + start)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace(start, "<div hidden>old</div>" + start)
        assert run(ITEM)[0] == 0


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["unknown"], [ITEM, "--page", "0"], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("soil")[0] == 6
        for key in ("</html>", "instock", "127.00", "Tonne", "v26-count", "product_title", "type-product"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        changed = (
            PAGE.replace('<p class="price">', '<p class="price">From '),
            PAGE.replace('<p class="price">', '<p class="price"><del>').replace('</bdi></span>', '</bdi></span></del>'),
            PAGE.replace("127.00", "12,70.00"),
            PAGE.replace("127.00", "1 27.00"),
        )
        codes = []
        for page in changed:
            fetch.return_value = page
            codes.append(run(ITEM)[0])
        assert codes == [6] * len(changed), codes
        fetch.return_value = PAGE.replace("127.00", "1,270.00")
        assert run(ITEM)[1]["results"][0]["price"] == "1270.00"
        fetch.return_value = PAGE.replace("Tonne", "Bag")
        assert run(ITEM)[1]["results"][0]["unit"] == "Bag"
        fetch.return_value = PAGE.replace("/ Tonne", "m<sup>2</sup>")
        assert run(ITEM)[1]["results"][0]["unit"] == "m²"
        marker = ('<div data-page="1" data-max-page="2" data-next-page="'
                  + cli.ROOT + 'construction/sands/page/2/"></div></html>')
        prefix, card, _ = PAGE.split('<div data-elementor-type="loop-item"')
        block = '<div data-elementor-type="loop-item"' + card
        many = prefix.replace(">1 <span>", ">27 <span>") + "".join(
            block.replace("sample/", f"sample-{n}/") for n in range(20)) + marker
        fetch.return_value = many.replace("instock", "outofstock").replace("/ Tonne", "m<sup>3</sup>")
        code, doc = run(ITEM, "--page", "1")
        assert not code and doc["meta"]["next_page"] is None and doc["results"][0]["unit"] == "m³"
        assert doc["results"][0]["stock_label"] == "outofstock"
        assert doc["meta"]["omitted"] == 7 and not doc["meta"]["paging_finished"]
        fetch.return_value = PAGE.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')
        assert run(ITEM)[0] == 6
        for key in ("data-max-page", "data-next-page", "27 <span>"):
            fetch.return_value = many.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6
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
        visibility_checks()
        hostile_checks()
        result["checks"].extend(["landscape material units and paging", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
