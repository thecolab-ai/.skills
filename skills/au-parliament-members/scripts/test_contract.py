#!/usr/bin/env python3
"""Offline roster and CLI checks."""
import io
import json
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


INDEX = ('<a href="representatives.xml">representatives.xml</a> 2026-12-15 16:07 204K '
         '<a href="senators.xml">senators.xml</a> 2026-12-15 16:07 103K ')


def invoke(expected, body=b"", args=("house", "new england"), index=INDEX, failure=None, directory=cli.ROOT, final=None):
    out = io.StringIO()
    replies = [(index.encode(), "", directory), failure or (body, "", final or cli.ROOT + cli.FILES.get(args[0], ""))]
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=replies):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_vacancies():
    house = ET.fromstring(smoke_test.roster())
    house.remove(house[-1])
    data = invoke(0, ET.tostring(house))
    assert data["meta"]["total"] == 149 and data["results"][0]["division"] == "New England"
    assert data["meta"]["partial"] and "149" in data["meta"]["warnings"][0]
    missing = invoke(2, ET.tostring(house), ("house", "Seat 148"))
    assert missing["meta"]["partial"] and "unknown" in missing["error"]["message"]

    senate = ET.fromstring(smoke_test.roster(True))
    senate.remove(senate[-1])
    for area, count in (("NT", 1), ("NSW", 12)):
        data = invoke(0, ET.tostring(senate), ("senate", area))
        assert data["meta"]["total"] == 75 and len(data["results"]) == count
        assert data["meta"]["partial"] and "NT" in data["meta"]["warnings"][0]
    senate.remove(senate[-1])
    missing = invoke(6, ET.tostring(senate), ("senate", "NT"))
    assert "unknown" in missing["error"]["message"]
    assert missing["meta"]["partial"] and missing["meta"]["total"] == 74
    assert "NT" in " ".join(missing["meta"]["warnings"])
    del senate[0].attrib["party"]
    invoke(6, ET.tostring(senate), ("senate", "NT"))


def check_bad_records():
    changed = ET.fromstring(smoke_test.roster())
    changed[-1].tag = "odd"
    partial = invoke(0, ET.tostring(changed))
    assert partial["meta"]["skipped"] == 1 and partial["results"][0]["division"] == "New England"
    assert any("Seat 148" in warning and "odd" in warning for warning in partial["meta"]["warnings"])
    invoke(6, ET.tostring(changed), ("house", "Seat 148"))
    ET.SubElement(changed, "link", rel=" Next ")
    invoke(6, ET.tostring(changed))
    invoke(6, smoke_test.roster().replace(b"Seat 0", "Seāt–1".encode()))
    for senate, index, args, expected in ((True, 0, ("senate", "ACT"), 2),
                                          (False, -1, ("house", "New England"), 1)):
        root = ET.fromstring(smoke_test.roster(senate))
        bad = root[index]
        del bad.attrib["fromwhy"]
        data = invoke(0, ET.tostring(root), args)
        meta = data["meta"]
        assert len(data["results"]) == expected and meta["partial"]
        assert meta["affected"] == 1 and meta["skipped"] == 0
        assert bad.get("division") in " ".join(meta["warnings"])
        own = invoke(0, ET.tostring(root), (args[0], bad.get("division")))
        assert own["results"][0]["entry_reason"] == "unknown"
        del bad.attrib["party"]
        meta = invoke(0, ET.tostring(root), args)["meta"]
        assert meta["partial"] and meta["skipped"] == meta["affected"] == 1
        assert meta["total"] == (75 if senate else 149)
        assert any("party" in w and bad.get("division") in w for w in meta["warnings"])

    senate = ET.fromstring(smoke_test.roster(True))
    senate[0].set("fromdate", "bad")
    senate[1].set("division", "Unknown")
    del senate[2].attrib["id"]
    data = invoke(0, ET.tostring(senate), ("senate", "NSW"))
    assert data["meta"]["skipped"] == 3 and len(data["results"]) == 9
    house = ET.fromstring(smoke_test.roster())
    house.append(house[-1])
    data = invoke(0, ET.tostring(house))
    assert data["meta"]["skipped"] == 1 and data["meta"]["total"] == 150


def check_dates():
    house = smoke_test.roster()
    for day in ("2026-12-24", "2026-09-24"):
        data = invoke(0, house, index=INDEX.replace("2026-12-15", day))
        assert data["meta"]["latest_data"] == day and not data["meta"]["warnings"]
        assert not data["meta"]["partial"]
    data = invoke(0, house, index=INDEX.replace("2026-12-15", "2026-09-23"))
    assert data["results"] and data["meta"]["partial"]
    assert "90 days" in data["meta"]["warnings"][0]
    invoke(6, house, index=INDEX.replace("2026-12-15", "2026-12-25"))


def check_roster():
    smoke_test.check_fixture()
    house = smoke_test.roster()
    senate = smoke_test.roster(True)
    invoke(6, house, index=INDEX + "<a rel = 'NeXt' href='?page=2'>Next</a>")
    invoke(6, house, index=INDEX + '<a href="?page=2">Next</a>')
    invoke(6, house, index=INDEX + '<a href="/members/?sort=date&amp;page=2">2</a>')
    invoke(6, house, directory=cli.ROOT + "archive/")
    invoke(6, house, final=cli.ROOT + cli.FILES["senate"])
    rows = invoke(0, house)
    assert rows["meta"]["latest_data"] == "2026-12-15" and len(rows["results"]) == 1
    assert invoke(0, senate, ("senate", "act"))["meta"]["returned"] == 2
    assert invoke(0, senate, ("senate", "QLD"))["results"][0]["division"] == "Queensland"
    for name, code in [("New–South Wales", "NSW"), ("Victoria", "VIC"), ("Queensland", "QLD"),
                       ("Western Australia", "WA"), ("‘South Austrālia’", "SA"), ("Tasmania", "TAS"),
                       ("Australian Capital Territory", "ACT"), ("Northern Territory", "NT")]:
        assert invoke(0, senate, ("senate", name))["results"] == invoke(0, senate, ("senate", code))["results"]
    for args in (["house", "unknown"], ["house", " "], ["senate", "ZZ"], ["house", "x", "--page", "2"]):
        invoke(2, house, args)
    for index in ("", INDEX * 2, INDEX.replace("2026", "2027")):
        invoke(6, house, index=index)
    check_vacancies()
    check_dates()
    check_bad_records()
    invoke(6)
    invoke(6, b"<members/>")
    invoke(6, house[:-20])
    invoke(6, senate.replace(b"Queensland", b"Victoria", 1), ["senate", "ACT"])
    for old, new in ((b"Seat 0", b"Seat 1"), (b'id="new"', b'id="0"'), (b"firstname", b"other"),
                     (b"9999-12-31", b"2025-12-31"), (b"2025-12-08", b"2028-01-01"),
                     (b"representatives", b"senate")):
        assert old in house
        invoke(6, house.replace(old, new))
    invoke(4, failure=cli.nzfetch.Blocked("403"))
    invoke(5, failure=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, failure=limited)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_roster()
        report["checks"].append("chambers, invalid seats, duplicate IDs, file dates and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
