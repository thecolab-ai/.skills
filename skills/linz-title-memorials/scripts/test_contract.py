#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("linz_title_memorials_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_field_names_handles_null_data_and_fields() -> None:
    cli = _load_cli()
    assert cli.field_names({"id": 4748, "data": None}) == []
    assert cli.field_names({"id": 4748, "data": {"fields": None}}) == []
    assert cli.field_names({"id": 52006, "data": {"fields": [{"name": "ttl_title_no"}, None, {}]}}) == ["ttl_title_no"]
    summary = cli.summarise_source(cli.SOURCES[1], {"id": 4748, "title": "Set", "data": None})
    assert summary["fields"] == []
    assert summary["feature_count"] is None


def test_get_json_fails_closed_on_non_dict_and_uses_allowed_hosts() -> None:
    cli = _load_cli()
    with mock.patch.object(cli.nzfetch, "fetch_json", return_value={"id": 4748}) as mocked:
        assert cli.get_json("sets/4748/") == {"id": 4748}
    assert "data.linz.govt.nz" in mocked.call_args.kwargs.get("allowed_hosts", ())

    with mock.patch.object(cli.nzfetch, "fetch_json", return_value=["unexpected"]):
        try:
            cli.get_json("sets/4748/")
        except cli.CliError as exc:
            assert exc.code == 6, f"expected schema error exit 6, got {exc.code}"
        else:
            raise AssertionError("get_json failed open on non-dict response")


def test_smoke_tags_live_and_does_not_skip_bare_http() -> None:
    smoke_src = (Path(__file__).resolve().parent / "smoke_test.py").read_text(encoding="utf-8")
    assert '"http"' not in smoke_src and "'http'" not in smoke_src, (
        "smoke_test.py must not skip on bare substring 'http'"
    )
    assert "[PASS] live" in smoke_src or "f\"[PASS] {kind}" in smoke_src, (
        "smoke_test.py must emit live assertion tag"
    )


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_field_names_handles_null_data_and_fields()
    test_get_json_fails_closed_on_non_dict_and_uses_allowed_hosts()
    test_smoke_tags_live_and_does_not_skip_bare_http()
    print("[PASS] contract linz-title-memorials null data handling and smoke tagging")
    raise SystemExit(0)
