#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
from contextlib import redirect_stdout
import io
import json
import runpy
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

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
import cli


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        (("0", "--json"), 2),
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


def check_item_details():
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"
    original = json.loads((folder / "source-sample.json").read_text())["html"]
    with patch.object(cli, "fetch_page", return_value=original.replace("88888", "65070")), redirect_stdout(io.StringIO()) as log:
        runpy.run_path(str(Path(__file__).with_name("smoke_test.py")), run_name="__main__")
    assert "[PASS] fixture " in log.getvalue() and "[PASS] live 65070" in log.getvalue()
    group = ('<div class="row-fluid"><div class="span3 result-text"><strong>Group</strong></div>'
             '<div class="span9 result-text">A1 - Example</div></div>')
    header = group + group.replace("Group", "Subgroup").replace("A1", "3")
    link = "<a href='fullDisplay.cfm?type=note&amp;q=TN.8.2&amp;qt=noteID'>Sample rule</a>"
    reference = '<a href="fullDisplay.cfm?type=note&qt=NoteID&q=AN.0.7">AN.0.7</A>'
    page = original.replace('<div class="row-fluid">', header + '<div class="row-fluid">', 1)
    page = page.replace("for testing", "for testing " + link).replace("$102.00 </p>", "$102.00 </p>" + reference + link)
    page = page.replace("</html>", reference.replace("AN.0.7", "AN.9.9") + "</html>")

    def run(source, query="88888", human=False):
        with patch.object(cli, "fetch_page", return_value=source) as get, redirect_stdout(io.StringIO()) as out:
            code = cli.main([query] if human else [query, "--json"])
        if code == 2:
            get.assert_not_called()
        else:
            get.assert_called_once_with(cli.ROOT + "fullDisplay.cfm?q=88888")
        if human:
            assert code == 0
            return out.getvalue()
        data = json.loads(out.getvalue())
        assert data.get("error", {}).get("code", 0) == code
        return data

    for query in ("“MBS–ītem 88888”", "Item #88888", "MBS 88888", "‘88888’"):
        data = run(page.replace("Schedule -", "Schedule —"), query)
        row, = data["results"]
        assert row["group"] == "A1 - Example" and row["subgroup"] == "3 - Example"
        assert row["subheading"] is None and row["note_ids"] == ["TN.8.2", "AN.0.7"]
        assert row["description"] == "Example service for testing Sample rule"
        assert data["meta"]["skipped_count"] == 0 and not data["meta"]["partial"]
    assert run(page.replace("Subgroup", "Subheading"))["results"][0]["subheading"] == "3 - Example"
    for query in ("MBS 088888", "88888–9", "8’8888", "Item -1.5", "88888 42", "other 88888", "−88888",
                  "Item -88888", "MBS −88888", "MBS item –88888"):
        assert run(page, query)["error"]["code"] == 2
    formatted = page.replace("A1 - Example", "<strong>A1</strong> - Example")
    assert run(formatted)["results"][0]["group"] == "A1 - Example"
    adjacent = page.replace('<ul class="pager">', '<ul class="pager"><a href="?q=88889">Next - Item 88889</a>')
    assert run(adjacent)["results"][0]["item"] == "88888"
    for bad in (page.replace(group, group * 2), page.replace("A1 - Example", ""),
                page.replace("</html>", '<a rel="next" href="?page=2">More</a></html>'),
                page.replace("</html>", '<a href="?q=88888&amp;page=2">More</a></html>'),
                page.replace("<h3>", "<p>No records found for Item 23.</p><h3>"),
                page.replace("A1 - Example</div>", "A1 - Example</span>"),
                page.replace("$120.00", "<span hidden>$120.00</span>"),
                page.replace("<h1>", "<title>Service unavailable</title><h1>"),
                page.replace("</h1>", '</h1><p class="strapline">Search Results for Item 23</p>'),
                page.replace("<h1>", "<h4>123 - Additional Information</h4><h1>"),
                page.replace("75% = $90.00 85% = $102.00", "75% = TBC"),
                page.replace("75% =", "Benefit pending")):
        assert run(bad)["error"]["code"] == 6
    for bad in ("", "TBC", "$1.2"):
        data = run(page.replace("$102.00", bad))
        assert data["results"][0]["benefits"] == [{"rate": "75%", "amount_aud": "$90.00"}]
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Benefit 85%"]
    data = run(page.replace("85% = $102.00", "85% pending"))
    assert data["meta"]["skipped"] == ["Benefit 85%"] and len(data["results"][0]["benefits"]) == 1
    data = run(page.replace("q=AN.0.7", "q=AN.0.7&amp;q="))
    assert data["meta"]["skipped"] == ["Note link AN.0.7"] and data["results"][0]["note_ids"] == ["TN.8.2"]
    data = run(page.replace("75% = $90.00", "75% = $90.00 75% = $91.00"))
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["benefits"][0]["rate"] == "85%"
    mixed = page.replace("q=AN.0.7", "q=AN.0.8").replace("75%", "65%")
    data = run(mixed)
    assert data["meta"]["skipped"] == ["Benefit 65%", "Note link AN.0.7"]
    assert data["results"][0]["note_ids"] == ["TN.8.2"]
    output = run(mixed, human=True)
    assert all(v in output for v in ("Skipped 2", "Benefit 65%", "Note link AN.0.7",
                                     "Group A1 - Example", "Linked notes TN.8.2", "85% $102.00"))


def check_empty_listing():
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"
    page = json.loads((folder / "source-sample.json").read_text())["html"]
    empty = (folder / "empty.html").read_text()
    url = cli.ROOT + "fullDisplay.cfm?q=99999"

    def invoke(source, options, final=url):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final)), \
                redirect_stdout(output):
            code = cli.main(["99999", *options])
        return code, output.getvalue()

    withdrawn = page.replace("$120.00", "<del>$120.00</del>").replace("88888", "99999")
    assert invoke(withdrawn, ["--json"])[0] == 6
    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and data["meta"]["total"] == 0 and "No MBS item listed" in raw
    assert data["meta"]["source_url"] == url and data["meta"]["retrieved_at"]
    for final in (url, url + "&utm_source=link#results", url.replace(".cfm?", ".cfm/?")):
        code, text = invoke(empty, [], final)
        assert code == 0 and "No MBS item listed" in text, final
    for bad in ("", empty.replace("99999", "99998", 1), empty.replace("No records", "Maintenance"),
                empty.replace("<h1>", '<meta http-equiv="refresh" content="0"><h1>'),
                empty.replace("<h1>", '<div hidden><h1>'),
                empty.replace("<p>No", "<!--<p>No").replace("</p>\n<hr", "</p>-->\n<hr"),
                empty.replace("found for Item 99999.", "found for Item 99999. Service failed."),
                empty.replace("</html>", '<a rel="next">Next</a></html>'),
                empty.replace("</html>", ""), empty.replace("</html>", page.split("</h1>")[1])):
        assert invoke(bad, ["--json"])[0] == 6
    for wrong in (url.split("?")[0], url.replace("99999", "23"), cli.ROOT + "?q=99999", url + "&q=23",
                  url + "&page=2", url + "&q=", url.replace("https:", "http:"),
                  url.replace("www9.health.gov.au", "example.invalid")):
        assert invoke(empty, ["--json"], wrong)[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    check_item_details()
    raise SystemExit(main())
