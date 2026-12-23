#!/usr/bin/env python3
"""Run the trimmed two-event fixture and one public calendar check."""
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
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2027, 2, 13, tzinfo=cli.NZ)
        fetch.return_value = sample
        assert run("--search", " ")[0] == run("--unknown")[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["matches"] == data["meta"]["listed"] == 2
        assert data["meta"]["partial"] and data["meta"]["latest_data"] == "2027-02-14"
        cricket, rugby = data["results"]
        assert cricket["start_date"] == "2027-02-13" and cricket["end_date"] == "2027-02-14"
        assert rugby["title"] == "Blues v Hurricanes" and rugby["url"].startswith(cli.URL + "blues-")
        assert run("--search", "rUgBy")[1]["results"] == [rugby]
        assert run("--search", "Magicians")[1]["results"] == [cricket]
        assert run("--search", "unknown event")[0] == 2
        clock.now.return_value = datetime(2027, 2, 14, tzinfo=cli.NZ)
        assert run()[1]["results"] == [cricket]
        clock.now.return_value = datetime(2027, 2, 15, tzinfo=cli.NZ)
        assert run()[0] == 6
        clock.now.return_value = datetime(2027, 2, 13, tzinfo=cli.NZ)
        for bad in ("", "<html>blocked</html>", sample[:-15], sample.replace("event-date", "when", 1),
                    sample.replace("Sunday 14", "Monday 14"), sample.replace("event-item", "match", 1),
                    sample.replace(cli.URL, "https://example.invalid/", 1),
                    sample.replace("</div></div><footer>", '<a rel="next">More</a></div></div><footer>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture calendar, multi-day dates, filters and failures")
    code, data = run()
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert len(data["results"]) == data["meta"]["upcoming"] > 0
    assert all(r["url"].startswith(cli.URL) and r["start_date"] <= r["end_date"] for r in data["results"])
    print("[PASS] live upcoming listings", data["meta"]["upcoming"], "through", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
