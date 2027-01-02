#!/usr/bin/env python3
"""Deterministic contract test: topics, group matching, suppression, sampling flags and failures, all offline."""
import json
from functools import partial
from pathlib import Path

import cli
from smoke_test import fixture, replies
from testkit import ask, failures

from contract_test import audit_skill


def checks() -> None:
    fixture()
    everyone = ask("figures", replies=replies)["results"]
    assert len(everyone) == 23 - 1 and {r["topic"] for r in everyone} == set(cli.TOPICS)
    trust = [r for r in ask("figures", "--topic", "police-trust", replies=replies)["results"]]
    assert trust[-1]["unit"] == "mean rating out of 10" and trust[-1]["estimate"] == 7.4
    assert trust[0]["unit"] == "% of people in the group" and trust[0]["estimate"] == 10.2

    # A suppressed figure is null with its reason, and a weak one keeps Stats NZ's warning.
    fear = ask("figures", "--topic", "fear", "--group", "transgender", replies=replies)
    hidden = [r for r in fear["results"] if r["estimate"] is None]
    assert len(hidden) == 3 and all("suppressed" in r["reliability"] for r in hidden) and not fear["meta"]["partial"]
    (taranaki,) = ask("figures", "--topic", "crime", "--group", "Taranaki", replies=replies)["results"]
    assert taranaki["flag"] == "*" and "caution" in taranaki["reliability"]
    disabled = ask("figures", "--topic", "crime", "--group", "disabled", replies=replies)["results"]
    assert [r["breakdown"] for r in disabled] == ["Disability status, WGSS", "Disability status, WGSS-E"]
    one = ask("figures", "--topic", "crime", "--group", "disabled", "--by", "disability status, wgss", replies=replies)
    assert len(one["results"]) == 1

    # The life-satisfaction mean column and groups without crime figures are never offered.
    offered = json.dumps(ask("groups", replies=replies)["results"])
    assert "Mean rating" not in offered and "organisation" not in offered and "Auckland" in offered
    ask("figures", "--group", "Mean rating", replies=replies, expect=2)
    assert "no suburb" in ask("figures", "--group", "Porirua", replies=replies, expect=2)["error"]["message"]
    assert "Published:" in ask("figures", "--by", "suburb", replies=replies, expect=2)["error"]["message"]
    ask("figures", "--topic", "burglary", expect=2)
    ask("figures", "--group", "", expect=2)

    # One odd record is skipped and named, a duplicate is not guessed at, and the rest still answer.
    ask("figures", "--by", "!!!", replies=replies, expect=2)
    for new in ("C17B,V28A,17.6", "C17B,V28A,17.6,NaN,", "C17B,V28A,17.6,2.4,,*", "C17B,V28A,n/a,2.4,", "C17B,V28A,176,2.4,", "C17B,V28A,17.6,2.4,?", "C17B,V28A,17.6,2.4,\nC17B,V28A,18,2.4,"):
        data = ask("figures", "--by", "region", "--topic", "crime", replies=partial(replies, old="C17B,V28A,17.6,2.4,", new=new))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
        assert data["meta"]["skipped"][0].startswith("Auckland: Crime")
    na = ask("figures", "--topic", "crime", "--group", "Auckland",
             replies=partial(replies, old="17.6,2.4,", new="...,,"))
    assert na["results"][0]["reliability"] == "not applicable"
    ask("figures", replies=partial(replies, old="estimate", new="value"), expect=6)
    ask("figures", replies=lambda url: replies(url).replace(b"-v2.zip", b"-v2.csv"), expect=6)
    failures("figures")
    failures("groups")


def main() -> int:
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
