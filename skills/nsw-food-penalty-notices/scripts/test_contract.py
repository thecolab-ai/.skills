#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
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
        (("search", "Test", "--pages", "0", "--json"), 2),
        (("notice", "..", "--json"), 2),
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
    import cli

    sample = (Path(__file__).parents[1] / 'tests/fixtures/page.html').read_text()
    page = sample.split("<tr>")[0] + "</table></html>"
    empty = page.replace("<strong>2", "<strong>0")

    def reply(body):
        return body.encode(), "text/html", cli.URL + "?page=0"

    filtered = (Path(__file__).parents[1] / "tests/fixtures/filtered-empty.html").read_text()
    args = ["search", "Example"]
    # A publisher-side title miss isn't an empty unfiltered register.
    for bad in (filtered, empty, page, sample.replace("<strong>2", "<strong>0"),
                empty.replace("</table>", "unavailable</table>"), empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad)):
            assert cli.run(args)["error"]["code"] == 6
    second = sample.replace("?page=0", "?page=1").replace("123", "124")
    with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (sample.encode(), "text/html", cli.URL + "/?page=0")
        assert cli.run(args)["results"]
        assert fetch.call_args.kwargs["headers"]["Cache-Control"] == "no-cache"
        fetch.side_effect = [reply(sample), (second.encode(), "text/html", cli.URL + "/?page=1")]
        assert cli.run(args + ["--pages", "2"])["meta"]["paging_complete"]
        older = (second.replace("15 December", "14 December").encode(), "text/html", cli.URL + "?page=1")
        current = (second.encode(), "text/html", cli.URL + "?page=1")
        fetch.side_effect = [reply(sample), older, current]
        assert cli.run(args + ["--pages", "2"])["meta"]["matches"] == 2
        fetch.side_effect = [reply(sample), older, older]
        assert cli.run(args + ["--pages", "2"])["error"]["code"] == 6
        fetch.side_effect = [reply(sample), reply(second)]
        assert cli.run(args + ["--pages", "2"])["error"]["code"] == 6
        last = second.replace("</html>", '<a href="?page=2" rel="next">Next</a></html>')
        fetch.side_effect = [reply(sample), (last.encode(), "text/html", cli.URL + "?page=1")]
        assert cli.run(["search", "missing", "--pages", "2"])["error"]["code"] == 6
        missing = cli.nzfetch.FetchError("HTTP 404")
        missing.status = 404
        fetch.side_effect = [reply(sample), missing]
        assert cli.run(args + ["--pages", "2"])["error"]["code"] == 5


def check_numbered_search():
    from unittest.mock import patch
    import cli

    sample = (Path(__file__).parents[1] / "tests/fixtures/page.html").read_text()
    row = sample[sample.index("<tr>"):sample.index("</tr>") + 5]
    second = row.replace("123", "124").replace(">Example<", ">North Shore<")
    page = sample.replace(row, row + second)
    with patch.object(cli, "fetch", return_value=page) as fetch:
        assert cli.run(["search", "Sample"])["meta"]["matches"] == 2
        fetch.assert_called_once_with(cli.URL + "?page=0")
        assert cli.run(["search", "--council", "Nōrth—Shore"])["results"][0]["number"] == "124"
        miss = cli.run(["search", "Missing", "--council", "North"])
        assert "error" not in miss and not miss["results"] and miss["meta"]["paging_complete"]
        assert cli.run(["search", "Sample", "--council", "North"])["meta"]["matches"] == 1
        # A skipped duplicate still means a different notice may be missing.
        fetch.return_value = page.replace(second, second.replace("124", "123").replace("10 October", "bad"))
        assert cli.run(["search", "Sample"])["error"]["code"] == 6
        assert cli.run(["search", "Example", "--council", "’"])["error"]["code"] == 2
        for bad in (second.replace("10 October", "bad"), second.replace("notice-city", "notice-town"),
                    second.replace("Sample", "<del>Sample</del>"),
                    second.replace("<tr>", '<tr style="text-decoration:line-through">'), second.replace("/124", "/999")):
            fetch.return_value = page.replace(second, bad)
            data = cli.run(["search", "Sample", "--pages", "2"])
            assert [r["number"] for r in data["results"]] == ["123"]
            meta = data["meta"]
            assert meta["skipped"] == ["124"] and meta["skipped_count"] == 1
            assert meta["scanned"] == 2 and not meta["paging_complete"] and "124" in meta["scope"]
            assert cli.run(["search", "Missing"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        assert cli.run(["search", "Sample"])["error"]["code"] == 6


def check_stale_last_page():
    from unittest.mock import patch
    import cli

    sample = (Path(__file__).parents[1] / "tests/fixtures/page.html").read_text()
    first = sample.replace("<strong>2", "<strong>3")
    row = first[first.index("<tr>"):first.index("</tr>") + 5]
    last = first.replace("?page=0", "?page=1").replace("123", "125")
    first = first.replace(row, row + row.replace("123", "124"))
    # Last week's register ended on the preceding page.
    older = last.replace("15 December", "14 December").replace("<strong>3", "<strong>2").replace(row.replace("123", "125"), "")
    with patch.object(cli, "PAGE_SIZE", 2), patch.object(cli, "fetch", side_effect=[first, older, last]):
        data = cli.run(["search", "Sample", "--pages", "2"])
        assert [r["number"] for r in data["results"]] == ["123", "124", "125"]


if __name__ == "__main__":
    check_stale_last_page()
    check_numbered_search()
    check_empty_listing()
    import cli
    from unittest.mock import patch
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()
    with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli, "fetch", return_value=page.replace("2026", "2025")):
        assert "28 days" in cli.run(["search", "Sámple"])["meta"]["scope"]
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    raise SystemExit(main())
