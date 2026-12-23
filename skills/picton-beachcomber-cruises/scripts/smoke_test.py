#!/usr/bin/env python3
"""Check conditional price cells and the public list."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text(encoding="utf-8")


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["returned"] == len(data["results"])
    return code, data


def check_fixture():
    groups = {k: (v, 1) for k, (v, _) in cli.SECTIONS.items()}
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch, patch.object(cli, "SECTIONS", groups):
        assert invoke("  ")[0] == 2 and not fetch.called
        code, result = invoke("test")
        assert not code and result["meta"]["total"] == 2
        assert result["meta"]["latest_data"] == "2026-11-17T01:17:22+00:00"
        boat, walk = result["results"]
        assert list(boat["prices"].values()) == ["$ 101", "$ 61", "Free"]
        assert list(walk["prices"].values()) == ["$ 123", "N/A", "N/A"]
        assert invoke("CHARLOTTE")[1]["results"] == [walk]
        assert invoke("missing")[0] == 2
        for bad in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("2026", "2999"),
                    SAMPLE.replace("Adults 15+", "Adults 16+"), SAMPLE.replace("101", ""),
                    SAMPLE.replace("example-walk", "example-boat"), SAMPLE.replace("/marlborough", "//elsewhere"),
                    SAMPLE.replace(' w-condition-invisible"><div>Free', '"><div>Free'),
                    SAMPLE.replace("NZD", "AUD"), SAMPLE.replace("<html>", '<html><a rel="next">'),
                    SAMPLE.split("Package name")[0] + "</div></div></div></html>"):
            fetch.return_value = bad
            assert invoke()[0] == 6
        fetch.return_value = SAMPLE.replace("2026", "2020")
        assert "Validity dates unknown" in invoke()[1]["meta"]["note"]
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: hidden cells, N/A, age bands and errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] == len(data["results"]) >= 28
    assert len({r["group"] for r in data["results"]}) == 2
    print("[PASS] live cruise and Queen Charlotte Track price groups")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
