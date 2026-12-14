#!/usr/bin/env python3
"""Deterministic repository contract test for pptx."""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

IMPORT_TO_PACKAGE = {
    "PIL": "pillow",
    "defusedxml": "defusedxml",
    "lxml": "lxml",
}


def _third_party_imports(scripts_dir: Path) -> set[str]:
    stdlib = sys.stdlib_module_names
    local_modules = {
        "office",
        "validators",
        "helpers",
        "contract_test",
        "soffice",
        "merge_runs",
        "simplify_redlines",
        "base",
        "docx",
        "pptx",
        "redlining",
    }
    found: set[str] = set()
    for py_file in sorted(scripts_dir.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in stdlib and top not in local_modules:
                        found.add(top)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in stdlib and top not in local_modules:
                    found.add(top)
    return found


def run_regression_tests() -> None:
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    smoke_path = SKILL_DIR / "scripts" / "smoke_test.py"
    req_path = SKILL_DIR / "requirements.txt"
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")

    # 1. requirements.txt exists and declares every third-party import used under scripts/
    assert req_path.is_file(), "skills/pptx/requirements.txt must exist"
    declared = {
        re.split(r"[<>=!~;\s\[]", line.strip(), maxsplit=1)[0].lower()
        for line in req_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    imported = _third_party_imports(SKILL_DIR / "scripts")
    assert imported == {"PIL", "defusedxml", "lxml"}, f"unexpected imports: {imported}"
    for imp in imported:
        pkg = IMPORT_TO_PACKAGE[imp]
        assert pkg in declared, f"{pkg} missing from requirements.txt ({declared})"

    # 2. SKILL.md documents scripts/cli.py and Python helper dependencies
    assert "scripts/cli.py" in skill_md, "SKILL.md must document scripts/cli.py"
    for dep in ("defusedxml", "lxml", "Pillow"):
        assert dep in skill_md, f"SKILL.md must list dependency {dep}"

    # 3. Entry scripts are executable (0755)
    for script in (cli_path, smoke_path):
        assert os.access(script, os.X_OK), f"{script.name} must be executable"

    # 4. cli.py supports summary, skill, editing, pptxgenjs (plain + --json) and rejects invalid sections
    for section in ("summary", "skill", "editing", "pptxgenjs"):
        res = subprocess.run(
            [sys.executable, str(cli_path), section, "--json"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 0, (section, res.stderr)
        payload = json.loads(res.stdout)
        if section == "summary":
            assert payload["name"] == "pptx" and payload["guides"] == ["skill", "editing", "pptxgenjs"]
        else:
            assert payload["section"] == section and len(payload["content"]) > 50

    bad = subprocess.run(
        [sys.executable, str(cli_path), "nonexistent"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert bad.returncode == 2 and "Traceback" not in bad.stderr

    # Verify allow_nan=False is enforced in cli.py
    cli_source = cli_path.read_text(encoding="utf-8")
    assert "allow_nan=False" in cli_source, "cli.py must pass allow_nan=False to json.dumps"

    # 5. Optional unpack -> pack round-trip when defusedxml is installed
    if importlib.util.find_spec("defusedxml") is not None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_pptx = tmp_path / "sample.pptx"
            unpacked = tmp_path / "unpacked"
            repacked = tmp_path / "repacked.pptx"
            with zipfile.ZipFile(sample_pptx, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(
                    "[Content_Types].xml",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                    '<Default Extension="xml" ContentType="application/xml"/>'
                    "</Types>",
                )
                zf.writestr(
                    "ppt/slides/slide1.xml",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
                    ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                    "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Hello \u201cPPTX\u201d</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>"
                    "</p:sld>",
                )
            unpack_res = subprocess.run(
                [sys.executable, str(SKILL_DIR / "scripts/office/unpack.py"), str(sample_pptx), str(unpacked)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert unpack_res.returncode == 0, unpack_res.stderr
            slide_xml = (unpacked / "ppt/slides/slide1.xml").read_text(encoding="utf-8")
            assert "&#x201C;PPTX&#x201D;" in slide_xml, slide_xml

            pack_res = subprocess.run(
                [
                    sys.executable,
                    str(SKILL_DIR / "scripts/office/pack.py"),
                    str(unpacked),
                    str(repacked),
                    "--validate",
                    "false",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert pack_res.returncode == 0 and repacked.is_file(), pack_res.stderr
            with zipfile.ZipFile(repacked, "r") as zf:
                assert "ppt/slides/slide1.xml" in zf.namelist()

            bad_ext = subprocess.run(
                [sys.executable, str(SKILL_DIR / "scripts/office/unpack.py"), str(tmp_path / "bad.txt"), str(unpacked)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert bad_ext.returncode != 0

    print("[PASS] pptx contract regression tests (5 checks)")


if __name__ == "__main__":
    run_regression_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
