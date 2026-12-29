#!/usr/bin/env python3
"""Check publisher edition selection with synthetic bibliographic values."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/edition.html").read_text()
A, B = "9780000000002", "9780000000019"


def run(isbn=A, response=PAGE, code=0):
    out = io.StringIO()
    responses = response if isinstance(response, list) else [response]
    with redirect_stdout(out), patch.object(cli, "fetch", side_effect=responses) as fetch:
        assert cli.main([isbn, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BOOKS) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert result["meta"]["source_url"].endswith(result["results"][0]["isbn"])
        assert fetch.call_count == len(responses)
    return result


def fixtures():
    page = (ROOT / "tests/fixtures/single.html").read_text()
    isbn = "9780241746905"
    canonical = cli.BOOKS + "can-socialists-be-happy-" + isbn
    for flags in (["--json"], []):
        reply = page.encode(), "text/html", canonical
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main([isbn] + flags) == 0
        assert "No other editions listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"][0]["isbn"] == isbn and data["results"][0]["other_editions"] == []
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.BOOKS)):
        assert cli.query([isbn])["error"]["code"] == 6
    assert data["meta"]["other_editions_listed"] == 0
    missing = page.replace("workExample", "unknown")
    meta = run(isbn, response=missing)["meta"]
    assert meta["partial"] and meta["other_editions_listed"] is None
    with patch.object(cli, "fetch", return_value=missing), redirect_stdout(io.StringIO()) as out:
        assert cli.main([isbn]) == 0
    assert "0 of unknown" in out.getvalue() and "No other editions listed" not in out.getvalue()
    run(isbn, response=page.replace("</html>", "<a rel='next'></a></html>"), code=6)
    data = run("978-0-000-00000-2")
    row, = data["results"]
    assert row["isbn"] == A and row["published"] == "2025-02-01" and row["pages"] == 123
    assert row["format"] == "Trade Paperback" and row["rrp_aud"] == "$12.99"
    assert row["other_editions"][0]["published"] == "2024-09-10"
    assert not data["meta"]["partial"]
    target = PAGE.replace(A, "SWAP").replace(B, A).replace("SWAP", B)
    target = target.replace("12.99", "17.95").replace("Trade Paperback", "Hardback")
    # The ISBN route can first redirect to another edition of the same work.
    first, requested = cli.BOOKS + "sample-" + A, cli.BOOKS + "sample-" + B
    replies = [(PAGE.encode(), "text/html", first), (target.encode(), "text/html", requested)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch:
        row, = cli.query([B])["results"]
        assert [call.args[0] for call in fetch.call_args_list] == [cli.BOOKS + B, requested]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[replies[0], (target.encode(), "text/html", first)]):
        assert cli.query([B])["error"]["code"] == 6
    assert row["isbn"] == B and row["format"] == "Hardback" and row["rrp_aud"] == "$17.95"
    run(B, response=[PAGE, PAGE], code=6)
    run(response=PAGE.replace("1 February 2025", "2 February 2025", 1), code=6)


def edition_details():
    page = PAGE.replace('>Sample</h1>', '>Māui’s–Tale</h1><p class="c-book-details__subtitle">Part &amp; whole</p>')
    page = page.replace('"name": "Sample"', '"name": "Mauis Tale"')
    page = page.replace("Trade Paperback", "Audio Download").replace(
        "<li><span>RRP:", "<li><span>Narrator:</span> A. Reader</li><li><span>RRP:")
    row, = run("“978‑0–000 00000—2”", page)["results"]
    assert row["isbn"] == A and row["title"] == "Māui’s–Tale"
    assert row["subtitle"] == "Part & whole" and row["narrator"] == "A. Reader"
    with patch.object(cli, "fetch", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main([A]) == 0
    assert "Narrator A. Reader" in out.getvalue() and "Part & whole" in out.getvalue()
    run(response=page.replace("Mauis Tale", "Unrelated"), code=6)
    run(response=page.replace("A. Reader</li>", "A. Reader</li><li><span>Narrator:</span> Another</li>"), code=6)
    bad = run(response=page.replace("Part &amp; whole", "\ufffd"))
    assert bad["results"][0]["subtitle"] is None and "Unverified subtitle" in bad["meta"]["issues"]
    no_card = PAGE.split('<a href="/books/sample-' + B)[0] + "</html>"
    run(B, response=no_card, code=6)
    for sample in (no_card, PAGE.replace("10 Sept 2024", "bad date")):
        result = run(response=sample)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"][0]["name"] == B
        assert result["results"][0]["isbn"] == A
    broken = run(response=PAGE.replace('sample-' + B + '">', 'oops">'))
    assert broken["meta"]["skipped_count"] == 1 and B in " ".join(broken["meta"]["issues"])
    extra = run(response=PAGE.replace('"workExample": [', '"workExample": [null, '))
    assert extra["meta"]["skipped_count"] == 1 and extra["meta"]["skipped"][0]["name"] == "Structured edition 1"
    assert extra["results"][0]["other_editions"][0]["isbn"] == B


def malformed_editions():
    duplicate = PAGE.replace('"workExample": [', '"workExample": [{"isbn": "' + B + '"}, ')
    data = run(response=duplicate)
    assert data["meta"]["other_editions_listed"] == data["meta"]["skipped_count"] == 2
    assert all(item["name"] == B for item in data["meta"]["skipped"])
    assert not data["results"][0]["other_editions"]
    repeated = PAGE.replace('"workExample": [', '"workExample": [{"isbn": "' + A + '"}, ')
    data = run(response=repeated)
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["name"] == A
    assert data["results"][0]["other_editions"][0]["isbn"] == B


def malformed_price():
    data = run(response=PAGE.replace('"offers": {', '"offers": [{}], "old": {'))
    assert data["results"][0]["rrp_aud"] is None and "Unverified RRP" in data["meta"]["issues"]
    assert data["results"][0]["isbn"] == A


def hostile():
    run(response=PAGE.replace("</html>", '<a rel = "nofollow next" href="?page=2"></a></html>'), code=6)
    for isbn in ("", "9780000000001", "123", "9780000000002/"):
        run(isbn, code=2)
    for old, new in [("</html>", ""), ("2025-02-01", "2025-02-31"), ("<span>ISBN:", "<span>ID:")]:
        run(response=PAGE.replace(old, new), code=6)
    for old, new in [("AUD", "USD"), ("$12.99", "$12.90"), ("$12.99", "from $12.99")]:
        data = run(response=PAGE.replace(old, new))
        assert data["meta"]["partial"] and data["results"][0]["rrp_aud"] is None
    for count in (1, -1):
        data = run(response=PAGE.replace("$12.99", "<del>$12.99</del>", count))
        assert data["results"][0]["rrp_aud"] is None and "Unverified RRP" in data["meta"]["issues"]
    data = run(response=PAGE.replace("10 Sept 2024", "31 Sept 2024"))
    assert data["meta"]["skipped_count"] == 1 and not data["results"][0]["other_editions"]
    run(response=cli.nzfetch.Blocked("403"), code=4)
    run(response=cli.nzfetch.FetchError("timeout"), code=5)
    missing = cli.nzfetch.UnexpectedReply("404")
    missing.status = 404
    run(response=missing, code=5)
    from urllib.error import HTTPError
    page = (ROOT / "tests/fixtures/not-found.html").read_bytes()
    for final, status in ((cli.BOOKS, 5), (cli.BOOKS + A, 2)):
        missing.__cause__ = HTTPError(final, 404, "Not Found", {}, io.BytesIO(page))
        run(response=missing, code=status)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(response=limited, code=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    edition_details()
    malformed_editions()
    malformed_price()
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
