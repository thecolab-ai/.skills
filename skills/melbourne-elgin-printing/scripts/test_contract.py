#!/usr/bin/env python3
"""Offline print price tests."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        assert run("--section", "prices")[0] == run("--page", "2")[0] == 2
        fetch.assert_not_called()
        assert run()[0] == 6  # missing all but one section
        with patch.object(cli, "SECTIONS", {"colour": cli.SECTIONS["colour"]}):
            fetch.return_value = PAGE.replace("2026-", "2099-")
            assert run()[0] == 6, "future revision"
            for value in ("</html>", "QTY", "A3", "colour".upper(), "251-500", "55c", "3000+", "+GST", "+11:00"):
                fetch.return_value = PAGE.replace(value, "")
                assert run()[0] == 6, value
            fetch.return_value = PAGE.replace("</html>", '<a class="next" href="/more">2</a></html>')
            assert run()[0] == 6, "unread next page"
            fetch.return_value = PAGE.replace("3000+", "3001+").replace("2026-", "2018-")
            code, doc = run()
            assert not code and not doc["results"][0]["warnings"]
            assert doc["meta"]["latest_data"].startswith("2018") and "unknown" in doc["meta"]["note"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, doc = run()
        assert code == 4 and doc["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5
    grid = ("<h5>FINISHING TYPE</h5><h5>COST</h5><h5>MIN</h5>"
            + "".join(f'<div class="cell bde-text">{v}</div>'
                      for v in ("Stapling (hand)", "25c", "", "Folding", "25c", "Min $8.00")))
    first, last = cli.section_data("finishing", "FINISHING", "", grid)["rows"]
    finishing = '<h3>FINISHING</h3><div class="table bde-grid">' + grid + '</div>'
    damaged = PAGE.replace("66c", "").replace("</html>", finishing + "</html>")
    with patch.object(cli, "SECTIONS", {k: cli.SECTIONS[k] for k in ("colour", "finishing")}), \
            patch.object(cli.nzfetch, "fetch_text", return_value=damaged):
        for args in ((), ("--section", "finishing")):
            code, doc = run(*args)
            assert not code and doc["meta"]["partial"]
            assert doc["meta"]["total"] == 2 and doc["meta"]["skipped_count"] == 1
            assert list(doc["meta"]["skipped_sections"]) == ["colour"]
            assert doc["results"][0]["rows"] == [first, last]
        assert run("--section", "colour")[0] == 6
    assert first["rates"]["MIN"] is None and last["rates"]["MIN"] == "Min $8.00"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["rates", "quantity bands", "network failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
