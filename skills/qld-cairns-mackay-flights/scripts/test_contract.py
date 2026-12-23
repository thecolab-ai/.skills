#!/usr/bin/env python3
"""Offline public visibility, freshness and query checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*(args or ("arrivals", "--airport", "CNS")), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    first, second = data["flights"]
    first["status"]["staff"] = "excluded"
    data["flights"].append(dict(first, id="3", public="N", flight="excluded"))
    data["count"] = 3
    result = probe(0, data, "arrivals", "--airport", "cns", "--flight", "xx234", "--date", "2026-12-23")
    assert result["meta"]["total"] == 1 and "excluded" not in json.dumps(result)
    assert result["results"][0]["flight"] == "ZZ01" and result["results"][0]["public_status"] is None
    second["status"]["public"] = "Cancelled"
    assert probe(0, data, "departures", "--airport", "MKY")["results"][0]["public_status"] == "Cancelled"
    probe(2, data, "arrivals", "--airport", "ZZZ")
    probe(2, data, "arrivals", "--airport", "CNS", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--airport", "CNS", "--date", "2026-12-24")
    for bad in (dict(stale=True), dict(count=2), dict(next="page2"), dict(flights=[], count=0),
                dict(sourceTimestamp="2026-12-23T08:30:00Z"), dict(sourceTimestamp="2026-12-23T10:00:00Z"),
                dict(flights=[first, first], count=2)):
        probe(6, dict(data, **bad))
    for change in (dict(public="?"), dict(status={}), dict(port=None), dict(scheduled=None),
                   dict(scheduled="2026-12-23T18:15:00+11:00")):
        probe(6, dict(data, count=1, flights=[dict(first, **change)]))
    probe(4, data, failure=cli.nzfetch.Blocked("blocked"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
