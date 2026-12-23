#!/usr/bin/env python3
"""Check the SkillSelect command against a fixed public round."""
import json
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    for changed in ("", BLOCK[:-500], BLOCK.replace("189", "491"),
                    BLOCK.replace("Minimum points score", "Score"), BLOCK.replace("20,000", "20,00"),
                    BLOCK.replace("15 October 2026", "16 October 2026", 1),
                    BLOCK.replace("15 October 2026", "15 October 2030"),
                    BLOCK.replace("85", "N/A"), BLOCK + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    for term in (" ", "NoSuchOccupation"):
        fixture(BLOCK, 2, "--occupation", term)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
