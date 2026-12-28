#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
import cli
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from provenance import (  # noqa: E402
    add_spatial_arguments,
    error_envelope,
    geojson_envelope,
    parse_bbox,
    provenance,
    result_envelope,
)

from smoke_test import check_fixtures


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        (("--state", "ZZ", "--json"), 2),
        ((" ", "--json"), 2),
        (("--thecolab-invalid-option", "--json"), 2),
    )
    for arguments, expected_code in cases:
        completed = subprocess.run(
            [sys.executable, str(cli), *arguments],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert completed.returncode == expected_code, completed.stderr
        assert not completed.stderr, completed.stderr
        payload = json.loads(completed.stdout)
        meta = payload["meta"]
        assert meta["source_url"] and meta["publisher"]
        assert meta["retrieved_at"].endswith("Z")
        retrieved = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00"))
        assert retrieved.utcoffset() == timedelta(0)
        assert isinstance(payload["results"], list)
        if expected_code:
            assert payload["results"] == []
            assert payload["error"]["code"] == expected_code
            assert payload["error"]["type"] == "invalid_input"
        else:
            assert "error" not in payload

    # Synthetic metadata tests do not claim a live source or a verified licence.
    meta = provenance("https://example.invalid/data", "Fixture publisher")
    assert "licence" not in meta and "latest_data" not in meta
    cached = provenance(
        "https://example.invalid/data", "Fixture publisher",
        licence="Fixture terms", latest_data="2026-09", retrieved_at="2026-10-01T01:02:03Z",
    )
    assert cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09"
    assert cached["retrieved_at"] == "2026-10-01T01:02:03Z"
    normalised = provenance(
        "https://example.invalid/data", "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    assert normalised["retrieved_at"] == cached["retrieved_at"]
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    assert result_envelope([], cached)["results"] == []
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    assert failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60"

    assert parse_bbox("174,-37,175,-36") == (174.0, -37.0, 175.0, -36.0)
    invalid_boxes = (
        "174,-37,175", "a,b,c,d", "nan,-37,175,-36", "174,-37,inf,-36",
        "175,-37,174,-36", "174,-36,175,-37", "-181,-37,175,-36",
        "174,-91,175,-36", "174,-37,181,-36", "174,-37,175,91", "174,-37,174,-36",
    )
    for invalid in invalid_boxes:
        try:
            parse_bbox(invalid)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"invalid bbox accepted: {invalid}")
    parser = argparse.ArgumentParser()
    add_spatial_arguments(parser)
    args = parser.parse_args(["--bbox", "174,-37,175,-36", "--format", "geojson"])
    assert args.bbox == (174.0, -37.0, 175.0, -36.0) and args.format == "geojson"
    assert parser.parse_args(["--bbox=-180,-90,180,90"]).bbox == (-180.0, -90.0, 180.0, 90.0)
    collection = geojson_envelope([], meta)
    assert collection == {"type": "FeatureCollection", "features": [], "meta": meta}


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_fixtures()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_empty_listing():
    from unittest.mock import patch

    fixture = Path(__file__).parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(fixture.read_text())["html"]
    mixed = page.replace("</html>", '<h6 class="AccordionWidget-heading"><span>Tasmania</span></h6>'
                         '<ul class="AccordionWidget-ul"></ul></html>')
    with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed.encode(), "text/html", cli.URL)),
          patch.object(cli, "STATES", {"WA": "Western Australia", "TAS": "Tasmania"}),
          patch.object(cli, "MIN_ROWS", 2)):
        hit = cli.run(["Brōome", "--state", "WA"])
        assert hit["results"][0]["centre"] == "Broome"
        assert hit["meta"]["partial"] and "TAS" in hit["meta"]["warning"]
        assert cli.run(["--state", "TAS"])["error"]["code"] == 6
        assert cli.run(["unknown"])["error"]["code"] == 6
        with patch.object(cli, "MIN_ROWS", 3):
            assert cli.run(["Broome"])["error"]["code"] == 6
    heading = page.split("<li")[0]
    for content in ("", '<ul class="AccordionWidget-ul"></ul>', "Unavailable"):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=((heading + content + "</html>").encode(), "text/html", cli.URL)),
              patch.object(cli, "STATES", {"WA": "Western Australia"})):
            assert cli.run(["--state", "WA"])["error"]["code"] == 6


def check_answers():
    from unittest.mock import patch

    fixture = Path(__file__).parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(fixture.read_text())["html"]
    with (patch.object(cli, "STATES", {"WA": "Western Australia"}), patch.object(cli, "MIN_ROWS", 2),
          patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)) as fetch):
        for text in ("headspace Brōome", "Broome WA 6725", "Broome, WA 6725"):
            answer = cli.run([text, "--state", "Western Australia"])
            centre, = answer["results"]
            assert centre["centre"] == "Broome" and centre["address"].endswith("Western Australia 6725")
        assert cli.run(["headspace Broome", "--postcode", "9999"])["error"]["code"] == 2
        repeated = page.replace("Shop A", "Western Australia University, Shop A")
        fetch.return_value = (repeated.encode(), "text/html", cli.URL)
        term = "Western Australia University, Shop A 38 Frederick Street, PO Box 8173, Broome WA 6725"
        assert cli.run([term])["results"][0]["centre"] == "Broome"
        assert cli.run(["WA University"])["error"]["code"] == 2
        assert cli.run([","])["meta"]["matched"] == 2
        mixed = page.replace("Shop A", "Newman Road, Shop A")
        fetch.return_value = (mixed.encode(), "text/html", cli.URL)
        assert [r["centre"] for r in cli.run(["Newman,"])["results"]] == ["Pilbara"]
        paged = page.replace("</html>", '<a rel=next href="/more">Next</a></html>')
        fetch.return_value = (paged.encode(), "text/html", cli.URL)
        assert cli.run(["Broome"])["error"]["code"] == 6
        for bad in (page.replace("6725", "6726", 1), page.replace("show-details-button", "other", 1),
                    page.replace("/broome/", "/bad path/")):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            answer = cli.run(["Newman"])
            assert answer["results"][0]["centre"] == "Pilbara"
            info = answer["meta"]
            assert info["partial"] and info["skipped_count"] == 1 and "Broome" in info["skipped"][0]
            assert "Broome" in info["warning"] and cli.run(["Broome"])["error"]["code"] == 6
        duplicate = page.replace("</html>", page[page.index("<li"):page.index("</li>") + 5] + "</html>")
        fetch.return_value = (duplicate.encode(), "text/html", cli.URL)
        assert cli.run(["Newman"])["meta"]["skipped_count"] == 2
        assert cli.run(["Broome"])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL + "moved/")
        assert cli.run(["Broome"])["error"]["code"] == 6


if __name__ == "__main__":
    check_answers()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
