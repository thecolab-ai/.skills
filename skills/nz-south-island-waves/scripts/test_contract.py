#!/usr/bin/env python3
"""Check wave observations, station selection and access boundaries."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
INDEX, TEXT = SAMPLE["stations"], SAMPLE["text"]
NOW = 1798020300


def read(station="Tasman", directory=INDEX, payload=TEXT, now=NOW):
    with patch.object(cli.time, "time", return_value=now), \
         patch.object(cli.nzfetch, "fetch_json", side_effect=[directory]), \
         patch.object(cli.nzfetch, "fetch_text", side_effect=[payload]):
        return cli.run([station, "--json"])


def fixtures():
    data = read("31023")
    m = data["meta"]
    assert m["returned"] == 2 and not m["stale"] and m["partial"] and not m["skipped"]
    assert m["latest_data"] == "2026-12-23T10:00:00Z" and "CC BY 4.0" in m["licence"]
    latest, earlier = data["results"]
    assert latest["sea_surface_c"] == 17.78 and earlier["significant_height_m"] == 0.23
    assert earlier["wave_flag"] == "1" and earlier["peak_from_deg"] == 34.509
    assert read("TUATEA")["results"] == data["results"]
    assert read(now=NOW+7600)["meta"]["stale"]
    assert read(now=NOW-3600)["results"] == [earlier]
    missing = read(payload=TEXT.replace("18.06", "-9999"))
    assert missing["results"][1]["sea_surface_c"] is None
    # Some real files have fewer headings than values in alternating rows.
    header, a, b = TEXT.splitlines()
    odd = read(payload="\n".join([header, a + ",18.06,1", b]))
    assert odd["meta"]["width_mismatch"] == [2]
    assert odd["results"][1]["sea_surface_c"] is None and odd["results"][1]["peak_period_s"] == 5.38
    short = read(payload="\n".join([",".join(r.split(",")[:20]) for r in (header, a, b)]))
    assert short["results"][0]["sea_surface_c"] is None


def hostile():
    for key in ("Bay", " ", "No such place", "123"):
        assert read(key)["error"]["code"] == 2
    for changes in (dict(download_requires_details="1"), dict(download_enabled="0"),
                    dict(is_enabled="2"), dict(drifting="1")):
        blocked = [dict(r, **changes) if r["id"] == "31023" else r for r in INDEX]
        assert read(directory=blocked)["error"]["code"] == 2
    assert read(directory=[None, *INDEX])["meta"]["skipped_directory_positions"] == [1]
    assert read(payload="")["error"]["code"] == 5
    for bad in ("blocked", TEXT.replace("Tp (s)", "Tp (ms)"), TEXT.replace("31023", "99999"),
                TEXT.replace("2026-", "2034-")):
        assert read(payload=bad)["error"]["code"] == 6
    header = TEXT.splitlines()[0]
    quiet = read(payload=header + "\n")
    assert quiet["results"] == [] and "error" not in quiet and "Conditions unknown" in quiet["meta"]["warning"]
    assert read(payload=header[:-4])["error"]["code"] == read(payload=header)["error"]["code"] == 6
    assert read(payload=header + "\n99999,bad\n")["error"]["code"] == 6
    nobody = read(directory=[])
    assert nobody["results"] == [] and "error" not in nobody and "Conditions unknown" in nobody["meta"]["warning"]
    assert read(directory=[None])["error"]["code"] == 6
    assert read("No such place", directory=[None, *INDEX])["error"]["code"] == 6
    for payload, listed in ((header + "\n", INDEX), (TEXT, [])):
        with patch.object(cli.nzfetch, "fetch_json", return_value=listed), \
                patch.object(cli.nzfetch, "fetch_text", return_value=payload), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["Tasman"]) == 0
        assert "Conditions unknown" in out.getvalue()
    duplicate = read(payload=TEXT+TEXT.splitlines()[1])
    assert duplicate["meta"]["skipped"] == [2, 4] and duplicate["meta"]["returned"] == 1
    assert read(directory=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert read(payload=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = read(payload=cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
