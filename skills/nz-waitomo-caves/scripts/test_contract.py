#!/usr/bin/env python3
"""Offline command and source contracts."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import sys
from pathlib import Path

from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TERMS, RATES, check_fixture, replies, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_fares():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        fetch.side_effect = replies()
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["glowworm"]) == 0
        assert "Children under 4" in out.getvalue() and "2%" in out.getvalue()
        # Earlier terms exposed only the general dates, GST and card fee.
        general = TERMS.split("<p>", 1)[0] + "</html>"
        hidden = TERMS.replace("<p>", "<!--<p>", 1).replace("</html>", "--></html>")
        fetch.side_effect = replies(terms=hidden)
        assert invoke()[1]["meta"]["fare_terms"] is None
        fetch.side_effect = replies(terms=general)
        code, data = invoke()
        assert code == 0 and len(data["results"]) == 4
        assert data["meta"]["partial"] and data["meta"]["fare_terms"] is None
        assert "unavailable" in data["meta"]["notice"] and "2%" in data["meta"]["card_fee"]
        fetch.side_effect = [replies()[0], cli.nzfetch.FetchError("terms unavailable")]
        assert invoke()[0] == 5
        fetch.side_effect = replies(page="<!--" + SAMPLE + "--><p>Unavailable</p></html>")
        assert invoke()[0] == 6
        for old, new, category in [("39 Child", "<del>39</del> Child", "Child"),
                                   ("39 Child", "Free Child", "Child"), ("Adult", "Other", "Adult")]:
            fetch.side_effect = replies(SAMPLE.replace(old, new))
            code, data = invoke("‘Waitomō–Glowworm Caves’")
            meta = data["meta"]
            assert not code and meta["partial"] and meta["skipped_count"] == 1
            assert category in meta["skipped"][0] and "Skipped 1" in meta["notice"]
            assert len(data["results"]) == 3 and all(r["category"] != category for r in data["results"])
            assert "Children under 4" in meta["fare_terms"] and "Additional children" in meta["fare_terms"]
        fetch.side_effect = replies(SAMPLE.replace("85", "86", 1))
        code, data = invoke()
        assert not code and "disagree" in data["meta"]["skipped"][0] and data["meta"]["returned"] == 3
        fetch.side_effect = replies(SAMPLE.replace("Child", "Chīld", 1))
        assert invoke()[1]["results"][1]["category"] == "Chīld"
        for terms in (TERMS.replace("until 30th", "until 29th", 1), TERMS.replace("Child age", "Age")):
            fetch.side_effect = replies(terms=terms)
            assert invoke()[0] == 6
        for kind, age in [("labyrinth", 12), ("abyss", 16)]:
            title = cli.TOURS[kind][1].split("Co. ")[1]
            rules = f"Minimum weight restriction of 45kg and minimum age is {age} years."
            if age == 12:
                rules += " Youth prices apply to ages 12–15. Family tickets cover two adults and two youths."
            paragraph = f"<p><strong>{title}</strong></p><p>{RATES}{rules}</p>"
            terms = TERMS.replace("</html>", paragraph + "</html>")
            assert cli.conditions(terms, now.return_value.date(), kind)["fare_terms"] == rules
            decimal = terms.replace("45kg", "45.5kg")
            assert cli.conditions(decimal, now.return_value.date(), kind)["fare_terms"] == rules.replace("45kg", "45.5kg")
            assert cli.tour_name(title.replace(" ", "—")) == kind


if __name__ == "__main__":
    check_fares()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies()), patch.object(cli.nztime, "now", return_value=datetime(2027, 10, 1)):
        assert "expired" in invoke()[1]["meta"]["notice"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
