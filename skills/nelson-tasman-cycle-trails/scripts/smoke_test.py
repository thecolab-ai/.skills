#!/usr/bin/env python3
"""Verify section cards and corresponding notices."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

from unittest.mock import patch
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
CARD = SAMPLE[SAMPLE.index("<a href="):SAMPLE.index("MORE")]
SAMPLE = SAMPLE.replace("MORE", "".join(CARD.replace("sample-1", f"sample-{n}").replace(
    "Sample 1", f"Sample {n}") for n in range(2, 5)))
ALERT = (Path(__file__).resolve().parents[1] / "tests/fixtures/notice.html").read_text()


def reply(page, url):
    if isinstance(page, Exception):
        return page
    return page.encode(), "text/html", url


def check_fixture():
    now = datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)
    url = cli.ROOT + cli.TRAILS["great-taste"]
    pages = [reply(SAMPLE, url), reply(ALERT, url + "trail-notices/")]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=pages), patch.object(cli.nztime, "now", return_value=now):
        data = cli.lookup("great-taste")
    assert data["meta"]["total"] == len(data["results"]) == 4
    assert data["results"][0]["distance"] == "34 km" and data["results"][0]["road_label"] == "Complete"
    assert data["meta"]["latest_data"] is None
    assert data["meta"]["notice_page"]["latest_data"] == "2026-12-16"
    first, second = data["meta"]["notices"]
    assert first["updated"] is None and second["image_omitted"]
    assert second["text"] == ["Example detour.", "Former path closed."]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture section labels and notices")
    run = subprocess.run([sys.executable, cli.__file__, "great-taste", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 4
        print("[PASS] live Great Taste notices", data["meta"]["notice_page"]["total"])
