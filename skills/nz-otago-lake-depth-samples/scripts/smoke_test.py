#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


CLOCK = None  # set to an ISO time to test at that moment


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(CLOCK).astimezone(tz)


def clock():
    return patch.object(cli, "datetime", Fixed) if CLOCK else nullcontext()


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text, exception or function of the request)."""
    def reply(url, **sent):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found(sent) if callable(found) else found
    out = io.StringIO()
    with clock(), patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
        got = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert got == code, (argv, got, data.get("error"))
    assert data["meta"]["source_url"] and data["meta"]["publisher"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_failures(pages, *argv):
    """Blocks, outages, a moved page and damaged replies are errors, never empty answers."""
    first = next(iter(pages))
    errors = cli.nzfetch
    limited = ask(*argv, pages={**pages, first: errors.RateLimited("HTTP 429", retry_after="50")}, code=4)
    assert limited["error"]["retry_after"] == "50"
    ask(*argv, pages={**pages, first: errors.Blocked("HTTP 403")}, code=4)
    ask(*argv, pages={**pages, first: errors.FetchError("timed out")}, code=5)
    ask(*argv, pages={**pages, first: errors.UnexpectedReply("HTTP 404")}, code=6)
    for damaged in ("", "<html><body>Something else</body></html>", "[]", "{}"):
        ask(*argv, pages={**pages, first: damaged}, code=6)


from urllib.parse import parse_qsl

CLOCK = "2026-12-30T07:00:00+00:00"


def portal(stored):
    """Answer an export the way the portal does: only the series asked for, only in the period, twenty at most."""
    def reply(sent):
        form = dict(parse_qsl(sent["data"].decode()))
        names = [form[key] for key in form if key.endswith(".DatasetName")][:20]
        names = [item["Identifier"] for item in stored["Datasets"] if item["Identifier"] in names]
        rows = [{**row, "Points": [point for point in row["Points"] if point["Dataset"] in names]} for row in stored["Rows"]
                if form["StartTime"].replace(" ", "T") <= row["Timestamp"][:16] <= form["EndTime"].replace(" ", "T")]
        rows = [row for row in rows if any(point["Value"] is not None for point in row["Points"])]
        return json.dumps({**stored, "Datasets": [item for item in stored["Datasets"] if item["Identifier"] in names], "Rows": rows, "NumRows": len(rows)})
    return reply


def check_fixtures():
    stored = json.loads(fixture("export.json"))
    listed = json.loads(fixture("series.json"))
    pages = {cli.SITES: fixture("sites.json"), cli.EXPORT: portal(stored), **{cli.SERIES + key: json.dumps(value) for key, value in listed.items()}}

    assert [row["site_code"] for row in ask("sites", pages=pages)["results"]] == ["FA864", "EV286", "EV287", "FA815"]
    data = ask("latest", "--lake", "lake hayes", pages=pages)
    rows = {(row["layer"], row["measure"]): row for row in data["results"]}
    assert len(rows) == 11 and not data["meta"]["partial"]
    top = rows["EPI (upper layer)", "Nitrate Nitrogen"]
    assert (top["value"], top["unit"], top["sampled_at"], top["approval"], top["grade"]) == (0.0117, "g/m³", "2026-11-11T12:10:00+12:00", "Reflected", "Unknown")
    assert rows["HYP (deep layer)", "Nitrate Nitrogen"]["value"] == 0.084 and rows["10 m", "pH"]["unit"] == "pH units"
    assert "E-Coli MPN at Lake Hayes at Mid Lake HYP (2018-12-13)" in data["meta"]["notes"][0] and "provisional" in data["meta"]["council_statements"][0]
    print("[PASS] fixture latest value per layer and measure, with an old series named")

    both = ask("samples", "--site", "EV286", "--measure", "nitrate", "--from", "2026-10-01", pages=pages)
    assert [row["sampled_at"][:7] for row in both["results"]] == ["2026-11", "2026-10"] and both["meta"]["period_to"] == "2026-12-30"
    cut = ask("samples", "--lake", "Hayes", "--limit", "1", pages=pages)["meta"]
    assert cut["truncated"] and cut["returned"] == 1 < cut["matched"]
    none = ask("samples", "--site", "EV286", "--from", "2026-12-01", pages=pages)
    assert none["results"] == [] and "2026-11-11" in none["meta"]["notes"][0]
    print("[PASS] fixture period, limit and a period without samples")

    dropped = {**stored, "Datasets": stored["Datasets"][1:]}
    short = ask("latest", "--site", "EV286", pages={**pages, cli.EXPORT: portal(dropped)})
    assert short["meta"]["partial"] and "left this series out" in short["meta"]["skipped"][0]["reason"]
    odd = json.loads(json.dumps(stored).replace('"Value": 0.0117', '"Value": "NaN"'))
    bad = ask("latest", "--site", "EV286", pages={**pages, cli.EXPORT: portal(odd)})
    assert bad["meta"]["partial"] and "'NaN'" in str(bad["meta"]["skipped"]) and len(bad["results"]) == 2
    zero = json.loads(json.dumps(stored).replace('"Value": 0.0117', '"Value": 0.0'))
    assert "detection limit" in ask("latest", "--site", "EV286", pages={**pages, cli.EXPORT: portal(zero)})["meta"]["notes"][0]
    print("[PASS] fixture left-out series, unusable values and published zeros")

    bare = json.loads(pages[cli.SITES])
    empty = next(item["LocationId"] for item in bare["Data"] if item["LocationIdentifier"] == "FA864")
    new = ask("latest", "--lake", "Hayes", pages={**pages, cli.SERIES + str(empty): "[]"})
    assert len(new["results"]) == 7 and "no series" in new["meta"]["skipped"][0]["reason"]
    top = next(str(item["LocationId"]) for item in bare["Data"] if item["LocationIdentifier"] == "EV286")
    extra = {**listed[top][0], "ParameterName": "Silica", "DisplayText": "Silica.LabData@EV286", "IDNumber": 1}
    undated = {**listed[top][0], "ParameterName": "Iron", "DisplayText": "Iron.LabData@EV286", "StartTime": None, "EndTime": None}
    odd = ask("latest", "--site", "EV286", pages={**pages, cli.SERIES + top: json.dumps([*listed[top], extra, undated]), cli.UNITS + "1": '{"Calculations": []}'})
    assert len(odd["results"]) == 3 and [item["record"] for item in odd["meta"]["skipped"]] == ["Silica.LabData@EV286", "Iron.LabData@EV286"]
    print("[PASS] fixture a new site, an unknown unit or an undated series does not hide the other results")

    for wrong in (["--lake", "Taupo"], ["--site", "XX1"], ["--lake", "Hayes", "--measure", "chlorophyll"], ["--lake", "Wanaka", "--layer", "HYP"], []):
        ask("latest", *wrong, pages=pages, code=2)
    ask("samples", "--lake", "Hayes", "--from", "2026-05-01", "--to", "2026-04-01", pages=pages, code=2)
    ask("latest", "--site", "EV286", pages={**pages, cli.EXPORT: json.dumps({**stored, "NumRows": 999})}, code=6)
    ask("latest", "--site", "EV286", pages={**pages, cli.SITES: pages[cli.SITES].replace('"Total": 6', '"Total": 462')}, code=6)
    check_failures(pages, "latest", "--lake", "Hayes")
    print("[PASS] fixture unknown names, cut-short replies, blocks and outages")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    result = live("latest", "--site", "EV286")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        rows = {row["measure"]: row for row in result["results"]}
        assert rows["Nitrate Nitrogen"]["unit"] == "g/m³" and rows["Nitrate Nitrogen"]["sampled_at"] >= "2026-11-11"
        print("[PASS] live latest Lake Hayes upper layer,", len(rows), "measures, latest", result["meta"]["latest_data"])
