#!/usr/bin/env python3
"""Check Queensland declarations and consistency between district count rounds."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(expected, payload=SAMPLE, args=("ALGESTER",)):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=payload), \
            patch.object(cli, "DISTRICTS", 1):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke(0)
    row, = data["results"]
    assert row["total"] == 35387 and row["informal"] == 1636
    assert [r["final_votes"] for r in row["candidates"]] == [None, None, 14353, 19398, None, None]
    assert row["winner_position"] == 4 and len(data["meta"]["source_urls"]) == 3
    assert data["meta"]["latest_data"].endswith("+10:00")
    for args in (["missing"], [".."], [" "], ["Algester", "--page", "2"]):
        invoke(2, args=args)
    for k, v in (("electionStub", "SGE2020"), ("declaredCandidateBallotOrder", 3),
                 ("declaredCandidateParty", "Wrong"), ("pollingDate", "2024-10-25T00:00:00.000Z")):
        bad = deepcopy(SAMPLE)
        bad[0]["declaredCandidates"][0][k] = v
        invoke(6, bad)
    for i, k, v in ((0, "declaredCandidates", []), (1, "formalVotes", 1), (1, "informalVotes", False),
                    (1, "candidates", []), (2, "candidates", SAMPLE[2]["candidates"][:1]),
                    (2, "lastUpdated", "2020-11-13T10:00:00+10:00"), (2, "countround", 2),
                    (2, "totalExhausted", 1), (2, "electorateName", "Other")):
        bad = deepcopy(SAMPLE)
        bad[i][k] = v
        invoke(6, bad)
    bad = deepcopy(SAMPLE)
    bad[2]["preferenceDistributionDetails"]["primary"][0]["primary"] += 1
    invoke(6, bad)
    invoke(4, [cli.nzfetch.Blocked("403")])
    invoke(5, [SAMPLE[0], cli.nzfetch.FetchError("unavailable")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, [limited])["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("district, ballot, totals, dates, declarations, upstream failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
