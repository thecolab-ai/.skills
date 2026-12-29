#!/usr/bin/env python3
"""Check possession tables, context and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def table(index, records):
    head = "".join(f"<th>{cell}</th>" for cell in cli.HEADERS[index])
    rows = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in records)
    return f"<p>Scope 15</p><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    fish = [sample["personal"], sample["regional"]] + [[f"fish {i}", "1", "No", "n/a"] for i in range(15)]
    fish.append([cli.OTHER, "5", "&nbsp;", ""])
    extra = [sample["exempt"], sample["volume"]] + [[f"extra {i}", "1", "n/a"] for i in range(7)]
    bodies = [table(0, fish), table(1, extra), "<p>Example vessel group</p>" * 3,
              "<p>Protected</p>" + "<li>Sample</li>" * 4 + "<p>Release</p>", "<p>Swim bladder note</p>" * 6]
    source = (f'<meta name="dcterms.modified" content="{sample["modified"]}"><h1>Possession limits for fish</h1>'
              '<p>Sample general 15 fish outside permanent place of residence</p>')
    for title, body in zip(cli.SECTIONS, bodies):
        source += f'<h3 class="card-header mt-0" id="heading">{title}</h3><div class="card-body">{body}</div>'
    source += "</html>"
    with patch.object(cli, "fetch_page") as fetch:
        assert run(" ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = source
        code, data = run("Sample")
        assert not code and data["meta"]["total"] == 27 and data["meta"]["returned"] == 4
        assert data["meta"]["latest_data"] == sample["modified"] and "Release" in data["meta"]["protected_species"]
        first, second, third, fourth = data["results"]
        assert first["at_risk_vessel_flag"] == "Yes" and not first["general_limit_exempt"]
        assert second["at_risk_vessel_flag"] == "No" and "Vessel limit" in second["special_controls"]
        assert third["general_limit_exempt"] and third["at_risk_vessel_flag"] is None
        assert fourth["personal_possession_limit"] == "10 litres (in shell)"
        assert run("unlisted")[0] == 2
        fetch.return_value = source.replace("fish 0", "Moses perch or Russell’s snapper")
        code, result = run("Russell's   snapper")
        assert code == 0 and result["results"][0]["species"].endswith("Russell’s snapper")
        for changed in ("10 L (in shell)", "", "unknown"):
            fetch.return_value = source.replace("10 litres (in shell)", changed)
            code, partial = run("reef")
            assert code == 0 and "Sample shellfish" in str(partial["warnings"])
            assert run("shellfish")[0] == 6
        fetch.return_value = source.replace("Vessel rule applies.", "")
        assert run("reef")[0] == 6 and run("estuary")[0] == 0
        for bad in ("", source[:-10], source.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                    source.replace("2026", "2099"), source.replace("At risk", "Title"),
                    source.replace("<tr>", '<tr rowspan="2">', 1), source.replace("fish 11", "fish 10"),
                    source.replace("Vessel rule applies.", ""), source.replace("<li>Sample</li>", "", 1),
                    source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run("reef")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("Golden snapper")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("reef")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("reef")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture limits, groups and failures")
    code, data = run("Golden snapper")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and data["meta"]["at_risk_vessels"]
    print("[PASS] live NT limit rows", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
