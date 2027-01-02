#!/usr/bin/env python3
"""Check CDR response handling and one live holder query."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with (patch.object(cli.nzfetch, "fetch_json") as fetch,
          patch.object(cli, "datetime", wraps=datetime) as clock):
        clock.now.return_value = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for bad in (("bad",), ("holders", "--industry", "invalid"), ("holders", " "),
                    ("recipients", "--industry", "banking")):
            assert run(*bad)[0] == 2
        fetch.assert_not_called()
        for role, query in (("holders", "48123123124"), ("recipients", "money PARTNER")):
            row = sample[role]
            url = cli.ENDPOINTS[role][0]
            reply = {"data": [row], "links": {"self": url}, "meta": {}}
            fetch.return_value = reply
            code, data = run(role, query)
            assert not code and data["results"] == [row] and data["meta"]["source_count"] == 1
            assert data["meta"]["latest_data"] == row["lastUpdated"]
            assert run(role, "does-not-exist")[0] == 2
            for bad in (dict(reply, data=[]), dict(reply, data=[row, row]), dict(reply, data=[{}]),
                        dict(reply, links={"self": url, "next": url}),
                        dict(reply, data=[dict(row, lastUpdated="2039-01-01T10:12:34Z")]),
                        dict(reply, data=[dict(row, lastUpdated="")])):
                fetch.return_value = bad
                assert run(role)[0] == 6
            if role == "holders":
                fetch.return_value = reply
                assert run(role, "--industry", "energy")[0] == 2
                fetch.return_value = dict(reply, data=[dict(row, industries=["other"])])
                assert run(role)[0] == 6
            else:
                brand = row["dataRecipientBrands"][0]
                product = brand["softwareProducts"][0]
                product["status"] = "REMOVED"
                fetch.return_value = reply
                assert run(role)[1]["results"][0]["dataRecipientBrands"][0]["softwareProducts"][0]["status"] == "REMOVED"
                del product["status"]
                assert run(role)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("holders")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("holders")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("recipients")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture register lists, filters, nested status and failures")
    code, data = run("holders", "--industry", "banking")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all("banking" in r["industries"] for r in data["results"])
    print("[PASS] live banking brands", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
