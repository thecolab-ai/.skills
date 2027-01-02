#!/usr/bin/env python3
"""One live question, reported in the form the smoke runner reads."""
from __future__ import annotations

import base


def probe(cli, argv, check):
    """Print [PASS], [SKIP] for an outage or a block, or [FAIL]; return the exit code."""
    answer = base.run(argv, cli.build, cli.SOURCE)
    if "error" in answer:
        outage = answer["error"]["code"] in (4, 5)
        print("[SKIP]" if outage else "[FAIL]", "live", " ".join(argv), "|", answer["error"]["message"])
        return 0 if outage else 1
    try:
        check(answer)
    except (AssertionError, LookupError, TypeError) as exc:
        print("[FAIL] live", " ".join(argv), "|", type(exc).__name__, exc)
        return 1
    print("[PASS] live", " ".join(argv), "|", len(answer["results"]), "records returned")
    return 0
