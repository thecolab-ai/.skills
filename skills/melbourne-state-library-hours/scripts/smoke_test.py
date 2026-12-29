#!/usr/bin/env python3
"""Check notices, service hours and upstream failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    source = "".join(sample)
    for final, expected in ((cli.URL + "/", 0), (cli.URL + "/other", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final)):
            assert run()[0] == expected
    with patch.object(cli, "fetch_text") as fetch:
        assert run("--today")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = source
        code, data = run()
        assert not code and data["meta"]["announcements"] == ["Holiday notice"]
        assert data["meta"]["total_sections"] == len(data["results"]) == 5
        assert data["results"][0]["lines"][1] == "Closed on sample holiday."
        assert data["results"][-1]["lines"] == ["Closed 24 December", "Requests close 4pm"]
        fetch.return_value = "".join(sample[1:])
        assert run()[1]["meta"]["announcements"] is None
        for bad in ("", source[:-10], source.replace("holiday", "day"), source.replace("Exhibitions", "X"),
                    source.replace("<li>", "<td>"), source.replace("announcement-bar-inner", "new"),
                    source + '<link rel = "nofollow NEXT" href="?p=2">',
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
    print("[PASS] fixture notices, sections and failures")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert {cli.plain(title) for title in cli.REQUIRED}.issubset(
        {cli.plain(r["section"]) for r in data["results"]})
    print("[PASS] live library sections", data["meta"]["total_sections"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
