#!/usr/bin/env python3
"""Offline checks shared by the tests of a skill that reads Figure.NZ tables."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import cli
import figurenz
import tablekit

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
nzfetch = tablekit.nzfetch


def search_page(rows: list[dict]) -> bytes:
    """The part of a Figure.NZ search page that the skill reads, behind the menu content that it must not read."""
    menu = json.dumps({"topics": [{"results": [{"type": "chart_instance", "title": "Menu chart"}]}]})
    return (f"<html><script>app.menu({menu});</script><script>app.render_search_results("
            f"document.getElementById('search-results'), {{\n results: {json.dumps(rows)},\n page: 1}});</script></html>").encode()


def down(status: int = 503, wait: str | None = None) -> nzfetch.FetchError:
    failure = nzfetch.FetchError(f"HTTP {status} from https://figure.nz/table")
    failure.status, failure.retry_after = status, wait
    return failure


class Source:
    """Stands in for figure.nz. `tables` maps a table's short address, or any full address, to its bytes or to replies in turn."""

    def __init__(self, tables: dict[str, object], found: object) -> None:
        self.tables, self.found, self.asked = dict(tables), found, []

    def fetch(self, url: str, **options):
        assert options["allowed_hosts"] == {"figure.nz"} and options["timeout"] and options["max_bytes"]
        self.asked.append(url)
        if "/search/?" in url:
            reply = self.found
        elif url in self.tables:
            reply = self.tables[url]
        else:
            slug = re.fullmatch(r"https://figure\.nz/table/(\w+)/download(?:-source-dataset)?", url)[1]
            reply = self.tables[slug]
        if isinstance(reply, list) and reply and not isinstance(reply[0], dict):
            reply = reply.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return (search_page(reply) if isinstance(reply, list) else reply), "", url


def listed() -> list[dict]:
    return json.loads((FIXTURES / "search.json").read_text(encoding="utf-8"))


def stored() -> dict[str, bytes]:
    """The saved downloads by table address. A workbook is kept as JSON cells and rebuilt."""
    if workbooks := sorted(FIXTURES.glob("table-*.json")):
        import xlsx_fixture

        return {path.stem.split("-")[-1]: xlsx_fixture.make(xlsx_fixture.load(path)) for path in workbooks}
    return {path.stem.split("-")[-1]: path.read_bytes() for path in FIXTURES.glob("table-*.csv")}


def ask(*args: str, source: Source | None = None, expected: int = 0, cache: str | None = None, later: timedelta = timedelta(0),
        text: bool = False, min_rows: int = 1):
    """Run the CLI against the stand-in source and return its JSON (or its text)."""
    source = source or Source(stored(), listed())
    out, err, sleeps = io.StringIO(), io.StringIO(), []
    now = tablekit.utc_now() + later
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": cache or folder}), \
            patch.object(nzfetch, "fetch_bytes", source.fetch), patch.object(tablekit.time, "sleep", sleeps.append), \
            patch.object(tablekit, "utc_now", lambda: now), redirect_stdout(out), redirect_stderr(err):
        tables = getattr(cli, "TABLES", {})
        kept = {name: table.min_rows for name, table in tables.items()}  # the fixtures are shorter than the real tables
        try:
            for table in tables.values():
                table.min_rows = min_rows
            code = cli.main([*args] if text else [*args, "--json"])
        finally:
            for name, rows in kept.items():
                tables[name].min_rows = rows
    assert code == expected, (args, code, out.getvalue()[:1500], err.getvalue()[:1500])
    source.sleeps = sleeps
    if text:
        return out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    reply = json.loads(out.getvalue())
    assert "status" not in reply and isinstance(reply["results"], list)
    meta = reply["meta"]
    assert meta["source_url"].startswith("https://figure.nz/") and meta["publisher"] and "Figure.NZ" in meta["licence"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", meta["retrieved_at"]), meta["retrieved_at"]
    if expected:
        assert reply["results"] == [] and reply["error"]["code"] == expected
    else:
        assert meta["latest_data"] and "error" not in reply and isinstance(meta["partial"], bool)
    return reply


def source_checks(question: tuple[str, ...], slug: str) -> None:
    """How the skill finds its edition, waits when asked, fails, and uses a saved copy."""
    good = stored()[slug]
    usual = ask(*question)
    assert usual["results"] and not usual["meta"]["partial"], usual["meta"]
    assert "Source:" in ask(*question, text=True) and "figure.nz" in ask(*question, text=True)

    # A later edition in the search is the one that is read, whatever address it has.
    rows = listed()
    current = next(row for row in rows if row["url_slug"] == slug)
    year = figurenz.last_year(current["title"])
    later = {**current, "url_slug": "NewEdition12345a", "title": re.sub(rf"{year}(?!.*{year})", str(year + 1), current["title"])}
    moved = Source({**stored(), "NewEdition12345a": good}, [*rows, later])
    assert ask(*question, source=moved)["meta"]["source_url"].endswith("/NewEdition12345a")
    assert "/NewEdition12345a/download" in moved.asked[-1]
    # Another provider's table with the same title is not.
    other = {**later, "provider": {"name": "Somebody else"}}
    assert ask(*question, source=Source(stored(), [*rows, other]))["meta"]["source_url"].endswith(slug)
    # If the search fails or drops the table, the last known edition answers and says that it might not be the newest.
    for found in (down(500), [], [{**current, "title": "Renamed"}], b"<html>changed</html>"):
        reply = ask(*question, source=Source(stored(), found))
        assert reply["results"] == usual["results"] and "newest edition" in " ".join(reply["meta"]["warnings"]), found

    # HTTP 503 is this host's way of asking for a pause: two waits at most, then an honest failure.
    slow = Source({**stored(), slug: [down(), good]}, listed())
    assert ask(*question, source=slow)["results"] == usual["results"] and figurenz.SLOW_DOWN in slow.sleeps
    dead = Source({**stored(), slug: [down(), down(), down()]}, listed())
    assert ask(*question, source=dead, expected=5)["error"]["type"] == "upstream_unavailable"
    waits = Source({**stored(), slug: down(503, "600")}, listed())
    assert ask(*question, source=waits, expected=5)["error"]["retry_after"] and len(waits.asked) == 2
    ask(*question, source=Source({**stored(), slug: nzfetch.Blocked("HTTP 403")}, listed()), expected=4)
    limited = nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert ask(*question, source=Source({**stored(), slug: limited}, listed()), expected=4)["error"]["retry_after"] == "60"

    for bad in (b"<html>Sorry</html>", b"", b"\xff\xfe\x00", good[:len(good) // 3] if good[:2] == b"PK" else good[:40]):
        ask(*question, source=Source({**stored(), slug: bad}, listed()), expected=6)

    with tempfile.TemporaryDirectory() as folder:
        first = Source(stored(), listed())
        ask(*question, source=first, cache=folder)
        again = Source({}, down())
        reply = ask(*question, source=again, cache=folder, later=timedelta(hours=1))
        assert not again.asked and reply["meta"]["retrieved_at"] < tablekit.stamp(tablekit.utc_now() + timedelta(minutes=50))
        saved = ask(*question, source=Source({slug: down()}, down()), cache=folder, later=timedelta(days=3))
        assert saved["results"] == usual["results"] and "copy retrieved at" in " ".join(saved["meta"]["warnings"])
        ask(*question, source=Source({slug: down()}, down()), cache=folder, later=timedelta(days=40), expected=5)

    # A figure that should have been replaced by now is still given, with a warning.
    with patch.object(tablekit, "new_zealand_today", lambda: tablekit.date(year + 9, 1, 1)):
        assert "later release" in " ".join(ask(*question)["meta"]["warnings"])

    for wrong in (["--year", "1901"], ["--year", "20x5"], ["--from", str(year), "--to", str(year - 1)], ["--limit", "0"],
                  ["--limit", "5000"], ["--offset", "-1"], ["--offset", "99999"], ["--nonsense"], ["--year="],
                  ["--year", str(year), "--from", str(year)]):
        base = [word for word in question]
        if "--year" in base and wrong[0] in ("--year", "--from", "--year="):
            at = base.index("--year")
            del base[at:at + 2]
        ask(*base, *wrong, expected=2)


def common_checks(*question: str) -> None:
    """`question` is a complete `figures` command that the CSV fixtures answer with at least one row."""
    usual = ask(*question)
    slug = usual["meta"]["source_url"].rsplit("/", 1)[1]
    table = next(t for t in cli.TABLES.values() if t.slug == slug)
    good = stored()[slug]
    source_checks(question, slug)
    # Pages, other formats, renamed columns and cut-off files are failures, not empty answers.
    for bad in (good.replace(table.year.encode(), b"Period", 1),
                good.splitlines(keepends=True)[0]):
        ask(*question, source=Source({**stored(), slug: bad}, listed()), expected=6)
    ask(*question, expected=6, min_rows=10_000_000)

    # One bad record is left out, named and counted. The rest of the answer stands.
    lines = good.decode("utf-8-sig").splitlines()
    label, value = usual["results"][-1]["unit"], usual["results"][-1]["value"]
    hits = [n for n, line in enumerate(lines) if f",{value}," in line and label in line
            and all(str(v) in line for k, v in usual["meta"]["query"].items() if k != "years")
            and line.startswith(str(usual["results"][-1]["year"]))]
    assert hits, "the fixture has no line for the last row of the answer"
    lines[hits[0]] = lines[hits[0]].replace(f",{value},", ",n.a.,", 1)
    odd = ask(*question, source=Source({**stored(), slug: "\r\n".join(lines).encode()}, listed()))
    assert odd["meta"]["partial"] and odd["meta"]["skipped_count"] == 1 and "n.a." in odd["meta"]["skipped"][0]
    assert len(odd["results"]) == len(usual["results"]) - 1
