#!/usr/bin/env python3
"""Check trimmed register markup offline and one public page live."""
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
    first = (fixtures / "page.html").read_text()
    second = first.replace("?page=0", "?page=1").replace("123", "124")
    notice = (fixtures / "notice.html").read_text()
    with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli, "fetch") as fetch, patch.object(
            cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = clock.strptime("2026-12-23", "%Y-%m-%d")
        fetch.return_value = first
        result = cli.run(["search", "missing"])
        assert result["error"]["code"] == 6 and not result["meta"]["paging_complete"]
        fetch.side_effect = [first, second]
        result = cli.run(["search", "missing", "--pages", "2"])
        assert "error" not in result and result["results"] == [] and result["meta"]["paging_complete"]
        fetch.side_effect = [first, second]
        result = cli.run(["search", "sample", "--pages", "3"])
        assert result["meta"]["paging_complete"] and result["meta"]["scanned"] == 2
        assert [r["number"] for r in result["results"]] == ["123", "124"]
        assert result["results"][0]["trade_name"] == "Example & Co"
        for bad in (first, second.replace("124", "123"), second.replace("15 December", "14 December"),
                    second.replace("notice-city", "notice-town"), second[:-10],
                    second.replace("December 2026", "December 2025")):
            fetch.side_effect = [first, bad, bad]
            assert cli.run(["search", "Sample", "--pages", "2"])["error"]["code"] == 6
        fetch.side_effect = None
        fetch.return_value = first.replace("<table>", '<input value="Sample" name="s"><table>')
        assert cli.run(["search", "sample"])["error"]["code"] == 6
        fetch.return_value = notice.replace("<html>", "<html><!--").replace("</html>", "--></html>")
        assert cli.run(["notice", "123"])["error"]["code"] == 6
        fetch.return_value = notice
        result = cli.run(["notice", "123"])
        assert result["meta"]["latest_data"] == "2026-10-11"
        assert result["results"][0]["penalty_aud"] == "100.00"
        assert cli.run(["notice", "124"])["error"]["code"] == 6
        # Individual notices carry separate name fields. Neither belongs in the response.
        extra = "".join(
            f'<div class="field--name-field-penalty-notice-{key} field--type-string">'
            f'<div class="field__label">{key}</div><div class="field__item">OMIT-{key}</div></div>'
            for key in ("surname", "name"))
        fetch.return_value = notice.replace("</html>", extra + "</html>")
        assert cli.run(["notice", "123"])["results"] == result["results"]
        fetch.return_value = fetch.return_value.replace("notice-name ", "notice-unknown ")
        assert cli.run(["notice", "123"])["error"]["code"] == 6
        fetch.return_value = notice.replace("$100.00", "<del>$100.00</del>")
        assert cli.run(["notice", "123"])["error"]["code"] == 6
        fetch.return_value = notice.replace("$100.00", "100")
        assert cli.run(["notice", "123"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="20")
        assert cli.run(["search", "A"])["error"]["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run(["notice", "123"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(["search", "A"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture register paging, individual notice privacy and errors")
    live = cli.run(["search", "a"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", live["error"]["message"])
        raise SystemExit(0)
    assert "error" not in live, live.get("error")
    assert live["results"] and live["meta"]["scanned"] == min(cli.PAGE_SIZE, live["meta"]["total"])
    print("[PASS] live", live["meta"]["latest_data"], live["meta"]["total"], "notices")
