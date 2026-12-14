#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("gwrc_hilltop_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cmd_latest_handles_aware_and_naive_timestamps() -> None:
    cli = _load_cli()
    meas_xml = ET.fromstring(
        "<HilltopServer><DataSource Name='Flow'><Measurement Name='Flow'>"
        "<RequestAs>Flow</RequestAs><Units>m3/s</Units>"
        "<From>2026-01-01T00:00:00</From><To>2026-07-22T12:00:00</To>"
        "</Measurement></DataSource></HilltopServer>"
    )
    for ts in ("2026-07-22T12:00:00+12:00", "2026-07-22T00:00:00Z", "2026-07-22T12:00:00"):
        data_xml = ET.fromstring(
            f"<Hilltop><Measurement SiteName='Hutt River at Taita Gorge'>"
            f"<DataSource Name='Flow'><ItemInfo><ItemName>Flow</ItemName><Units>m3/s</Units></ItemInfo></DataSource>"
            f"<Data><E><T>{ts}</T><I1>12.5</I1></E></Data></Measurement></Hilltop>"
        )
        args = SimpleNamespace(
            base_url=cli.DEFAULT_BASE,
            site="Hutt River at Taita Gorge",
            measurement="Flow",
            exact_request_as=False,
            window_hours=72,
            json=True,
        )
        buf = io.StringIO()
        with mock.patch.object(cli, "fetch_root", side_effect=[meas_xml, data_xml]), contextlib.redirect_stdout(buf):
            cli.cmd_latest(args)
        payload = json.loads(buf.getvalue())
        assert payload["latest_time"] == ts
        assert payload["latest_value"] == 12.5
        assert isinstance(payload["age_hours"], float), f"age_hours not computed for {ts}: {payload}"


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_cmd_latest_handles_aware_and_naive_timestamps()
    print("[PASS] contract gwrc-hilltop-nz timezone-aware latest timestamps")
    raise SystemExit(0)
