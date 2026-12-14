#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-cinemas."""
from __future__ import annotations

import io
import json
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES_DIR = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
from skill_metadata import load_skill, split_csv  # noqa: E402
import cli  # noqa: E402


def load_fixture_text(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def load_fixture_json(name: str):
    return json.loads(load_fixture_text(name))


def make_fixture_fetch(overrides: dict[str, object] | None = None, log: list[str] | None = None):
    """Return a fake nzfetch.fetch_text backed by deterministic local fixtures."""
    fixtures = {
        "https://www.eventcinemas.co.nz/Cinemas": load_fixture_text("event_cinemas.html"),
        "https://www.eventcinemas.co.nz/Cinemas/GetSessions": load_fixture_text("event_sessions.json"),
        "https://www.rialto.co.nz/Cinemas": load_fixture_text("rialto_cinemas.html"),
        "https://www.rialto.co.nz/Cinemas/GetSessions": load_fixture_text("rialto_sessions.json"),
        "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/cinemas": load_fixture_text("hoyts_cinemas.json"),
        "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/movies/now-showing": load_fixture_text("hoyts_movies.json"),
        "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/sessions": load_fixture_text("hoyts_sessions.json"),
        "https://prod-api.readingcinemas.com.au/settings/2": load_fixture_text("reading_settings.json"),
        "https://prod-api.readingcinemas.com.au/getcinemas": load_fixture_text("reading_cinemas.json"),
        "https://prod-api.readingcinemas.com.au/films": load_fixture_text("reading_films.json"),
    }
    if overrides:
        fixtures.update(overrides)

    def fake_fetch_text(url: str, **kwargs):
        parsed = urllib.parse.urlparse(url)
        base_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if log is not None:
            log.append(base_url)
        # Support HOYTS per-cinema session endpoints /sessions/{cinemaId}
        if base_url.startswith("https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/sessions/"):
            target = fixtures.get(base_url, fixtures["https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/sessions"])
            if isinstance(target, BaseException):
                raise target
            cid = base_url.rsplit("/", 1)[-1]
            rows = json.loads(target)
            if isinstance(rows, list):
                return json.dumps([r for r in rows if isinstance(r, dict) and str(r.get("cinemaId")) == cid])
            return target
        if base_url not in fixtures:
            raise AssertionError(f"unexpected URL in offline test: {url}")
        target = fixtures[base_url]
        if isinstance(target, BaseException):
            raise target
        if callable(target):
            return target(url, kwargs)
        return target

    return fake_fetch_text


def run_cli(argv: list[str], fetch_fn) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fetch_fn):
        try:
            with redirect_stdout(out), redirect_stderr(err):
                cli.main(argv)
        except SystemExit as exc:
            code = int(exc.code) if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


def test_all_four_chains_valid_fixtures_and_partial_failure() -> None:
    fetch_fn = make_fixture_fetch()

    code, stdout, stderr = run_cli(["cinemas", "--json"], fetch_fn)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["errors"] == [], payload["errors"]
    assert {c["chain"] for c in payload["cinemas"]} == {"event", "hoyts", "reading", "rialto"}
    assert payload["count"] == 9, payload["count"]

    # Neighbouring valid punctuation-containing movie titles match cleanly across chains.
    code, stdout, stderr = run_cli(["sessions", "Spider-Man: No Way Home", "--date", "2026-07-20", "--json"], fetch_fn)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["errors"] == [], payload["errors"]
    assert {s["chain"] for s in payload["sessions"]} == {"event", "hoyts", "reading"}, payload["sessions"]

    code, stdout, stderr = run_cli(["sessions", "Ocean's 8", "--date", "2026-07-20", "--json"], fetch_fn)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["errors"] == [], payload["errors"]
    assert {s["chain"] for s in payload["sessions"]} == {"hoyts", "rialto"}, payload["sessions"]

    # Berkeley alias resolves Berkeley Mission Bay cleanly.
    code, stdout, stderr = run_cli(["cinemas", "--chain", "berkley", "--json"], fetch_fn)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["count"] == 1 and payload["cinemas"][0]["id"] == "1013", payload

    # Genuine empty schedules still succeed with 0 results (not schema drift).
    empty_fetch = make_fixture_fetch(
        {
            "https://www.eventcinemas.co.nz/Cinemas/GetSessions": json.dumps({"Success": True, "Data": {"Movies": [], "Dates": []}}),
            "https://www.rialto.co.nz/Cinemas/GetSessions": json.dumps({"Success": True, "Data": {"Movies": [], "Dates": []}}),
            "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/sessions": "[]",
            "https://prod-api.readingcinemas.com.au/films": "[]",
        }
    )
    code, stdout, stderr = run_cli(["nowplaying", "--date", "2026-07-20", "--json"], empty_fetch)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["count"] == 0 and payload["errors"] == [], payload

    # Partial multi-chain failure: 3 chains fail, HOYTS survives -> exits 0 with results + 3 errors.
    partial_fetch = make_fixture_fetch(
        {
            "https://www.eventcinemas.co.nz/Cinemas": cli.nzfetch.Blocked("HTTP 403 blocked"),
            "https://www.rialto.co.nz/Cinemas": cli.nzfetch.FetchError("HTTP 503"),
            "https://prod-api.readingcinemas.com.au/settings/2": cli.nzfetch.FetchError("network error"),
        }
    )
    code, stdout, stderr = run_cli(["cinemas", "--json"], partial_fetch)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["count"] == 2, payload
    assert {c["chain"] for c in payload["cinemas"]} == {"hoyts"}
    assert {e["chain"] for e in payload["errors"]} == {"event", "rialto", "reading"}

    # Human-readable output renders cleanly for all commands.
    for argv in (
        ["cinemas"],
        ["movies", "--date", "2026-07-20"],
        ["sessions", "Spider-Man: No Way Home", "--date", "2026-07-20"],
        ["nowplaying", "--date", "2026-07-20"],
    ):
        code, stdout, stderr = run_cli(argv, fetch_fn)
        assert code == 0 and stdout.strip(), (argv, code, stderr)


def test_all_chains_fail_closed_with_classified_exit_codes() -> None:
    commands = [
        ["cinemas", "--json"],
        ["movies", "--date", "2026-07-20", "--json"],
        ["sessions", "Spider-Man: No Way Home", "--date", "2026-07-20", "--json"],
        ["nowplaying", "--date", "2026-07-20", "--json"],
    ]

    # All 4 chains blocked -> exit 4.
    blocked_fetch = lambda url, **kw: (_ for _ in ()).throw(cli.nzfetch.Blocked("HTTP 403 blocked"))
    for argv in commands:
        code, stdout, stderr = run_cli(argv, blocked_fetch)
        assert code == 4, f"{argv}: expected exit 4 when all chains blocked, got {code} (stdout={stdout!r}, stderr={stderr!r})"
        assert stdout == "", f"{argv}: expected empty stdout on fail-closed error, got {stdout!r}"

    # All 4 chains upstream unavailable -> exit 5.
    unavail_fetch = lambda url, **kw: (_ for _ in ()).throw(cli.nzfetch.FetchError("HTTP 503 service unavailable"))
    for argv in commands:
        code, stdout, stderr = run_cli(argv, unavail_fetch)
        assert code == 5, f"{argv}: expected exit 5 when all chains unavailable, got {code} (stderr={stderr!r})"

    # All 4 chains schema drift -> exit 6.
    drifted_fetch = make_fixture_fetch(
        {
            "https://www.eventcinemas.co.nz/Cinemas": "<html><body><div id='app'>Drifted</div></body></html>",
            "https://www.rialto.co.nz/Cinemas": "<html><body><div id='app'>Drifted</div></body></html>",
            "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/cinemas": json.dumps({"drifted": True}),
            "https://prod-api.readingcinemas.com.au/getcinemas": json.dumps({"drifted": True}),
        }
    )
    for argv in commands:
        code, stdout, stderr = run_cli(argv, drifted_fetch)
        assert code == 6, f"{argv}: expected exit 6 when all chains drift, got {code} (stderr={stderr!r})"


def test_event_and_rialto_html_drift_fails_closed() -> None:
    drifted_html = "<html><body><main><h1>Cinemas</h1><div id='spa-root'></div></main></body></html>"
    for chain, url in (
        ("event", "https://www.eventcinemas.co.nz/Cinemas"),
        ("rialto", "https://www.rialto.co.nz/Cinemas"),
    ):
        fetch_fn = make_fixture_fetch({url: drifted_html})
        code, stdout, stderr = run_cli(["cinemas", "--chain", chain, "--json"], fetch_fn)
        assert code == 6, f"{chain} HTML drift expected exit 6, got {code} (stdout={stdout!r}, stderr={stderr!r})"

        # Missing Data.Movies key in GetSessions must also fail closed with exit 6.
        sess_url = url + "/GetSessions"
        drift_sess = make_fixture_fetch({sess_url: json.dumps({"Success": True, "Data": {"Unexpected": []}})})
        code, stdout, stderr = run_cli(["nowplaying", "--chain", chain, "--date", "2026-07-20", "--json"], drift_sess)
        assert code == 6, f"{chain} GetSessions schema drift expected exit 6, got {code} (stderr={stderr!r})"


def test_malformed_upstream_fields_fail_closed_exit_6() -> None:
    cases = [
        (
            "event bad data-lat",
            ["cinemas", "--chain", "event", "--json"],
            {"https://www.eventcinemas.co.nz/Cinemas": '<a data-id="502" data-name="Queen St" data-url="/Cinema/QS" data-lat="not-a-float" data-long="174.7"></a>'},
        ),
        (
            "event NaN data-lat",
            ["cinemas", "--chain", "event", "--json"],
            {"https://www.eventcinemas.co.nz/Cinemas": '<a data-id="502" data-name="Queen St" data-url="/Cinema/QS" data-lat="NaN" data-long="174.7"></a>'},
        ),
        (
            "event non-dict movie item",
            ["movies", "--chain", "event", "--date", "2026-07-20", "--json"],
            {"https://www.eventcinemas.co.nz/Cinemas/GetSessions": json.dumps({"Success": True, "Data": {"Movies": ["bad-movie"]}})},
        ),
        (
            "event non-list Movies",
            ["movies", "--chain", "event", "--date", "2026-07-20", "--json"],
            {"https://www.eventcinemas.co.nz/Cinemas/GetSessions": json.dumps({"Success": True, "Data": {"Movies": "not-a-list"}})},
        ),
        (
            "event non-numeric RunningTime",
            ["movies", "--chain", "event", "--date", "2026-07-20", "--json"],
            {"https://www.eventcinemas.co.nz/Cinemas/GetSessions": json.dumps({"Success": True, "Data": {"Movies": [{"Id": 1, "Name": "X", "RunningTime": "two hours"}]}})},
        ),
        (
            "hoyts non-list cinemas",
            ["cinemas", "--chain", "hoyts", "--json"],
            {"https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/cinemas": json.dumps({"error": "changed"})},
        ),
        (
            "hoyts non-dict address",
            ["cinemas", "--chain", "hoyts", "--json"],
            {"https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/cinemas": json.dumps([{"id": "1013", "name": "BMB", "address": "plain string"}])},
        ),
        (
            "hoyts non-dict runtime",
            ["movies", "--chain", "hoyts", "--date", "2026-07-20", "--json"],
            {"https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/movies/now-showing": json.dumps([{"id": "M1", "name": "Film", "runtime": "120m"}])},
        ),
        (
            "hoyts non-numeric duration",
            ["movies", "--chain", "hoyts", "--date", "2026-07-20", "--json"],
            {"https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/movies/now-showing": json.dumps([{"id": "M1", "name": "Film", "duration": "TBD"}])},
        ),
        (
            "hoyts NaN latitude in JSON",
            ["cinemas", "--chain", "hoyts", "--json"],
            {"https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/cinemas": '[{"id": "1013", "name": "BMB", "latitude": NaN}]'},
        ),
        (
            "reading non-numeric latitude",
            ["cinemas", "--chain", "reading", "--json"],
            {"https://prod-api.readingcinemas.com.au/getcinemas": json.dumps([{"slug": "lynnmall", "name": "LynnMall", "latitude": "bad"}])},
        ),
        (
            "reading non-list films payload",
            ["nowplaying", "--chain", "reading", "--date", "2026-07-20", "--json"],
            {"https://prod-api.readingcinemas.com.au/films": json.dumps({"error": "drifted"})},
        ),
        (
            "reading non-numeric movieDuration",
            ["nowplaying", "--chain", "reading", "--date", "2026-07-20", "--json"],
            {"https://prod-api.readingcinemas.com.au/films": json.dumps([{"movieId": "1", "sessionId": "2", "movieName": "X", "showDateTime": "2026-07-20T18:00:00", "movieDuration": "two hours"}])},
        ),
        (
            "reading empty token",
            ["cinemas", "--chain", "reading", "--json"],
            {"https://prod-api.readingcinemas.com.au/settings/2": json.dumps({"data": {"settings": {"token": ""}}})},
        ),
    ]

    for label, argv, overrides in cases:
        code, stdout, stderr = run_cli(argv, make_fixture_fetch(overrides))
        assert code == 6, f"{label}: expected exit 6, got {code} (stdout={stdout!r}, stderr={stderr!r})"
        assert "Traceback" not in stderr, f"{label}: unexpected traceback in stderr: {stderr!r}"

    # Verify emit refuses non-finite floats (allow_nan=False).
    try:
        cli.emit({"bad": float("nan")}, True, lambda: "")
        raise AssertionError("expected emit to reject NaN")
    except ValueError:
        pass


def test_punctuation_only_filters_rejected_and_never_wildcard() -> None:
    fetch_fn = make_fixture_fetch()
    for argv in (
        ["cinemas", "--region", "!!!", "--json"],
        ["movies", "--cinema", "...", "--json"],
        ["movies", "--cinema", "---", "--json"],
        ["sessions", "!!!", "--date", "2026-07-20", "--json"],
        ["sessions", "Ocean's 8", "--cinema", "???", "--date", "2026-07-20", "--json"],
        ["nowplaying", "--cinema", "   ", "--date", "2026-07-20", "--json"],
    ):
        code, _stdout, stderr = run_cli(argv, fetch_fn)
        assert code == 2, f"{argv}: expected exit 2 on punctuation-only/blank filter, got {code} (stderr={stderr!r})"

    # Direct helper checks (defense in depth for Python callers).
    sample_cinemas = [{"id": "502", "name": "Queen Street", "slug": "queen-street", "city": "Auckland", "region": "Auckland"}]
    sample_session = {"id": "s1", "movie_id": "m1", "movie_title": None, "alternate_movie_ids": [""]}
    assert cli.resolve_cinemas(sample_cinemas, "---") == []
    assert cli.filter_region(sample_cinemas, "!!!") == []
    assert cli.matches_query(sample_cinemas[0], "!!!", ("name",)) is False
    assert cli.movie_matches_session(sample_session, "!!!") is False
    assert cli.movie_matches_session(
        {"id": "s2", "movie_id": "9001", "movie_title": "Spider-Man: No Way Home", "alternate_movie_ids": ["HO00009001"]},
        "Spider-Man: No Way Home",
    ) is True
    assert cli.movie_matches_session(
        {"id": "s3", "movie_id": "9102", "movie_title": "Ocean's 8", "alternate_movie_ids": []},
        "Ocean's 8",
    ) is True


def test_reading_token_cached_across_cinemas() -> None:
    call_log: list[str] = []
    fetch_fn = make_fixture_fetch(log=call_log)
    code, stdout, stderr = run_cli(["nowplaying", "--chain", "reading", "--date", "2026-07-20", "--json"], fetch_fn)
    assert code == 0, (code, stderr)
    payload = json.loads(stdout)
    assert payload["count"] == 3, payload
    token_fetches = [u for u in call_log if u.endswith("/settings/2")]
    films_fetches = [u for u in call_log if u.endswith("/films")]
    assert len(films_fetches) == 3, f"expected 3 cinema /films requests, got {len(films_fetches)}"
    assert len(token_fetches) == 1, f"expected 1 Reading /settings/2 token fetch across 3 cinemas, got {len(token_fetches)}: {call_log}"

    # Direct reading_sessions() call (fetching getcinemas + 3 cinemas) also fetches token once.
    direct_log: list[str] = []
    cli.clear_reading_token_cache()
    try:
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=make_fixture_fetch(log=direct_log)):
            sessions = cli.reading_sessions()
        assert len(sessions) == 3
        assert len([u for u in direct_log if u.endswith("/settings/2")]) == 1, direct_log
    finally:
        cli.clear_reading_token_cache()


def test_allowed_hosts_passed_to_nzfetch() -> None:
    declared = set(split_csv(load_skill(SKILL_DIR).metadata.get("thecolab.allowed_domains", "")))
    captured: list[set[str] | None] = []

    def spy_fetch_text(url: str, **kwargs):
        ah = kwargs.get("allowed_hosts")
        captured.append(set(ah) if ah is not None else None)
        return load_fixture_text("hoyts_cinemas.json")

    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=spy_fetch_text):
        cli.hoyts_cinemas("hoyts")
    assert captured and captured[0] is not None, "allowed_hosts must be passed to nzfetch.fetch_text"
    assert captured[0] == declared, f"allowed_hosts mismatch: {captured[0]} != {declared}"

    # Disallowed host is rejected by nzfetch before opening any connection.
    try:
        cli.request_text("https://unlisted.example/cinemas")
        raise AssertionError("expected CliError for unlisted host")
    except cli.CliError as exc:
        assert "allowlist" in str(exc).lower(), str(exc)


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_all_four_chains_valid_fixtures_and_partial_failure()
    test_all_chains_fail_closed_with_classified_exit_codes()
    test_event_and_rialto_html_drift_fails_closed()
    test_malformed_upstream_fields_fail_closed_exit_6()
    test_punctuation_only_filters_rejected_and_never_wildcard()
    test_reading_token_cached_across_cinemas()
    test_allowed_hosts_passed_to_nzfetch()
    print("[PASS] nz-cinemas fixtures, fail-closed parsing, filter validation, and token cache tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
