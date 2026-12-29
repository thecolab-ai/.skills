#!/usr/bin/env python3
"""Offline repository and State Library Victoria contracts."""
import contextlib
import io
import json
import sys
from pathlib import Path

from unittest.mock import patch

import cli
import smoke_test
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def section_checks():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = "".join(json.loads(path.read_text()))
    with patch.object(cli, "fetch_text") as fetch:
        title = "‘Cāfé’–and bookshop opening hours"
        fetch.return_value = page.replace("Cafe and bookshop opening hours", title).replace("9am to", "9am<br>to")
        code, doc = run()
        assert not code and doc["results"][2] == dict(section=title, lines=["9am to 3pm"])
        with patch.object(smoke_test, "fixtures"), contextlib.redirect_stdout(io.StringIO()):
            assert smoke_test.main() == 0
        fetch.return_value = page.replace("Example closure", "&nbsp;</li><li>Second closure")
        code, doc = run()
        assert not code and doc["results"][1]["lines"] == ["Second closure"]
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert "Temporary space closures" in doc["meta"]["skipped"][0]
        fetch.return_value = page.replace("<p>9am to 3pm</p>", "")
        code, doc = run()
        assert not code and doc["meta"]["total_sections"] == 4
        assert "Cafe and bookshop" in doc["meta"]["skipped"][0]
        fetch.return_value = page.replace("10am to 6pm", "", 1).replace(
            "holiday.</p>", "holiday.</p><p>Hall open 10am to 4pm.</p>")
        assert run()[0] == 6
        for opening in ("Open daily</p><p>10am to 6pm", "Open 10 am – 6 pm daily",
                        "10am</p><p>to 6pm", "Open from 10am until 6pm"):
            fetch.return_value = page.replace("10am to 6pm", opening, 1)
            assert run()[0] == 0, opening
        for bad in ("Queen’s Hall is open daily 10am to 4pm", "10am and 6pm events",
                    "Open 29am to 6pm", "10am to 5:99pm"):
            fetch.return_value = page.replace("10am to 6pm", bad, 1)
            assert run()[0] == 6, bad


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    section_checks()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
