#!/usr/bin/env python3
"""Offline Early Settler product checks."""
import json
import sys
from pathlib import Path
from datetime import date
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch, patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for key in ("</html>", "Width", "AUD", "SKU", "1,499.00", "149900", "1499.0", "90025458",
                    "244 CM x 106 CM x 75 CM", "2027-12-18", "pdp-tabs__row"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run(ITEM)[0] == 6, key
        for before, after in (("2027-", "2024-"), ("Carton 1", "Carton 2"), (">1</dd>", ">0</dd>")):
            fetch.return_value = PAGE.replace(before, after)
            assert run(ITEM)[0] == 6
        weight = ('<div class="pdp-tabs__row"><dt class="pdp-tabs__key">Carton weight</dt>'
                  '<dd class="pdp-tabs__value">23.2kg</dd></div>')
        distance = weight.replace("Carton weight", "Distance between legs").replace("23.2kg", "110cm")
        carton = next(line for line in PAGE.splitlines() if "Carton 1" in line)
        fetch.return_value = PAGE.replace("</dl>", distance * 2 + carton + "</dl>")
        code, doc = run(ITEM)
        assert not code and doc["meta"]["carton_rows"] == 1
        assert doc["results"].count(dict(label="Distance between legs", value="110cm")) == 1
        fetch.return_value = fetch.return_value.replace("110cm", "125cm", 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("</dl>", carton.replace("W x D x L", "W x D x H") + "</dl>")
        assert run(ITEM)[0] == 6
        weighted = PAGE.replace("</dl>", weight + "</dl>")
        lamp = "\n".join(line for line in PAGE.splitlines() if "Carton 1" not in line)
        cases = (weighted, lamp, PAGE.replace(">1</dd>", ">2</dd>"))
        replies = []
        for page in cases:
            fetch.return_value = page
            replies.append(run(ITEM))
        assert [code for code, _ in replies] == [0, 0, 0], [code for code, _ in replies]
        assert replies[0][1]["results"][-1] == dict(label="Carton weight", value="23.2kg")
        assert [doc["meta"]["carton_rows"] for _, doc in replies] == [1, 0, 1]
        assert [doc["meta"]["carton_dimensions_partial"] for _, doc in replies] == [False, True, True]
        fetch.return_value = "\n".join(line for line in PAGE.splitlines()
                                       if "Number of cartons" not in line and "assembly" not in line) + "</html>"
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["declared_cartons"] is None and doc["meta"]["assembly_details"] is None
        assert doc["meta"]["carton_dimensions_partial"] is None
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
        result["checks"].extend(["cartons", "prices", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
