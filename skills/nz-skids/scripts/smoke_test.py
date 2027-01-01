#!/usr/bin/env python3
"""Exercise sKids location and hours handling."""
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    menu, page = [(root / f).read_text() for f in ("menu.html", "site.html")]
    query = ["--site", "addington"]
    def reply(text, url=cli.BASE):
        return text.encode(), "text/html", url

    site = cli.BASE + "addington/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("--search", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = reply(re.sub(r"<a .*?</a>", "", menu, flags=re.S))
        assert run("--search", "Botany")[0] == 6
        fetch.return_value = reply(menu.replace('<a title="Addington"', '<!--<a title="Addington"')
                                   .replace("</html>", "--></html>"))
        assert run("--search", "Botany")[0] == 6
        fetch.return_value = reply(menu, site)
        assert run("--search", "Botany")[0] == 6
        fetch.return_value = reply(menu)
        code, data = run("--search", "BOTANY")
        assert code == 0 and data["meta"]["listed"] == 2 and data["results"][0]["slug"] == "botany-downs"
        assert data["meta"]["latest_data"].startswith("2025-05-28") and data["meta"]["hours_effective_date"] is None
        assert run("--site", "../")[0] == run("--search", "unknown")[0] == 2
        fetch.side_effect = [reply(menu), reply(page)]
        assert run(*query)[0] == 6
        fetch.side_effect = [reply(menu), reply(page, site)]
        code, data = run(*query)
        assert not code and data["meta"]["latest_data"].startswith("2026-12-21")
        assert data["results"][0]["programme_hours"] == [
            "After School Care: 3:00-6:00pm", "Holiday Programme Care: Available at sKids Selwyn House"]
        fetch.side_effect = [reply(menu), reply(page.replace("</p>", "</p><p>Enrolled pupils only.</p>"), site)]
        assert run(*query)[1]["results"][0]["programme_hours"][-1] == "Enrolled pupils only."
        for bad in ("", menu[:-12], menu.replace("botany-downs", "addington"), menu + '<a rel="next">'):
            fetch.side_effect = [reply(bad)]
            assert run(*query)[0] == 6
        for bad in ("", page[:-10], page.replace("addington", "other"), page.replace("2026", "2099"),
                    page.replace("Programme Hours", "Info"), page.replace("3:00-6:00pm", ""),
                    page.replace("uncode_text_column", "other"), page.replace("modified_time", "published_time")):
            fetch.side_effect = [reply(menu), reply(bad, site)]
            assert run(*query)[0] == 6
        fetch.side_effect = [reply(menu), cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture locations, notes, metadata and network failures")
    code, data = run("--site", "boulcott")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] > 1 and data["results"][0]["programme_hours"]
        print("[PASS] live directory and Boulcott programme hours")
