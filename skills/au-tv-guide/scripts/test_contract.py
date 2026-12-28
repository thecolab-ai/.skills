#!/usr/bin/env python3
"""Check local calendar boundaries, cache and upstream failures without networking."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

import cli
from smoke_test import SAMPLE, NOW, check_fixture
from contract_test import audit_skill


def invoke(*args, raw=SAMPLE, expected=0, now=NOW, cache=None, failure=None, final=None, as_text=False):
    def fetch(url, **kwargs):
        if failure:
            raise failure
        if final:
            assert urlsplit(final).hostname in kwargs["allowed_hosts"]
        return raw, "application/xml", final if final is not None else url

    with TemporaryDirectory() as tmp, patch.object(cli, "CACHE", Path(cache or tmp)), \
            patch.object(cli.nzfetch, "fetch_bytes", fetch), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.side_effect = lambda zone: now.astimezone(zone)
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(list(args) if as_text else [*args, "--json"])
    assert code == expected, out.getvalue()
    if as_text:
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    args = ("Perth", "--channel", "3")
    result = invoke("perth", "--title", "world")
    assert result["results"][0]["start"] == "2026-12-24T18:30:00+08:00"
    assert len(result["meta"]["channels_with_gaps"]) == 2
    assert invoke("Adelaide", "--channel", "3")["results"][0]["start"].endswith("20:30:00+10:30")
    assert invoke("Brisbane", "--channel", "3")["results"][0]["start"].endswith("20:00:00+10:00")
    late = SAMPLE.replace(b"2410", b"2413").replace(b"2411", b"2414")
    assert invoke("Sydney", "--channel", "3", raw=late, now=NOW + timedelta(hours=3))["meta"]["local_day"] == "2026-12-25"
    winter = SAMPLE.replace(b"202612", b"202606")
    assert invoke("Sydney", "--channel", "3", raw=winter, now=NOW.replace(month=6))["results"][0]["start"].endswith("+10:00")
    with TemporaryDirectory() as cache:
        fresh = invoke(*args, cache=cache)
        hit = invoke(*args, cache=cache, now=NOW + timedelta(minutes=5), raw=b"")
        assert hit["meta"]["cached"] and hit["meta"]["retrieved_at"] == fresh["meta"]["retrieved_at"]
        invoke(*args, cache=cache, now=NOW + timedelta(hours=12), failure=cli.nzfetch.Blocked("expired"), expected=4)
    for extra in [("Perth",), ("Other", "--channel", "3"), ("Perth", "--channel", "44"),
                  ("Perth", "--channel", "99"), ("Perth", "--title", "unknown"), (*args, "--date", "2026-02-29"),
                  (*args, "--date", "0001-01-01"), (*args, "--page", "2")]:
        invoke(*extra, expected=2)
    for raw in [b"", SAMPLE[:-20], SAMPLE.replace(b"+0000", b""), SAMPLE.replace(b"lcn", b"num"),
                SAMPLE.replace(b"2026", b"2025")]:
        invoke(*args, raw=raw, expected=6)
    invoke(*args, expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limited = invoke(*args, expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limited["error"]["retry_after"] == "40"
    print(json.dumps(audit))


def check_empty():
    raw = (Path(__file__).parents[1] / "tests/fixtures/perth-wtv.xml").read_bytes()
    now = datetime(2026, 12, 26, 18, 30, tzinfo=timezone.utc)
    url = cli.BASE + "Perth.xml"
    wtv = ("Perth", "--channel", "44")
    data = invoke(*wtv, raw=raw, now=now)
    assert data["results"] == [] and data["meta"]["total_matches"] == 0
    assert data["meta"]["channels_with_gaps"] == [{"channel": "44", "name": "WTV"}]
    assert data["meta"]["local_day"] == "2026-12-27"
    assert data["meta"]["latest_data"] == "2026-12-28T04:00:00+08:00"
    output = invoke(*wtv, raw=raw, now=now, as_text=True)
    assert "No matching programme starts listed" in output and "Incomplete day 44 WTV" in output
    for tag in (b"<lcn>44", b"<title>Take 5"):
        bad = raw.replace(tag, b"<error>Unavailable</error>" + tag)
        invoke(*wtv, raw=bad, now=now, expected=6)
    radio = ("Perth", "--channel", "200", "--title")
    empty = invoke(*radio, "SBS World News", raw=raw, now=now)
    assert empty["results"] == [] and not empty["meta"]["partial_coverage"]
    assert data["meta"]["partial_coverage"]
    assert len(invoke(*radio, "take 5", raw=raw, now=now)["results"]) == 1
    invoke(*wtv, "--date", "2027-01-15", raw=raw, now=now, expected=2)
    gap = raw.replace(b"20261227060000", b"20261227053000", 1)
    invoke(*radio, "unknown", raw=gap, now=now, expected=2)
    invoke(*wtv, raw=gap, now=now, expected=2)
    # One fully covered service cannot fill a gap on another selected service.
    mixed = ET.fromstring(raw)
    partial = ET.fromstring(SAMPLE.replace(b"20261224", b"20261227"))
    mixed.insert(0, partial.find("channel"))
    mixed.extend(partial.findall("programme"))
    invoke("Perth", "--title", "unknown", raw=ET.tostring(mixed), now=now, expected=2)
    mixed.find("channel").append(mixed.find("programme"))
    invoke(*wtv, raw=ET.tostring(mixed), now=now, expected=6)

    channels_only = SAMPLE.split(b"<programme", 1)[0] + b"</tv>"
    for bad in (SAMPLE.replace(b"programme", b"event"), b"<tv/>",
                channels_only.replace(b"</tv>", b"Unavailable</tv>"), b"<html>Maintenance</html>"):
        invoke("Perth", "--channel", "3", raw=bad, expected=6)
    with TemporaryDirectory() as cache:
        cli.save(Path(cache) / "Perth.json", dict(url=url, retrieved=NOW.isoformat(), data=cli.extract(channels_only)))
        assert not invoke("Perth", "--channel", "3", cache=cache)["meta"]["cached"]


def check_channel_list():
    # The original CLI also handled valid XMLTV channel lists with no schedule.
    raw = SAMPLE.split(b"<programme", 1)[0] + b"</tv>"
    args = ("Perth", "--channel", "3")
    with TemporaryDirectory() as cache:
        data = invoke(*args, raw=raw, cache=cache)
        assert not data["results"] and "latest_data" not in data["meta"]
        assert data["meta"]["channels_with_gaps"] == [{"channel": "3", "name": "SBS WA"}]
        assert "No programmes listed" in data["meta"]["notice"]
        assert not (Path(cache) / "Perth.json").exists()
        invoke(*args, cache=cache, failure=cli.nzfetch.FetchError("offline"), expected=5)
    assert "No programmes listed" in invoke(*args, raw=raw, as_text=True)
    invoke("Perth", "--channel", "999", raw=raw, expected=2)
    invoke(*args, raw=raw.replace(b"<lcn>3", b"<error>Unavailable</error><lcn>3"), expected=6)


def check_gap_now():
    # A gap between known listings does not invalidate starts elsewhere that day.
    raw = SAMPLE.replace(b'stop="20261224103000', b'stop="20261224101000')
    data = invoke("Perth", "--channel", "3", "--title", "Wōrld", raw=raw)
    assert [r["title"] for r in data["results"]] == ["SBS World News"]
    assert data["meta"]["channels_with_gaps"] == [{"channel": "3", "name": "SBS WA"}]
    invoke("Perth", "--channel", "3", "--title", "missing", raw=raw, expected=2)


def check_odd_records():
    args = ("Perth", "--channel", "3")
    for bad in (
        SAMPLE.replace(b"</programme>", b'<programme channel="415671auepg.com.au" '
                       b'start="20261224100000 +0000" stop="20261224110000 +0000">'
                       b'<title>Hidden</title></programme></programme>', 1),
        SAMPLE.replace(b"<title>", b'<channel id="ignored"/><title>', 1),
        SAMPLE.replace(b"3</lcn>", b"3<digit>7</digit></lcn>"),
        SAMPLE.replace(b"<lcn>3", b"<lcn>30</lcn><lcn>3"),
        SAMPLE.replace(b"SBS WA", b"SBS <b>WA</b>"),
        SAMPLE.replace(b"SBS WA", b"&#8203;"),
        SAMPLE.replace(b"<lcn>3", b"Unavailable<lcn>3"),
        b'<?xml version="1.0" encoding="unknown-xml-encoding"?>' + SAMPLE,
    ):
        invoke(*args, raw=bad, expected=6)


def check_partial_records():
    args = ("Perth", "--channel", "3")
    with TemporaryDirectory() as cache:
        bad = SAMPLE.replace(b"Mastermind Australia", b"")
        data = invoke(*args, raw=bad, cache=cache)
        assert [r["title"] for r in data["results"]] == ["SBS World News"]
        assert not (Path(cache) / "Perth.json").exists()
        assert invoke(*args, cache=cache)["meta"]["skipped_count"] == 0
    for bad in (
        SAMPLE.replace(b"SBS World News", b"&#8203;"),
        SAMPLE.replace(b"SBS World News", b"SBS <b>World News</b>"),
        SAMPLE.replace(b"<title>SBS", b"<title>Duplicate</title><title>SBS"),
        SAMPLE.replace(b'stop="20261224113000 +0000"', b''),
        SAMPLE.replace(b"113000", b"250000"),
        SAMPLE.replace(b"113000", b"100000"),
        SAMPLE.replace(b"103000", b"104000", 1),
    ):
        data = invoke(*args, raw=bad)
        assert [r["title"] for r in data["results"]] == ["Mastermind Australia"]
        meta = data["meta"]
        assert meta["partial_coverage"] and meta["skipped_count"] == 1
        assert "259107auepg.com.au" in meta["skipped_records"][0]
        assert "20261224103000" in meta["skipped_records"][0]

    bad = SAMPLE.replace(b"<lcn>44", b"<lcn>&#178;").replace(b"113000", b"bad")
    data = invoke(*args, raw=bad)
    assert data["meta"]["skipped_count"] == 2
    labels = " ".join(data["meta"]["skipped_records"])
    assert "WTV" in labels and "SBS World News" in labels
    text = invoke(*args, raw=bad, as_text=True)
    assert "Skipped 2" in text and "WTV" in text and "SBS World News" in text
    assert "Mastermind Australia" in text
    # Even a complete day cannot prove absence when a malformed extra row was dropped.
    full = (Path(__file__).parents[1] / "tests/fixtures/perth-wtv.xml").read_bytes()
    full = full.replace(b"</tv>", b'<programme channel="390715auepg.com.au"><title>Missing time</title></programme></tv>')
    now = datetime(2026, 12, 26, 18, 30, tzinfo=timezone.utc)
    failed = invoke("Perth", "--channel", "200", "--title", "Missing time", raw=full, now=now, expected=6)
    assert "Missing time" in failed["error"]["message"]
    assert invoke("Perth", "--title", "Take 5", raw=full, now=now)["meta"]["partial_coverage"]


def check_optional_subtitle():
    args = ("Perth", "--channel", "3")
    for sub in (b"<sub-title/>", b"<sub-title>  </sub-title>",
                b"<sub-title><b>Missing</b></sub-title>",
                b"<sub-title>Missing</sub-title><sub-title>Other</sub-title>"):
        raw = SAMPLE.replace(b"<title>SBS", sub + b"<title>SBS")
        rows = invoke(*args, raw=raw)["results"]
        assert [r["title"] for r in rows] == ["Mastermind Australia", "SBS World News"]
        assert "subtitle" not in rows[1]
        with TemporaryDirectory() as cache:
            data = invoke(*args, "--title", "Wōrld", raw=raw, cache=cache)
            assert data["results"] == rows[1:]
            if b"Missing" in sub:
                assert data["meta"]["skipped_count"] == 1
                assert "SBS World News" in data["meta"]["skipped_records"][0]
                assert not (Path(cache) / "Perth.json").exists()
                invoke(*args, "--title", "Missing", raw=raw, expected=6)
            else:
                assert data["meta"]["skipped_count"] == 0


def check_details():
    args = ("Perth", "--channel", "3", "--title", "Māori’s Kitchen — Part 2")
    raw = SAMPLE.replace(b"Mastermind Australia</title>", b"""Quiz</title>
        <sub-title>Maori's Kitchen - Part 2</sub-title><category>Special Interest</category>
        <episode-num system="xmltv_ns">2.4.</episode-num>
        <episode-num system="SxxExx">S03E05</episode-num>
        <rating><value>PG</value></rating><previously-shown/>""")
    with TemporaryDirectory() as cache:
        # A title-only cache from an earlier release cannot answer an episode search.
        old = [[key, start, stop, title] for key, start, stop, title, *_ in cli.extract(SAMPLE)[1]]
        cli.save(Path(cache) / "Perth.json", dict(url=cli.BASE + "Perth.xml", retrieved=NOW.isoformat(),
                                                data=[cli.extract(SAMPLE)[0], old]))
        data = invoke(*args, raw=raw, cache=cache)
        assert not data["meta"]["cached"] and len(data["results"]) == 1
        row = data["results"][0]
        assert row["title"] == "Quiz" and row["subtitle"] == "Maori's Kitchen - Part 2"
        assert row["episode"] == "S03E05" and row["rating"] == "PG"
        assert row["category"] == "Special Interest" and row["previously_shown"] is True
        hit = invoke(*args, raw=b"", cache=cache)
        assert hit["meta"]["cached"] and hit["results"] == [row]
        text = invoke(*args, raw=b"", cache=cache, as_text=True)
        for field in ("Quiz", row["subtitle"], "S03E05", "Special Interest", "PG", "Previously shown"):
            assert field in text
    both = invoke("  Pērth ", "--channel", "3", raw=raw)["results"]
    assert both[0] == row and "previously_shown" not in both[1] and "episode" not in both[1]


def check_invalid_cache():
    with TemporaryDirectory() as cache:
        path = Path(cache) / "Perth.json"
        raw = SAMPLE.replace(b"20261224100000 +0000", b"00010101000000 +0100")
        for data in ([], cli.extract(raw)):
            cli.save(path, dict(url=cli.BASE + "Perth.xml", retrieved=NOW.isoformat(), data=data))
            assert not invoke("Perth", "--channel", "3", cache=cache)["meta"]["cached"]


def check_redirects():
    args = ("Perth", "--channel", "3")
    final = "https://www.xmltv.net/xml_files/Perth.xml"
    assert invoke(*args, final=final)["meta"]["returned"] == 2
    for bad in (final + "?maintenance=1", final.replace(".net/", ".net:8443/"),
                cli.BASE + "Perth.xml?maintenance=1", cli.BASE, cli.BASE + "Sydney.xml",
                cli.BASE + "Sydney.xml?city=Perth.xml", final.replace("https:", "http:")):
        invoke(*args, final=bad, expected=6)


if __name__ == "__main__":
    check_optional_subtitle()
    check_details()
    check_partial_records()
    check_empty()
    check_redirects()
    check_channel_list()
    check_gap_now()
    check_odd_records()
    check_invalid_cache()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    main()
