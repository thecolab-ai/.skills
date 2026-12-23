#!/usr/bin/env python3
"""Check port selection, result limits and malformed exports offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture, workbook
from contract_test import audit_skill


def probe(expected, *args, port="eden", body=None, now=NOW, failure=None):
    url = cli.EXPORT + cli.PORTS.get(port, "")
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body or workbook(), "", url), side_effect=failure):
        clock.now.return_value = now
        code = cli.main(["--port", port, *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    fixture()
    partial = probe(0, "--limit", "1")
    assert partial["meta"]["total"] == 2 and partial["meta"]["truncated"] and len(partial["results"]) == 1
    call = probe(0, "--ship", "test one", "--month", "2026-12", port="newcastle")
    assert call["meta"]["total"] == 1 and call["results"][0]["vessel"] == "Test One"
    probe(2, "--month", "2026-13")
    probe(2, "--limit", "0")
    probe(2, "--ship", "Test")
    probe(2, port="unknown")
    probe(6, now=NOW + timedelta(days=2))
    probe(6, body=workbook()[:-40])
    for change in (lambda r: r.clear(), lambda r: r[0].reverse(), lambda r: r[1].pop(),
                   lambda r: r.append(r[-1]), lambda r: r[1].__setitem__(2, 46379.25)):
        probe(6, body=workbook(change))
    probe(5, failure=cli.nzfetch.FetchError("unavailable"))
    probe(4, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
