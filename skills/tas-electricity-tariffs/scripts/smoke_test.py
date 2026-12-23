#!/usr/bin/env python3
"""Check abbreviated Tasmanian regulator tables and one live standing offer."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def table(rows):
    return "<table>" + "".join("<tr><td>" + "</td><td>".join(row) + "</td></tr>" for row in rows) + "</table>"


def page():
    s = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    return ("2026-27 Standing Offer electricity prices (GST inclusive) Note 1"
            + table([s["headers"], *s["rows"]])
            + "Note 1 most common tariffs only. Notes 2 and 3 Tariffs 31, 41 and 61 no longer for new connections."
            " Existing customers may remain. Note 4 Tariff 93 time periods: AEST: Mon-Fri Mon-Fri Sat-Sun. "
            "ADST: Peak Mon-Fri 8am-11am & 4pm-10pm, Off peak 11am-5pm, 10pm-8am & Sat-Sun. "
            "Notes 5 Tariff 22 no longer for new connections. Existing customers may remain. "
            "Note 6 Tariff 94 time periods: AEST: Mon-Fri Sat-Sun. ADST: Mon-Fri Sat-Sun. "
            "2026-27 Feed-in Tariff (FiT) Rates" + table(s["credit"]) + "<table></table></html>")


def fixtures():
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 7, 1)
        assert run("--tariff", "x")[0] == 2
        fetch.assert_not_called()
        source = page()
        fetch.return_value = source
        code, data = run()
        assert not code and len(data["results"]) == data["meta"]["total"] == 9
        rows = data["results"]
        assert rows[4]["warning"] and rows[4]["cents_per_kwh"]["Peak"] == "19.1234"
        assert rows[5]["cents_per_kwh"]["above_500_kwh_per_quarter"] == "23.1234"
        assert run("--tariff", "fit")[1]["results"][0]["gst"] == "excluded"
        for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
            clock.now.return_value = day
            assert run()[0] == 6
        clock.now.return_value = datetime(2027, 6, 30)
        assert run("--tariff", "31")[0] == 0
        for bad in ("", source[:-10], source.replace("excluding GST", "including GST"),
                    source.replace("23.1234", ""), source.replace("Note 4", ""), source.replace("ADST", "T"),
                    source.replace("per quarter", "per month"), source.replace("Note 2", "Note 6"),
                    source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture tariff bands, periods, GST, notes and failures")
    code, data = run("--tariff", "22")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"][0]["cents_per_kwh"]["first_500_kwh_per_quarter"]
    print("[PASS] live tariff 22", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
