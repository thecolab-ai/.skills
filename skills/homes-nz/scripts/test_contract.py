#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("homes_nz_contract_cli", Path(__file__).with_name("cli.py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_nearby_excludes_unknown_distance() -> None:
    cli = _load_cli()
    origin_card = {
        "property_id": "src-1",
        "property_details": {"display_address": "Origin"},
        "point": {"lat": -36.85, "long": 174.76},
    }
    near_card = {
        "property_id": "near-1",
        "property_details": {"display_address": "Near"},
        "point": {"lat": -36.8502, "long": 174.76},  # ~22 m
    }
    far_card = {
        "property_id": "far-1",
        "property_details": {"display_address": "Corner"},
        "point": {"lat": -36.8509, "long": 174.7611},  # ~140 m
    }
    unknown_card = {
        "property_id": "unknown-card-1",
        "property_details": {"display_address": "No Coordinates"},
    }
    near_map_item = {
        "id": "near-map-1",
        "property_details": {"address": "Near Map Item"},
        "point": {"lat": -36.8503, "long": 174.76},  # ~33 m
    }
    unknown_map_item = {
        "id": "unknown-map-1",
        "property_details": {"address": "Unknown Map Item"},
    }

    with patch.object(cli, "get_cards", return_value={"src-1": origin_card}), patch.object(
        cli,
        "request_json",
        return_value={"cards": [near_card, far_card, unknown_card], "map_items": [near_map_item, unknown_map_item]},
    ):
        res = cli.nearby(SimpleNamespace(property_id="src-1", radius=100, limit=10))

    ids = [c["property_id"] for c in res["comparables"]]
    assert ids == ["near-1", "near-map-1"], (
        f"expected only comparables with known distance <= 100m, got {res['comparables']}"
    )
    assert all(c.get("distance_m") is not None and c["distance_m"] <= 100 for c in res["comparables"])


if __name__ == "__main__":
    test_nearby_excludes_unknown_distance()
    raise SystemExit(run_contract_test(SKILL_DIR))
