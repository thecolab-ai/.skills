#!/usr/bin/env python3
"""Offline Westinghouse product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import MAP, ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        sitemap = MAP.encode(), "application/xml", cli.INDEX
        model = cli.models(MAP)[ITEM]["url"]
        get.side_effect = [sitemap, (PAGE.replace(model, model.rstrip("/")).encode(), "text/html", model.rstrip("/"))]
        assert run(ITEM)[0] == 0
        get.side_effect = [sitemap, (PAGE.encode(), "text/html", cli.ROOT)]
        assert run(ITEM)[0] == 6
        get.side_effect = [(MAP.encode(), "application/xml", cli.ROOT)]
        assert run("ZZZ", "--list")[0] == 6
    with patch.object(cli, "fetch", return_value=MAP) as fetch:
        for args in ([""], ["../abc"], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for args in (["WBE5300SC-L"], ["WSF"], ["ZZZ", "--list"]):
            assert run(*args)[0] == 2
        for bad in ("", MAP[:-20], MAP.replace("2026-", "2999-"), MAP.replace("dishwashing", "washing"),
                    MAP.replace("+00:00", ""), MAP.replace("lastmod", "date")):
            fetch.return_value = bad
            assert run(ITEM)[0] == 6
        for key in ("</html>", "845 mm", "Total width", "598", 'data-countries=""', "WSF6602WC",
                    "class=\"dimension\"", "H(mm)"):
            fetch.side_effect = [MAP, PAGE.replace(key, "changed", 1)]
            assert run(ITEM)[0] == 6, key
        hidden = PAGE.replace("<h4", "<!--<h4").replace("</ul>", "</ul>-->")
        fetch.side_effect = [MAP, hidden]
        assert run(ITEM)[0] == 6
        alternate = PAGE.replace("Total ", "Total product ")
        fetch.side_effect = [MAP, alternate]
        code, doc = run(ITEM)
        assert not code and doc["results"][1] == dict(label="Total product width (mm)", value="598 mm")
        fetch.side_effect = [MAP, alternate.replace("598 mm", "599 mm", 1)]
        assert run(ITEM)[0] == 6
        fetch.side_effect = [MAP, PAGE.replace("</html>", '<link rel = "alternate next" href="?page=2"></html>')]
        assert run(ITEM)[0] == 6
        width = next(line for line in alternate.splitlines() if "Total product width" in line)
        fetch.side_effect = [MAP, PAGE.replace("</ul>", width.replace("598 mm", "599 mm") + "</ul>")]
        assert run(ITEM)[0] == 6
        fetch.side_effect = [MAP, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


def partial_checks():
    with patch.object(cli, "fetch") as fetch:
        fetch.side_effect = [MAP, MAP, PAGE]
        code, doc = run("“wbē5300sc – r”", "--list")
        assert not code and doc["results"][0]["model"] == "WBE5300SC-R"
        assert run(" ‘wsf6602wc’ ")[0] == 0
        # A nested feature page is not a second model listing.
        child = cli.models(MAP)[ITEM]["url"] + "features/"
        nested = MAP.replace("</urlset>", f"<url><loc>{child}</loc></url></urlset>")
        fetch.side_effect = [nested, PAGE]
        assert run(ITEM)[0] == 0
        # A noncanonical lookalike should be skipped without hiding the exact URL.
        for suffix in ("?utm_source=example", "#info"):
            extra = f'<url><loc>{cli.models(MAP)[ITEM]["url"]}{suffix}</loc></url>'
            for mixed in (MAP.replace("<url>", extra + "<url>", 1), MAP.replace("</urlset>", extra + "</urlset>")):
                fetch.side_effect = [mixed, PAGE]
                code, doc = run(ITEM)
                assert code == 0 and doc["meta"]["skipped_count"] == 1
        oven = next(line for line in MAP.splitlines() if "wve613dsca" in line)
        unreadable = MAP.replace(oven, oven + oven.replace("wve613dsca", "wv&#xfffd;614dsca"))
        fetch.side_effect = [unreadable, unreadable]
        assert run("WVE614DSCA")[0] == 6
        code, doc = run("W", "--list")
        assert code == 0 and doc["meta"]["skipped_count"] == 1
        for bad in (oven.replace("2026", "2999"), oven.replace("lastmod", "date"),
                    oven.replace("wve613dsca/", "wve613dsca/?unexpected"),
                    oven + oven, oven + "<url/>"):
            broken = MAP.replace(oven, bad)
            fetch.side_effect = [broken, broken, PAGE, broken, broken]
            code, doc = run("W", "--list")
            meta = doc["meta"]
            assert code == 0 and meta["partial"] and meta["skipped_count"] == (2 if bad == oven + oven else 1)
            assert any(r["model"] == ITEM for r in doc["results"])
            assert "WVE613DSCA" in meta["skipped"][0] or "Sitemap entry" in meta["skipped"][0]
            assert run(ITEM)[0] == 0
            assert run("ZZ", "--list")[0] == 6 and run("ZZ")[0] == 6
        adj = next(line for line in PAGE.splitlines() if "Height adjustment" in line)
        for bad in (adj.replace("20 </span>", ""), adj.replace("20 ", "�"),
                    adj.replace('countries=""', 'countries="NZ"'), adj + adj):
            fetch.side_effect = [MAP, PAGE.replace(adj, bad)]
            code, doc = run(ITEM)
            assert code == 0 and len(doc["results"]) == 3 and doc["meta"]["partial"]
            assert doc["meta"]["skipped_count"] == (2 if bad == adj + adj else 1)
            assert "Height adjustment" in doc["meta"]["skipped"][0]


def capacity_checks():
    def section(title, labels):
        sample = next(line for line in PAGE.splitlines() if "Height adjustment" in line)
        rows = "".join(sample.replace("Height adjustment (mm)", label).replace("20 ", value)
                       for label, value in labels)
        return f'<h4 class="title">{title}</h4><ul class="specification-category">{rows}</ul>'

    profile = section("Product profile", [("Type", "Example"), ("Place settings", "12"), ("Capacity", "9")])
    oven = section("Main oven", [("Gross capacity litres", "70"), ("Useable capacity litres", "60")])
    with patch.object(cli, "fetch") as fetch:
        for extra, title, labels in ((profile, "Product profile", [("Place settings", "12"), ("Capacity", "9")]),
                                     (oven, "Main oven", [("Gross capacity litres", "70"), ("Useable capacity litres", "60")])):
            fetch.side_effect = [MAP, PAGE.replace("<footer>", extra + "<footer>")]
            code, doc = run(ITEM)
            assert not code and len(doc["results"]) == 4 and not doc["meta"]["partial"]
            assert doc["meta"]["capacity_rows"] == [dict(section=title, label=k, value=v) for k, v in labels]
        fetch.side_effect = [MAP, PAGE.replace("<footer>", oven + oven + "<footer>")]
        code, doc = run(ITEM)
        assert not code and not doc["meta"]["capacity_rows"] and doc["meta"]["skipped_count"] == 1
        damaged = profile.replace("Capacity", "Capac&#xfffd;ty")
        fetch.side_effect = [MAP, PAGE.replace("<footer>", damaged + "<footer>")]
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped_count"] == 1
        assert [row["label"] for row in doc["meta"]["capacity_rows"]] == ["Place settings"]


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        partial_checks()
        capacity_checks()
        result["checks"].extend(["sitemap dates", "dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
