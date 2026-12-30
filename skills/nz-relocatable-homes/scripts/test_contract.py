#!/usr/bin/env python3
"""Check listing prices, ranges, quotes, structure and upstream failures."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]


def check(source=PAGE, code=0, args=(), final=None):
    out = io.StringIO()

    def fetch(url, **kwargs):
        if isinstance(source, Exception):
            raise source
        return source.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.BASE
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] and meta["total"] == 2
    assert "latest_data" not in meta and "quoted separately" in meta["general_quote_terms"]
    return data


def check_fixtures():
    a, b = check()["results"]
    assert a["price_nzd"] == 75000 and not a["from_price"] and a["area_sqm"] == "99"
    assert b["from_price"] and b["price_nzd"] == 130000 and b["bedrooms"] == "3-5"
    assert "starting price" in check(args=["--bedrooms", "5"])["meta"]["note"]
    assert b["area_sqm"] == "120-170" and check(args=["--title", "CLASSIC"])["results"] == [b]
    assert check(args=["--title", "CLÁ’SSIC"])["results"] == [b]
    assert check(args=["--bedrooms", "3", "--bathrooms", "1"])["results"] == [a, b]
    for beds in ("4", "5"):
        assert check(args=["--bedrooms", beds, "--max-price", "130000"])["results"] == [b]
    assert check(args=["--max-price", "129999"])["results"] == [a]
    assert check(PAGE.replace("1 Bathrooms", "2 Bathrooms", 1), args=["--bathrooms", "2"])["results"] == [
        dict(a, bathrooms=2)]
    for args in (["--bedrooms", "6"], ["--bathrooms", "2"], ["--max-price", "74999"],
                 ["--bedrooms", "0"], ["--max-price", "-1"], ["--title", "classic", "--max-price", "80000"]):
        check(code=2, args=args)
    for old, new in (("The Convair", "SOLD"), ("$75,000", "$75,00"), ("3-5", "5-3"),
                     ("99 SQM", "99"), ("1 Bathrooms", ""), ("6154627493", "54321"),
                     ("Learn More", ""), ("Asking Price From", "Price"),
                     ('class="property-details"', 'class="other"')):
        assert old in PAGE
        partial = check(PAGE.replace(old, new, 1))
        meta = partial["meta"]
        second = old in ("3-5", "Asking Price From")
        assert partial["results"] == ([a] if second else [b])
        assert meta["partial"] and meta["skipped_count"] == 1
        number, row = (2, b) if second else (1, a)
        assert meta["skipped"] == [f"card {number} ({row['title'].replace(old, new)})"]
    repeated = PAGE.replace(cli.HEADING, cli.HEADING + PAGE.split(cli.HEADING)[1] + cli.HEADING, 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(repeated.encode(), "", cli.BASE)), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main([]) == 0
    assert "2/3" in out.getvalue() and "Skipped 1 card 2" in err.getvalue() and "Convair" in err.getvalue()
    # A price cap must not choose one of two conflicting quotes for the same home.
    for conflict in (repeated.replace("$75,000", "$65,000", 1), repeated.replace("$75,000", "$85,000", 1)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict.encode(), "", cli.BASE)):
            result = cli.run([])
            assert result["results"] == [b] and result["meta"]["skipped_count"] == 2
            assert cli.run(["--max-price", "80000"])["error"]["code"] == 6
    check(PAGE.replace("$75,000", "$75,00"), 6, ["--title", "Convair"])
    check(PAGE.replace("Bathrooms", ""), 6)
    for old, new in (("quoted separately", "included"), ("</html>", ""),
                     ("</html>", '<a rel="next"></a></html>')):
        check(PAGE.replace(old, new, 1), 6)
    check("", 6)
    for args in (["--page", "2"], ["--title", " "], ["--title", "unknown"]):
        check(code=2, args=args)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


def check_empty_listing():
    empty = PAGE[:PAGE.index(cli.HEADING)] + PAGE[PAGE.index("<p>Sold and on the road"):]

    check(empty, 6, ["--title", "Classic"])
    check(PAGE.replace(cli.OPEN, cli.OPEN + "<!--").replace(cli.END, "-->" + cli.END), 6)
    check(PAGE.replace(cli.HEADING, "<h2>", 1), 6)
    check(code=6, final=cli.BASE + "other/")


if __name__ == "__main__":
    check_empty_listing()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("pricing, ranges, availability and failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
