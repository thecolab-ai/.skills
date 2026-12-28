#!/usr/bin/env python3
"""Offline repository and ALDI Mobile contracts."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures, run, sample_page

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_answers():
    page, _ = sample_page()
    page = page.replace("10 select destinations", "1 select destinations").replace(
        "25 select destinations", "2 select destinations")
    page = page.replace("</html>", " Family Plans can be added to a Pay As You Go plan. If you have an existing "
                        "Plan on your service and select another Plan before expiry, you will forfeit any remaining credits "
                        "and/or data. Switch to any of the eligible plans above and you will receive the Double Data "
                        "associated with that plan. </html>")

    def group(title, name):
        return (f'<h4>{title}</h4><p>Conditions.</p><ul class="country_list">'
                f'<li><img alt="flag">{name}</li></ul>')

    groups = (group("UNLIMITED Standard International Calls and SMS", "New Zealand") +
              group("INCLUDED Standard International Calls and SMS", "South Africa") +
              group("INCLUDED<span> </span>International Landline Calls Only", "Poland"))
    page = page.replace("</html>", groups * 2 + "</html>")
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        for value in ("AUD 31.00", "“$31”", "A$31", "31.00", "+31", "٣١"):
            code, data = run("--price", value)
            assert not code and [r["price_aud"] for r in data["results"]] == [31]
        fetch.reset_mock()
        for value in ("−31", "－31", "&#45;31", "3'1", "31.40", "$31 AUD extra"):
            assert run("--price", value)[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert not code
        assert all(r["sim_types"] == ["Physical SIM", "eSIM"] and r["auto_recharge_available"] for r in data["results"])
        assert data["meta"]["international_destinations"] == {
            "unlimited_calls_sms": ["New Zealand"], "limited_calls_sms": ["South Africa"],
            "limited_landline_only": ["Poland"]}
        assert "bonus of the new plan" in data["meta"]["double_data"]["terms"]
        assert "before expiry forfeits" in data["meta"]["rollover"]["Family"]
        assert "forfeits" not in data["meta"]["rollover"]["Mobile"]
        assert cli.plain("‘Tūrkiye’–NZ") == cli.plain("Turkiye NZ")
        for bad in (page.replace("Poland", "New Zealand"), page.replace("Poland", "Chile", 1),
                    page.replace("International Landline Calls Only", "Unclear", 1),
                    page.replace("Conditions.", "<em>Conditions.</em>", 1).replace("New Zealand", "Chile", 1),
                    page.replace("International Landline Calls Only", "Unclear"),
                    page.replace("1 select destinations", "3 select destinations"),
                    '<link rel="canonical" href="https://www.aldimobile.com.au/">' + page):
            fetch.return_value = bad
            assert run()[0] == 6

        fetch.return_value = page.replace("22GB 22GB", "22GB 23GB")
        code, data = run()
        assert not code and data["meta"]["skipped"] == [{"price_aud": 77, "plan": "Family"}]
        assert [row["price_aud"] for row in data["results"]] == [31]
        assert run("--price", "77")[0] == 6
        fetch.return_value = page.replace("Plan 22GB 22GB", "Plan 22GB 22GB $88 5G Family Plan 22GB 22GB")
        assert run()[0] == 6
        fetch.return_value = page.replace("2 select destinations", "3 select destinations", 1)
        assert run()[1]["meta"]["skipped"] == [{"price_aud": 31, "plan": "Mobile"}]
        for first, price, kind in ((True, 31, "Mobile"), (False, 77, "Family")):
            head, last = page.rsplit("110Mbps", 1)
            fetch.return_value = (page.replace("110Mbps", "?", 1) if first else head + "?" + last)
            code, data = run()
            assert not code and data["meta"]["skipped_count"] == 1
            assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
            assert data["meta"]["skipped"] == [{"price_aud": price, "plan": kind}]
            assert [r["price_aud"] for r in data["results"]] == ([77] if first else [31])
            assert run("--price", str(price))[0] == 6
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([]) == 0
        assert "Skipped 1 $77 Family" in output.getvalue() and "limited landline only | Poland" in output.getvalue()


def check_odd_cards():
    page, _ = sample_page()
    with patch.object(cli, "fetch_text") as fetch:
        for bad in (page.replace("$31", "$35"), page.replace("31-5g", "35-5g"),
                    page.replace("$31 5G Mobile", "$31 5G Family")):
            fetch.return_value = bad
            assert run()[0] == 6 and run("--price", "31")[0] == 6
        for before, after, price in (("110Mbps", "0Mbps", 31), ("up to 3", "up to 0", 77),
                                     ("Auto Recharge Available", "Auto Recharge Available: No", 31)):
            fetch.return_value = page.replace(before, after, 1)
            code, data = run()
            assert not code and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0]["price_aud"] == price
            assert run("--price", str(price))[0] == 6
        roaming = '<h4>Roaming</h4><p>Info.</p><ul class="country_list"><li>Japan</li></ul>'
        fetch.return_value = page.replace("</html>", roaming + "</html>")
        code, data = run()
        assert not code and data["meta"]["international_destinations"] is None


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check_answers()
    check_odd_cards()
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
