#!/usr/bin/env python3
"""Deterministic repo contract plus strict address selection and CLI regressions."""
import importlib.util
import io
import json
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

S = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(S.parents[1] / "lib"))
from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("bin_cli", S / "scripts/cli.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def test_matching():
    fixture = json.loads((S / "tests/fixtures/address-cases.json").read_text())
    for case in fixture["cases"]:
        items = [{"id": f"synthetic-{i}", "address": address} for i, address in enumerate(case["addresses"])]
        chosen = cli.choose_property(items, case["query"])
        expected = None if case["selected"] is None else items[case["selected"]]
        assert chosen == expected, case
    print(f"[PASS] fixture {len(fixture['cases'])} strict address cases including Dominion Road regression")


def test_cli():
    for addresses, status, limit in [
        (["1A Dominion Street, Takapuna"], "no_exact_match", 10),
        (["1 Dominion Road, Mount Eden", "1 Dominion Road, Takapuna"], "ambiguous", 10),
        (["1 Dominion Road, Mount Eden"], "search_limit", 1),
    ]:
        query = "1 Dominion Road, Mount Eden" if status != "ambiguous" else "1 Dominion Road"
        items = [{"id": f"synthetic-{i}", "address": address} for i, address in enumerate(addresses)]
        output = io.StringIO()
        with patch.object(cli, "lookup_properties", return_value=items), patch.object(cli, "get_schedule") as schedule, redirect_stdout(output):
            assert cli.main(["schedule", query, "--json", "--limit", str(limit)]) == 0
        payload = json.loads(output.getvalue())
        result = payload["results"][0]
        assert result["status"] == status
        assert [{"id": item["id"], "address": item["address"]} for item in result["matches"]] == items
        assert all("match_score" in item for item in result["matches"])
        assert {"source_url", "publisher", "retrieved_at"} <= payload["meta"].keys()
        assert "licence" not in payload["meta"]
        schedule.assert_not_called()
    print("[PASS] contract unresolved addresses return candidates without fetching any schedule")
    item = {"id": "synthetic-0", "address": "12 Tawa Road, Onehunga"}
    output = io.StringIO()
    with patch.object(cli, "lookup_properties", return_value=[item]), patch.object(cli, "get_schedule", return_value={"address": item["address"]}) as schedule, redirect_stdout(output):
        assert cli.main(["12 Tawa Road Onehunga", "--json"]) == 0
    schedule.assert_called_once_with(item["id"])
    matched = json.loads(output.getvalue())["results"][0]["matched_property"]
    assert matched["id"] == item["id"] and matched["address"] == item["address"]
    assert matched["match_score"] == 100 and matched["exact_match"] and matched["auto_selectable"]
    print("[PASS] contract exact singleton selects schedule and legacy invocation works")


def test_bad_request():
    output = io.StringIO()
    with patch.object(cli, "lookup_properties", side_effect=cli.nzfetch.FetchError("HTTP 400: Bad Request")), redirect_stdout(output):
        assert cli.main(["schedule", "1 Dominion Road Mount Eden", "--json"]) == 6
    assert json.loads(output.getvalue())["error"]["type"] == "schema_failure"
    print("[PASS] contract HTTP 400 fails instead of being skipped as a network outage")


def test_limits_and_errors():
    for argv in (["lookup", "12 Tawa Road", "--limit", "21"],
                 ["lookup", "12 Tawa Road", "--limit", "0"],
                 ["schedule", "--property-id", "abc"], ["schedule"],
                 ["lookup", "12 Tawa Road", "--limit", "x"]):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(cli, "lookup_properties") as lookup:
            assert cli.main([*argv, "--json"]) == 2
        payload = json.loads(out.getvalue())
        assert err.getvalue() == "" and payload["results"] == []
        assert payload["error"]["type"] == "invalid_input" and payload["error"]["code"] == 2
        if argv[-1] in {"21", "0"}:
            assert payload["error"]["message"] == "--limit must be between 1 and 20"
        lookup.assert_not_called()
    for exc, code, kind in [(cli.nzfetch.RateLimited("rate limited", retry_after="60"), 4, "blocked"),
                            (cli.nzfetch.Blocked("blocked"), 4, "blocked"),
                            (cli.nzfetch.FetchError("timeout"), 5, "upstream_unavailable"),
                            (ValueError("bad schema"), 6, "schema_failure")]:
        out, err = io.StringIO(), io.StringIO()
        with patch.object(cli, "lookup_properties", side_effect=exc), redirect_stdout(out), redirect_stderr(err):
            assert cli.main(["lookup", "12 Tawa Road", "--json"]) == code
        payload = json.loads(out.getvalue())
        assert not err.getvalue() and payload["results"] == []
        assert payload["error"]["type"] == kind and payload["error"]["code"] == code
        assert "licence" not in payload["meta"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert payload["error"]["retry_after"] == "60"
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        assert cli.main(["lookup", "12 Tawa Road", "--limit", "21"]) == 2
    assert not out.getvalue() and "between 1 and 20" in err.getvalue()
    print("[PASS] contract Council cap rejects limit 21 before fetching; JSON and human errors use correct streams")


def test_normalised_upstream_query():
    with patch.object(cli, "current_public_token", return_value="synthetic-public-token"), \
         patch.object(cli, "fetch_json", return_value={"items": []}) as fetch:
        assert cli.lookup_properties("12 Tawa Rd, Onehunga, Auckland 1061", 20) == []
    url = fetch.call_args.args[0]
    assert cli.urllib.parse.parse_qs(cli.urllib.parse.urlparse(url).query) == {
        "query": ["12 tawa road onehunga"], "pageSize": ["20"]}
    assert cli.normalised_query("2/12A Mt Eden Rd, Mt Eden, Auckland 1024") == "2/12a mount eden road mount eden"
    print("[PASS] contract upstream query normalises punctuation, postcode, units, suffix and street names")


def test_scores_and_pick():
    fixture = json.loads((S / "tests/fixtures/property-search.json").read_text())
    items = fixture["items"]
    query = "42 Example Road, Mount Eden"
    ranked = cli.rank_properties(items, query)
    with patch.object(cli, "current_public_token", return_value="synthetic-public-token"), \
         patch.object(cli, "fetch_json", return_value=fixture):
        fetched = cli.lookup_properties(query)
    assert [{"id": item["id"], "address": item["address"]} for item in fetched] == items
    assert all(item["publisher"] == "Auckland Council" and item["retrieved_at"].endswith("Z")
               and item["source_url"] == cli.property_url(query, 10) for item in fetched)
    assert [item["match_score"] for item in ranked] == [100, 90, 85, 75, 60]
    assert [item["candidate_number"] for item in ranked] == list(range(1, 6))
    assert [item["exact_match"] for item in ranked] == [True, False, False, False, False]
    assert [item["auto_selectable"] for item in ranked] == [True, False, False, False, False]
    assert ranked[-1]["match_components"] == {
        "number": True, "suffix": False, "street": True, "type": False, "suburb": False, "unit": True}
    assert cli.rank_properties(list(reversed(items)), query) == ranked
    assert len(cli.rank_properties([*items, items[0]], query)) == len(items)
    assert cli.rank_properties(items, "incomplete query")[0]["match_score"] == 0
    for pick, limit in ((1, 10), (2, 10), (1, 5)):
        out = io.StringIO()
        with patch.object(cli, "lookup_properties", return_value=items), \
             patch.object(cli, "get_schedule", return_value={"address": "Synthetic schedule"}) as schedule, redirect_stdout(out):
            assert cli.main([query, "--pick", str(pick), "--limit", str(limit), "--json"]) == 0
        chosen = json.loads(out.getvalue())["results"][0]
        assert chosen["status"] == "picked"
        assert chosen["matched_property"] == ranked[pick - 1]
        schedule.assert_called_once_with(ranked[pick - 1]["id"])
    out = io.StringIO()
    with patch.object(cli, "lookup_properties", return_value=items), redirect_stdout(out):
        assert cli.main(["lookup", query, "--json"]) == 0
    assert json.loads(out.getvalue())["results"][0]["matches"] == ranked
    for argv in ([query, "--pick", "0"], [query, "--pick", "21"], [query, "--pick", "bad"],
                 ["lookup", query, "--pick", "1"], [query, "--list", "--pick", "1"],
                 ["--property-id", "10000000001", "--pick", "1"]):
        out = io.StringIO()
        with patch.object(cli, "lookup_properties") as lookup, redirect_stdout(out):
            assert cli.main([*argv, "--json"]) == 2
        assert json.loads(out.getvalue())["error"]["type"] == "invalid_input"
        lookup.assert_not_called()
    for items_returned in ([], items[:1]):
        out = io.StringIO()
        with patch.object(cli, "lookup_properties", return_value=items_returned), \
             patch.object(cli, "get_schedule") as schedule, redirect_stdout(out):
            assert cli.main([query, "--pick", "2", "--json"]) == 2
        assert json.loads(out.getvalue())["results"] == []
        schedule.assert_not_called()
    out = io.StringIO()
    with patch.object(cli, "lookup_properties", return_value=[items[1]]), \
         patch.object(cli, "get_schedule") as schedule, redirect_stdout(out):
        assert cli.main(["42 Example Road", "--json"]) == 0
    candidate = json.loads(out.getvalue())["results"][0]
    assert candidate["status"] == "ambiguous" and candidate["matches"][0]["match_score"] == 85
    assert candidate["matches"][0]["exact_match"]
    assert not candidate["matches"][0]["auto_selectable"]
    assert candidate["exact_matches"] == candidate["matches"]
    schedule.assert_not_called()
    # Exactness reflects supplied components; auto-selection needs unit equality and an explicit suburb.
    for address in ("42 Example Road, Mount Eden", "2/42 Example Road, Mount Eden",
                    "42 Example Road, Takapuna"):
        out = io.StringIO()
        with patch.object(cli, "lookup_properties", return_value=[{"id": "synthetic", "address": address}]), \
             patch.object(cli, "get_schedule") as schedule, redirect_stdout(out):
            assert cli.main(["schedule", "42 Example Road", "--json"]) == 0
        result = json.loads(out.getvalue())["results"][0]
        assert result["status"] == "ambiguous"
        assert result["exact_matches"] == result["matches"]
        assert result["matches"][0]["exact_match"] and not result["matches"][0]["auto_selectable"]
        schedule.assert_not_called()
    unit = {"id": "synthetic", "address": "2/42 Example Road, Mount Eden"}
    assert cli.rank_properties([unit], query)[0]["exact_match"]
    assert not cli.rank_properties([unit], query)[0]["auto_selectable"]
    assert cli.rank_properties([unit], "2/42 Example Road, Mount Eden")[0]["auto_selectable"]
    out = io.StringIO()
    with patch.object(cli, "lookup_properties", return_value=items), redirect_stdout(out):
        assert cli.main(["lookup", query]) == 0
    assert "1\t100/100\t10000000001\t42 Example Road, Mount Eden" in out.getvalue()
    print("[PASS] fixture scored source items, stable numbering, strict suburb, explicit picks and invalid selections")


def test_suburb_street_types_and_schedule_html():
    # Suburbs containing street-type words (e.g. Conifer Grove, Green Lane) must not hijack street type.
    for raw, expected in (
        ("10 Keywella Drive, Conifer Grove", {"unit": "", "number": "10", "suffix": "", "street": "keywella", "type": "drive", "suburb": "conifer grove"}),
        ("10 Keywella Drive Conifer Grove", {"unit": "", "number": "10", "suffix": "", "street": "keywella", "type": "drive", "suburb": "conifer grove"}),
        ("10 Keywella Drive, Conifer Grove, Auckland 2112", {"unit": "", "number": "10", "suffix": "", "street": "keywella", "type": "drive", "suburb": "conifer grove"}),
        ("10 Conifer Grove, Conifer Grove", {"unit": "", "number": "10", "suffix": "", "street": "conifer", "type": "grove", "suburb": "conifer grove"}),
        ("10 Main Road Green Lane", {"unit": "", "number": "10", "suffix": "", "street": "main", "type": "road", "suburb": "green lane"}),
        ("10 Park Rise Road Onehunga", {"unit": "", "number": "10", "suffix": "", "street": "park rise", "type": "road", "suburb": "onehunga"}),
    ):
        assert cli.parse_address(raw) == expected, (raw, cli.parse_address(raw))

    # Valid saved HTML schedule fixture parses household dates, frequencies, and put-out instruction.
    schedule_html = (S / "tests/fixtures/schedule-page.html").read_text(encoding="utf-8")
    with patch.object(cli, "fetch_text", return_value=schedule_html):
        parsed = cli.get_schedule("10000000001")
    assert parsed["address"] == "12 Tawa Road, Onehunga"
    assert parsed["household"]["next_dates"]["rubbish"] == "Friday, 1 August"
    assert parsed["household"]["next_dates"]["recycling"] == "Friday, 8 August"
    assert parsed["household"]["frequency"]["food_scraps"] == "Friday Every week"
    assert parsed["household"]["put_out"].startswith("Put bins out")

    # Label-drifted HTML with matching section headings but no parseable service dates/frequencies must fail closed (exit 6).
    drifted_html = (
        "<html><body><h1>Your collection day</h1><p>12 Tawa Road</p><p>Onehunga</p>"
        "<h2>Household collection</h2><p>General waste:</p><p>Next Friday</p>"
        "<h2>Where you can put your rubbish, food scraps and recycling for collection</h2></body></html>"
    )
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=drifted_html), redirect_stdout(out):
        code = cli.main(["schedule", "--property-id", "10000000001", "--json"])
    assert code == 6, (code, out.getvalue())
    assert json.loads(out.getvalue())["error"]["type"] == "schema_failure"
    print("[PASS] fixture suburb street-type words and HTML schedule label-drift fail-closed")


def _run_schedule(query, addresses, html, extra=()):
    """Offline end-to-end run: synthetic Council items, saved schedule HTML, no network."""
    items = {"items": [{"id": f"1000000000{i}", "address": a} for i, a in enumerate(addresses)]}
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "current_public_token", return_value="synthetic-public-token"), \
         patch.object(cli, "fetch_json", return_value=items) as fetch, \
         patch.object(cli, "fetch_text", return_value=html), \
         redirect_stdout(out), redirect_stderr(err):
        code = cli.main(["schedule", *extra, *([query] if query else []), "--json"])
    sent = None
    if fetch.call_args:
        sent = cli.urllib.parse.parse_qs(cli.urllib.parse.urlparse(fetch.call_args.args[0]).query)["query"][0]
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue()), sent


def _addr(street, kind, suburb="", number="10", suffix="", unit=""):
    return {"unit": unit, "number": number, "suffix": suffix, "street": street,
            "type": kind, "suburb": suburb}


# Rows from the #414 review probe table (row number in the comment) plus nearby valid inputs.
PARSE_ROWS_414 = [
    ("10 Mount St John Avenue Epsom", _addr("mount st john", "avenue", "epsom")),        # 12 (blocker)
    ("10 Mt St John Ave Epsom", _addr("mount st john", "avenue", "epsom")),              # 12 variant
    ("10 Mount St John Avenue, Epsom", _addr("mount st john", "avenue", "epsom")),       # 13
    ("10 Mount St John Avenue, Epsom, Auckland 1023", _addr("mount st john", "avenue", "epsom")),
    ("10 Keywella Drive Conifer Grove", _addr("keywella", "drive", "conifer grove")),    # 1
    ("12 Grove Road, Conifer Grove", _addr("grove", "road", "conifer grove", "12")),     # 2
    ("12 Grove Road Conifer Grove, Auckland 2112", _addr("grove", "road", "conifer grove", "12")),  # 15
    ("1 Grove Road Green Lane", _addr("grove", "road", "green lane", "1")),
    ("5 Bay View Road, Mount Eden", _addr("bay view", "road", "mount eden", "5")),       # 8
    ("5 Bay View Road Mount Eden", _addr("bay view", "road", "mount eden", "5")),        # 8
    ("3/10 Park Terrace, Grafton", _addr("park", "terrace", "grafton", unit="3")),       # 9
    ("12A Tawa Rd Onehunga", _addr("tawa", "road", "onehunga", "12", "a")),             # 10
    ("12A Grove Road, Conifer Grove", _addr("grove", "road", "conifer grove", "12", "a")),  # 10
    ("10 Park Rise Road Onehunga", _addr("park rise", "road", "onehunga")),             # 11
    ("5 Green Lane East Remuera", _addr("green", "lane", "east remuera", "5")),          # 11
    ("12 St Heliers Bay Road St Heliers", _addr("st heliers bay", "road", "st heliers", "12")),  # 11
    ("8 Way Street Grey Lynn", _addr("way", "street", "grey lynn", "8")),                # 11
    ("4 Queen St Ponsonby", _addr("queen", "street", "ponsonby", "4")),                  # nearby
    ("7 Saint Vincent Avenue Remuera", _addr("st vincent", "avenue", "remuera", "7")),   # nearby
    ("2 Queen St, St Marys Bay", _addr("queen", "street", "st marys bay", "2")),         # nearby
]
UNPARSED_ROWS_414 = ["Conifer Grove", "Flat 2, 7 Beach Road, Mairangi Bay", ", , ,", "12 , Road"]  # 6, 14, 18
# (query, Council items, expected selected index, expected upstream query or None)
E2E_ROWS_414 = [
    ("10 Mount St John Avenue Epsom", ["10 Mount St John Avenue, Epsom, Auckland 1023"], 0,
     "10 mount st john avenue epsom"),                                                   # 12 (blocker)
    ("10 Mt St John Ave Epsom", ["10 Mount St John Avenue, Epsom, Auckland 1023",
                                "10 Mount St John Street, Epsom, Auckland 1023"], 0, None),
    ("10 Keywella Drive Conifer Grove", ["10 Keywella Drive, Conifer Grove, Auckland 2112"], 0,
     "10 keywella drive conifer grove"),                                                 # 1
    ("12 Grove Road, Conifer Grove", ["12 Grove Road, Conifer Grove, Auckland 2112"], 0, None),  # 2
    ("12 Grove Road Conifer Grove, Auckland 2112", ["12 Grove Road, Conifer Grove, Auckland 2112"], 0,
     "12 grove road conifer grove"),                                                     # 15
    ("1 Queen Street, Auckland Central", ["1 Queen Street, Auckland Central, Auckland 1010"], 0, None),  # 7
    ("3/10 Park Terrace, Grafton", ["3/10 Park Terrace, Grafton", "4/10 Park Terrace, Grafton"], 0, None),  # 9
    ("10 Queen St Green Lane", ["10 Queen Street, Green Lane, Auckland 1051"], 0, None),  # nearby
]


def _check_parse_row(raw, expected):
    assert cli.parse_address(raw) == expected, (raw, cli.parse_address(raw))


def _check_unparsed_row(raw):
    assert cli.parse_address(raw) is None, (raw, cli.parse_address(raw))


def _check_e2e_row(query, addresses, want, sent_query):
    html = (S / "tests/fixtures/schedule-page.html").read_text(encoding="utf-8")
    code, payload, sent = _run_schedule(query, addresses, html)
    result = payload["results"][0]
    assert code == 0 and result["status"] == "exact", (query, code, result.get("status"))
    assert result["matched_property"]["id"] == f"1000000000{want}", (query, result["matched_property"])
    assert result["household"]["next_dates"]["rubbish"] == "Friday, 1 August", query
    if sent_query:
        assert sent == sent_query, (query, sent)


def _check_schedule_page_rows():
    """Rows 3, 4, 5, 17 (schedule page drift/empty/no food scraps/blocked) and row 19."""
    html = (S / "tests/fixtures/schedule-page.html").read_text(encoding="utf-8")
    drifted = (html.replace("Rubbish:", "General waste:").replace("Recycling:", "Mixed:")
               .replace("Food scraps:", "Organics:").replace("<h4>", "<h5>").replace("</h4>", "</h5>")
               .replace("Rubbish</h5>", "Waste</h5>").replace("Recycling</h5>", "Mixed</h5>")
               .replace("Food scraps</h5>", "Organics</h5>"))
    empty = re.sub(r"<div>.*</div>", "", html, flags=re.S)
    blocked = (S / "tests/fixtures/blocked-live.html").read_text(encoding="utf-8")
    for page in (drifted, empty, blocked):
        code, payload, _ = _run_schedule(None, [], page, ("--property-id", "10000000001"))
        assert code == 6 and payload["error"]["type"] == "schema_failure", (code, payload)
    no_food = re.sub(r"<span>Food scraps:</span>\s*<span>[^<]*</span>", "", html)
    no_food = re.sub(r"<div>\s*<h4>Food scraps</h4>.*?</div>", "", no_food, flags=re.S)
    code, payload, _ = _run_schedule(None, [], no_food, ("--property-id", "10000000001"))
    household = payload["results"][0]["household"]
    assert code == 0 and household["next_dates"]["food_scraps"] is None, payload
    assert household["frequency"]["food_scraps"] is None and household["next_dates"]["rubbish"], household
    code, payload, _ = _run_schedule("9" * 5000 + " Tawa Road Onehunga", [], html)
    assert code == 6 and "error" in payload, (code, payload)


def review_414_checks():
    """Every regression row as an independent zero-argument check."""
    return ([lambda r=r, e=e: _check_parse_row(r, e) for r, e in PARSE_ROWS_414]
            + [lambda r=r: _check_unparsed_row(r) for r in UNPARSED_ROWS_414]
            + [lambda row=row: _check_e2e_row(*row) for row in E2E_ROWS_414]
            + [_check_schedule_page_rows])


def test_review_414_probe_regressions():
    checks = review_414_checks()
    for check in checks:
        check()
    print(f"[PASS] fixture #414 review probes: {len(checks)} rows incl. Mount St John, Conifer Grove, units, saints, drift")


if __name__ == "__main__":
    status = run_contract_test(S)
    test_matching()
    test_cli()
    test_bad_request()
    test_limits_and_errors()
    test_normalised_upstream_query()
    test_scores_and_pick()
    test_suburb_street_types_and_schedule_html()
    test_review_414_probe_regressions()
    raise SystemExit(status)
