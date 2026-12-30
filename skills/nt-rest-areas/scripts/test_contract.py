#!/usr/bin/env python3
"""Audit the skill and exercise NT rest stops without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "over a day ago" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("rest_stop_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ('<html><!--\nPage generated: 24 December 2026 01:00:00\n-->'
            '<meta name="dcterms.modified" content="2025-11-13 10:20:41"><h1>Road rest stops in NT</h1>')
    for i, (_, section) in enumerate(cli.ROUTES):
        page += {0: "<h2>Stuart Highway</h2>", 4: "<h2>Other highways</h2>"}.get(i, "")
        page += f"<h3>{section}</h3><table><tbody>" + sample["header"] + "</tbody></table><script>toggle()</script>"
    page += "<h2>Contact</h2></html>"
    complete = page.replace("</tbody>", "".join(sample["rows"]) + "</tbody>")

    def run(*flags, source=complete, code=0):
        response = (source.encode(), "text/html", cli.URL)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=response), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags, "--json"]) == code
        return json.loads(out.getvalue())

    for route in ("Stuart Highway", "Stuart Hwy"):
        stops = run("--highway", route, "--stop", "Mount–Dām",
                    source=complete.replace("Example Dam", "Mt. Dam"))["results"]
        assert len(stops) == 4 and stops[0]["stop"] == "Mt. Dam (closed)"
    filtered = run("--facility", "Nō–camping", "--highway", "Victoria")
    assert len(filtered["results"]) == 1 and "exclusions" in filtered["meta"]["warning"]
    assert "no camping" in filtered["results"][0]["facilities_and_notes"]
    assert run("--facility", "tables")["meta"]["returned"] == 6
    toilets = complete.replace(">table<", ">toilet<", 1).replace(">table<", ">toilets<")
    assert run("--facility", "toilets", source=toilets)["meta"]["returned"] == 6
    assert run("--facility", "table", "--stop", "border")["meta"]["match"] == "no match"
    run("--facility", "’", code=2)
    run(source=complete.replace("<h2>Stuart", "Service unavailable<h2>Stuart"), code=6)
    closed = complete.replace(">table<", ">toilets temporarily unavailable<", 1)
    stop, = run("--facility", "toilet", source=closed)["results"]
    assert stop["facilities_and_notes"] == ["toilets temporarily unavailable", "no camping"]
    visible = complete.replace("Example Dam", "Hidden Valley", 1)
    assert run("--stop", "Hīdden", source=visible)["meta"]["returned"] == 1
    hidden = complete.replace('<td headers="a">', '<td class="hidden" headers="a">', 1)
    assert run(source=hidden)["meta"]["skipped_count"] == 1
    run(source=complete.replace("</html>", '<a rel = "next">More</a></html>'), code=6)
    malformed = complete.replace('<td headers="a">', '<td>', 1)
    info = run(source=malformed)["meta"]
    assert info["skipped_count"] == 1 and "Example Dam" in info["skipped"][0]
    mixed = page.replace("</tbody>", sample["rows"][0] + "</tbody>", 1)
    reply = (mixed.encode(), "text/html", cli.URL)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--stop", "Dām", "--json"]) == 0
    payload = json.loads(out.getvalue())
    assert len(payload["results"]) == 1 and payload["meta"]["partial"]
    assert cli.ROUTES[1][1] in payload["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--stop", "ghost", "--json"]) == 6
    assert json.loads(out.getvalue())["meta"]["match"] == "unknown"
    for source in (page, page.replace("</tbody>", "Maintenance</tbody>")):
        reply = (source.encode(), "text/html", cli.URL)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--json"]) == 6
        assert json.loads(out.getvalue())["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    raise SystemExit(main())
