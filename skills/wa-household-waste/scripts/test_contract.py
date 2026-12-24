#!/usr/bin/env python3
"""Check both facility tables with synthetic records."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = (F["intro"] + '<table title="Metropolitan Facilities">' + F["header"] + '<tbody>' + F["metro"]
        + '</tbody></table><table title="Non Metropolitan Facilities" class="regional">' + F["header"]
        + '<tbody>' + F["regional"] + '</tbody></table></html>')


def check_sites():
    def run(*args, page=PAGE, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            return cli.run(list(args))

    data = run()
    assert data["meta"]["returned"] == data["meta"]["total"] == 2
    first, last = data["results"]
    assert first["hours"].splitlines() == ["Friday 12:00 - 3:00pm", "Saturday 10am - 2pm", "Closed on Public Holidays"]
    assert last["hours"].endswith("(Closed Christmas Day & Easter Sunday)")
    assert last["contact"] == "0000 0001 or 0000 0002"
    assert run("--search", "TestVille")["results"] == [last]
    assert run("--area", "metro", "--search", "council")["results"] == [first]
    for args in (("--area", "unknown"), ("--search", " "), ("--search", "missing"),
                 ("--area", "regional", "--search", "Sample")):
        assert run(*args)["error"]["code"] == 2
    for wrong in (PAGE[:-10], PAGE.replace("2 Household", "3 Household"),
                  PAGE.replace("Closed Christmas", "Missing"), PAGE.replace("Location", "Notes"),
                  PAGE.replace("Test Landfill", "Example Centre"), PAGE.replace(F["regional"], ""),
                  PAGE.replace("0000 0000", ""), PAGE.replace("<td>", '<td colspan="2">', 1),
                  PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        assert run(page=wrong)["error"]["code"] == 6
    assert run(failure=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(failure=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    from contract_test import run_contract_test
    check_sites()
    raise SystemExit(run_contract_test(ROOT))
