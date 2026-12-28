#!/usr/bin/env python3
"""Audit the skill and exercise ACT heavy vehicle registration fees without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("heavy_vehicle_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_unreadable_match():
    import cli
    import io
    from contextlib import redirect_stdout, redirect_stderr
    from unittest.mock import patch

    source = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = "<html><main><h1>Heavy vehicle registration fees</h1>"
    for title in cli.SECTIONS.values():
        page += f"<h2>{title}</h2>"
        if title == cli.SECTIONS["dolly", None]:
            page += "".join(source[title]).replace("$45.00", "unreadable") + "</div>"
    page += "</main></html>"
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_text", return_value=page), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            assert cli.main(["dolly", "--search", "absent", *flags]) == 6
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["error"]["code"] == 6
        else:
            assert "Skipped 1" in err.getvalue() and "5 axles" in err.getvalue()


def check_motor_components():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    def table(title, item, annual):
        labels = (title, "3 months", "6 months", "12 months")
        heads = "".join(f'<th id="c{i}">{s}</th>' for i, s in enumerate(labels))
        values = (item, "$8.40", "$16.80", annual)
        cells = "".join(f'<td headers="c{i}">{s}</td>' for i, s in enumerate(values))
        return f"<table><thead><tr>{heads}</tr></thead><tbody><tr>{cells}</tr></tbody></table>"

    name = "long combination truck with 2 or more axle"
    insurance = "motor accident injuries insurance provider"
    page = "<html><main><h1>Heavy vehicle registration fees</h1>"
    for key, title in cli.SECTIONS.items():
        page += f"<h2>{title}</h2>"
        if key == ("combination", "0"):
            page += "<p>A truck. Fees are correct as at 1 July 2026. All fees are subject to change without notice.</p>"
            page += table("Totals for " + name, "APIA " + insurance, "$19,706.40")
            page += "<p>Fee components breakdown</p>"
            page += table("Government fee component", "Road rescue fee", "$33.70")
            page += table("Roads component", "For " + name + "s", "$16,592.00")
            page += table("Regulatory component", "For " + name + "s", "$958.00")
            page += table(insurance.capitalize() + " component", "APIA", "$1,995.00")
    page += "</main></html>"

    def run(*args, source=page, code=0):
        with patch.object(cli, "fetch_text", return_value=source), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["combination", "--credit", "0", "--json", *args]) == code, out.getvalue()
        return json.loads(out.getvalue())

    total = run("--search", "2 or more axles")
    assert total["results"][0]["table"].endswith("axle") and not total["meta"]["components_only"]
    assert total["results"][0]["fees_aud"]["12 months"] == "$19,706.40"
    parts = run("--components")
    assert parts["meta"]["components_only"] and not parts["meta"]["partial"]
    assert "subtotal" in parts["meta"]["warning"]
    assert [r["fees_aud"]["12 months"] for r in parts["results"]] == [
        "$33.70", "$16,592.00", "$958.00", "$1,995.00"]
    assert all("same_amount_as_another_provider" not in r for r in parts["results"])
    rescue = run("--components", "--search", "“Rōad–rescue”")
    assert rescue["results"] == parts["results"][:1]
    assert run("--components", "--search", "apia")["results"] == parts["results"][-1:]
    damaged = page.replace('$33.70', 'unavailable').replace('headers="c0">Road rescue', '>Road rescue')
    partial = run("--components", source=damaged)
    assert partial["meta"]["skipped_count"] == 1 and "Road rescue fee" in partial["meta"]["skipped"][0]
    assert partial["results"] == parts["results"][1:]
    run("--components", "--search", "rescue", source=damaged, code=6)
    run("--components", source=page.replace("Roads component", "Unknown component"), code=6)
    run("--components", source=page.replace("Regulatory component", "Roads component"), code=6)
    # A complete-looking component table can lose a whole row.
    extra = table("Totals for " + name, "GIO " + insurance, "$19,650.00")
    extra_row = extra.split("<tbody>")[1].split("</tbody>")[0]
    missing = page.replace("</tbody>", extra_row + "</tbody>", 1)
    meta = run("--components", source=missing)["meta"]
    assert meta["partial"] and "gio" in " ".join(meta["skipped"]).lower(), meta
    run("--components", "--search", "GIO", source=missing, code=6)
    changed = page.replace("For " + name + "s", "For short combination truck with 2 axles", 1)
    assert run("--components", source=changed)["meta"]["partial"]
    with patch.object(cli, "fetch_text") as get, redirect_stdout(io.StringIO()) as out:
        assert cli.main(["semi", "--components", "--json"]) == 2
        assert "component tables" in json.loads(out.getvalue())["error"]["message"]
        get.assert_not_called()


def check_redirects():
    import cli
    from unittest.mock import patch
    url = cli.URL
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


if __name__ == "__main__":
    check_redirects()
    check_unreadable_match()
    check_motor_components()
    import cli
    from unittest.mock import patch
    from argparse import Namespace
    with patch.object(cli, "fetch_text", return_value="page"), patch.object(
            cli, "parse", return_value=("2020-07-01", "truck", [{"item": "A", "table": "B"}], [])):
        result = cli.lookup(Namespace(group="truck", credit="0", search=None))
        assert "Old schedule" in result["meta"]["warning"]

    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    raise SystemExit(main())
