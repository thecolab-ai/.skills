#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import os
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def check_only_auckland_needs_credentials() -> None:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("AKL_API_")}
    with mock.patch.dict(os.environ, clean, clear=True), \
            mock.patch.object(cli, "fetch_board", side_effect=lambda code, *_args: {"airport": code}):
        gated = [code for code in cli.AIRPORTS if cli._try_fetch_board(code, "arrivals")[0] is None]
    assert gated == ["AKL"], f"airports that need credentials: {gated}"
    text = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    assert 'thecolab.health: "healthy"' in text, "three of four airports are keyless, so the skill is not gated"
    source_step = next(line for line in text.splitlines() if "Mention the source type" in line)
    public, auckland = source_step.split(";")[:2]
    assert "public" in public and "AKL" not in public, "the Auckland board was called public"
    assert "AKL" in auckland and "credentials you supply" in auckland, "the workflow must say Auckland needs credentials"
    assert "Auckland's scheduled board needs" in text.split("license:")[0], "the description must name the one gated airport"


if __name__ == "__main__":
    status = run_contract_test(Path(__file__).resolve().parents[1])
    if status == 0:
        check_only_auckland_needs_credentials()
        print("[PASS] contract only the Auckland scheduled board needs credentials")
    raise SystemExit(status)
