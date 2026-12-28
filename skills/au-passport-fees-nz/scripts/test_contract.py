#!/usr/bin/env python3
"""Check the passport fees against a trimmed public table."""
import json
import re
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    fixture(BLOCK, 6, final=cli.URL + "/other")
    fixture(BLOCK, 0, final=cli.URL + "/")
    old = fixture(BLOCK.replace("1 January 2026", "1 January 2025"), 0)
    assert "Confirm fees" in old["meta"]["warning"]
    for key in ("child–16–17", "“Chīld 16‑17”"):
        row, = fixture(BLOCK.replace("&ndash;", "-"), 0, "--document", key)["results"]
        assert row["document"] == "child-16-17" and row["published_total"]["nzd"] == 626
        assert "16-17" in row["fee"]["label"]
    for condition in ("for adults or children, only if eligible", "at least 2 years validity remaining",
                      "or has minor damage", "non-gratis name change-conditions apply"):
        assert condition in BLOCK
        key = "emergency" if "eligible" in condition else "replacement"
        changed = BLOCK.replace(condition, "")
        fixture(changed, 6, "--document", key)
        assert fixture(changed, 0)["meta"]["skipped"][0].startswith(key)
    for hidden in ('<span style="display: none">$137</span>', '<span style="text-decoration:line-through">$137</span>',
                   '<span aria-hidden="true">$137</span>'):
        fixture(BLOCK.replace("$137", hidden), 6, "--document", "document-of-identity")
        assert fixture(BLOCK.replace("$137", hidden), 0)["meta"]["skipped_count"] == 1
    fixture(BLOCK.replace("NZD", "<s>NZD</s>"), 6)
    fixture(BLOCK.replace("<tbody>", '<tbody hidden="hidden">', 1), 6)
    fixture(BLOCK.replace("</html>", '<a rel="nofollow next" href="?page=2">More</a></html>'), 6)
    unknown = BLOCK
    for name in cli.OTHER.values():
        unknown = unknown.replace(name, "Unknown document")
    for changed in ("", unknown, BLOCK[:-10], BLOCK.replace("NZD", "AUD"),
                    BLOCK.replace("1 January 2026", "31 December 2026"), BLOCK + '<a rel="next">Next</a>',
                    BLOCK.replace("<td>", '<td rowspan="2">', 1), BLOCK.replace("</tr>", "</tr><tr/>", 1)):
        fixture(changed, 6)
    for changed, keys in (
        (re.sub(r"<tr>[^\n]*Document of identity[^\n]*</tr>", lambda m: m[0] * 2, BLOCK),
         ["document-of-identity"]),
        (BLOCK.replace("$189", ""), ["adult", "senior"]),
        (BLOCK.replace("$744", "$743"), ["adult"]),
        (BLOCK.replace("$92", "$189"), ["child-16-17", "child-0-15"]),
        (BLOCK.replace("Total Adult", "Total Senior"), ["adult"]),
        (BLOCK.replace("$137", "$1.37"), ["document-of-identity"]),
        (BLOCK.replace("$137", "<s>$137</s>"), ["document-of-identity"]),
        (BLOCK.replace("Overseas processing surcharge", "Fee"), list(cli.GROUPS)),
        (BLOCK[:BLOCK.rindex("<tr>")] + "</tbody></table></html>", ["convention"]),
        (re.sub("<tr>[^\n]*Overseas processing surcharge[^\n]*</tr>", "", BLOCK, count=1), ["adult"]),
    ):
        data = fixture(changed, 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(keys)
        assert meta["total_documents"] == 9 and meta["returned"] == 9 - len(keys)
        assert [x.split(":")[0] for x in meta["skipped"]] == keys
        assert [r["document"] for r in data["results"]] == [
            key for key in (cli.GROUPS | cli.SINGLE | cli.OTHER) if key not in keys]
        assert fixture(changed, 6, "--document", keys[0])["meta"]["partial"]
        assert fixture(changed, 0, "--document", "emergency")["meta"]["partial"]
    for args in (("--invalid",), ("--document", "child"), ("--document", "")):
        fixture(BLOCK, 2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
