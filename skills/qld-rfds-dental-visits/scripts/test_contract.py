#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import assert_empty_text, run_contract_test  # noqa: E402

if __name__ == "__main__":
    check_fixture()
    from smoke_test import FIXTURES, invoke, patch, cli
    import re
    page = (FIXTURES / "visits.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        fetch.return_value = re.sub(r"(<ul[^>]*>).*?(</ul>)", r"\1\2", page, count=1, flags=re.S)
        code, data = invoke()
        assert code == 0 and data["results"] and all(row["year"] for row in data["results"])
        fetch.return_value = re.sub(r"(<ul[^>]*>).*?(</ul>)", r"\1\2", page, flags=re.S)
        code, data = invoke()
        assert code == 0 and data["results"] == []
        assert_empty_text(cli.main, [], "No visits listed")
        fetch.return_value = page
        assert invoke("--town", "sámple–town")[0] == 0
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
