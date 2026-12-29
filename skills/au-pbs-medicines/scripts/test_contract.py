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
        (("item", "bad", "--json"), 2),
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
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/no-results.html").read_text()
    url = cli.SITE + "/search?term=zzqxzzqx"
    empty = (page.encode(), "", url)
    rejected = cli.nzfetch.FetchError("HTTP 400")
    rejected.status = 400
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=rejected):
        assert cli.run(["search", "a"])["error"]["code"] == 2

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=source), redirect_stdout(output):
            code = cli.main(['search', 'zzqxzzqx'] + options)
        return code, output.getvalue()

    for final in (cli.SITE + "/search", url.replace("zzqxzzqx", "other"), url + "&page=2"):
        assert invoke((page.encode(), "", final), ["--json"])[0] == 6
    for bad in ("<html>Maintenance</html>", page.replace("No results!", "Offline"),
                page.replace("</ul>", "</ul><pagination>"), page.replace("zzqxzzqx", "other")):
        assert invoke((bad.encode(), "", url), ["--json"])[0] == 6
    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No PBS medicines listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No PBS medicines listed" in text
    assert invoke((page.replace("</html>", "<a rel='next'></a></html>").encode(), "", url), ["--json"])[0] == 6
    assert invoke((("<script>" + page + "</script></html>").encode(), "", url), ["--json"])[0] == 6


def check_answers():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    item = (fixtures / "item.html").read_text()
    brand = (fixtures / "brand.html").read_text().split('class="au-table__row row-brand">')[1]
    brand = '<tr class="au-table__row row-brand">' + brand.split("</tbody>")[0]
    brand = brand.replace('xx">Example</a>', 'xx" title="View A &amp; B">Special</a>'
                          '<div class="note">*Additional charge for this brand is $1.00</div>')
    brand = brand.replace("$12.34", "$13.34")
    manner = '<div class="medicine-item__manner-of-administration"><span>Manner of administration:</span>Oral</div>'
    mixed = manner + item.replace("</tbody>", brand + "</tbody>")
    args = ["item", " 123x "]
    url = cli.SITE + "/medicine/item/123X"

    def response(content, target=url):
        return patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            (content + '<pagination :total-pages="1" :page="1"></pagination></html>').encode(), "", target))

    with response(mixed), redirect_stdout(io.StringIO()) as out:
        data = cli.run(args)
        assert cli.main(args) == 0
    assert "13.34" in out.getvalue() and "A & B" in out.getvalue()
    row, = data["results"]
    assert row["item_prices"]["general_patient_charge_aud"] == "12.34"
    assert row["manner_of_administration"] == "Oral" and len(row["brands"]) == 2
    special = row["brands"][1]
    assert special["general_patient_charge_aud"] == "13.34" and special["manufacturer"] == "A & B"
    assert "$1.00" in special["notes"][0] and "premium" in data["meta"]["note"]
    # A short brand cell without its three price cells cannot inherit the summary.
    short = brand.split("</td>", 1)[0].split('<div class="note">')[0] + "</td></tr>"
    with response(mixed.replace(brand, short)):
        partial = cli.run(args)
        assert partial["meta"]["skipped"] == ["brand 2 (Special)"]
        assert partial["results"][0]["brands"] == [{"name": "Example"}]
    with response(mixed.replace(brand, short.replace('colspan="3"', 'colspan="5"'))):
        assert cli.run(args)["meta"]["skipped"] == ["brand 2 (Special)"]
    with response(mixed.replace(brand, brand.split("</td>", 1)[0] + "</td>")):
        assert cli.run(args)["error"]["code"] == 6
    with response(mixed.replace("$13.34", "-")):
        data = cli.run(args)
        assert data["meta"]["skipped"] == ["brand 2 (Special)"] and not data["meta"]["paging_complete"]
        assert data["results"][0]["brands"] == [{"name": "Example"}]
    sample = (fixtures / "search.html").read_text()
    group = '<div class="search-results__item">'
    bad = group + sample.split(group)[1].replace("123X", "?", 1).replace("Example", "Another")
    page = ('<div class="search-subheading">You searched for <b>test name</b></div>'
            '<div class="search-results__wrapper">' + sample.replace("<b>1", "<b>2") + bad + "</div>")
    with response(page, cli.SITE + "/search?term=test+name"):
        data = cli.run(["search", "“Tēst–Name”"])
        assert data["meta"]["skipped"] == ["group 2 (Another)"]
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["medicine"] == "Example"
    second = page + '<pagination :total-pages="1" :page="2"></pagination></html>'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(second.encode(), "", cli.SITE + "/search?term=test+name")):
        assert cli.run(["search", "test name"])["error"]["code"] == 6
    split = sample.replace("123X-456Y", "123X", 1)
    split = split.replace("123X-456Y", "456Y").replace("Example tablet", "")
    split = split.replace("123X", "123X-456Y")
    split = split.replace("</li>", '</li><li><a href="/medicine/search?term=123X" '
                          'class="au-cta-link search-results-list__link">Tablet</a></li>')
    partial = page.replace(sample.replace("<b>1", "<b>2") + bad, split)
    with response(partial, cli.SITE + "/search?term=test+name"):
        data = cli.run(["search", "test name"])
        assert data["meta"]["skipped"] == ["Example presentation (456Y)"]
        assert data["meta"]["total"] == 1 and data["results"][0]["presentations"][0]["item_codes"] == ["123X"]
    assert cli.run(["search", "“”"])["error"]["code"] == 2


if __name__ == "__main__":
    check_answers()
    check_empty_listing()
    raise SystemExit(main())
