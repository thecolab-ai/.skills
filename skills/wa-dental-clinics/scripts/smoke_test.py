#!/usr/bin/env python3
"""Check the WA shortlist parser and live finder."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    prefix = "".join(data["header"])
    cards = [data["card"].replace("id=0300", f"id=030{i}") for i in range(5)]
    page = prefix + "".join(cards) + "</html>"
    args = ["general", "6000"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        result = cli.run(args)
        row = result["results"][0]
        assert row["address_or_visit_note"] == "6 TEMPLE ST VICTORIA PARK"
        assert row["phone"] == "(08) 9470 4212" and row["detail_url"].endswith("id=0300")
        assert result["meta"]["partial"] and result["meta"]["total"] is None
        for broken in ("", page[:-7], page + '<a rel="next">Next</a>', page.replace("</html>", '<a href="?p=2">Next</a></html>'),
                       page.replace('type="text"', 'type="hidden"'), prefix.replace("<input", "<div hidden><input", 1) + "".join(cards) + "</html>",
                       page.replace("0301", "0300"), page.replace("6000", "6100"),
                       page.replace("gds", "sds"), page.replace(cards[2], ""),
                       page.replace("4212", ""), page.replace("title-clin", "changed")):
            fetch.return_value = broken
            assert cli.run(args)["error"]["code"] == 6
        fetch.return_value = prefix + "No matching clinics found Unknown suburb or postcode.</html>"
        assert cli.run(args)["error"]["code"] == 2
        unknown = "No matching clinics found Unknown suburb or postcode."
        for markup in ("<!--{}-->", "<script>{}</script>", "<div hidden>{}</div>", "{}<p>Unable to load clinics</p>"):
            fetch.return_value = prefix + markup.format(unknown) + "</html>"
            assert cli.run(args)["error"]["code"] == 6, markup
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run(args)["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert cli.run(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(args)["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["school", "6725", "--count", "10"])
    assert "error" not in result, result.get("error")
    print("[PASS] live", result["meta"]["returned"], result["results"][0]["name"])
