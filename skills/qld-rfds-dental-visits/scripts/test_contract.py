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
        empty = fetch.return_value
        for bad in (empty.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>'),
                    empty.replace(cli.INTRO, "<template>" + cli.INTRO + "</template>"),
                    empty.replace("</html>", "<p>Schedule unavailable</p></html>")):
            fetch.return_value = bad
            assert bad != empty and invoke()[0] == 6
        fetch.return_value = page.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')
        assert invoke()[0] == 6
        fetch.return_value = page
        assert invoke("--town", "sámple–town")[0] == 0
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
