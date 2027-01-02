import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts" / "install_pack.py"


class InstallPackTests(unittest.TestCase):
    def run_installer(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(INSTALLER), *args],
            cwd=ROOT,
            text=True,
            capture_output=True,
            # Country packs copy hundreds of skill folders.
            timeout=60 if args[0].endswith("-public-data") else 15,
            check=False,
        )

    def test_force_replaces_the_selected_skill_directory_without_stale_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "installed"
            first = self.run_installer("artifact-tools", "--target", str(target))
            self.assertEqual(first.returncode, 0, first.stderr)
            stale = target / "pptx" / "stale.txt"
            stale.write_text("stale", encoding="utf-8")

            refused = self.run_installer("artifact-tools", "--target", str(target))
            self.assertNotEqual(refused.returncode, 0)
            self.assertTrue(stale.exists())

            replaced = self.run_installer("artifact-tools", "--target", str(target), "--force")
            self.assertEqual(replaced.returncode, 0, replaced.stderr)
            self.assertFalse(stale.exists())
            self.assertTrue((target / "pptx" / "SKILL.md").is_file())

    def test_shared_modules_are_copied_only_where_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "installed"
            completed = self.run_installer("nz-public-data", "--target", str(target))
            self.assertEqual(completed.returncode, 0, completed.stderr)
            # A plain import, a dynamic import, and an import made by a helper module.
            for skill in ("stats-nz", "safetravel-nz", "nz-tides-surf"):
                self.assertEqual(
                    (target / skill / "scripts" / "nzfetch.py").read_bytes(),
                    (ROOT / "lib" / "nzfetch.py").read_bytes(),
                    skill,
                )
        with tempfile.TemporaryDirectory() as tmp:
            completed = self.run_installer("artifact-tools", "--target", tmp)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(list(Path(tmp).rglob("nzfetch.py")), [])

    def test_dangling_symlink_destination_is_refused_before_any_change(self) -> None:
        """Regression: a dangling link passed --dry-run, then the real install failed partway."""
        skills = json.loads((ROOT / "packs" / "artifact-tools.json").read_text(encoding="utf-8"))["skills"]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "installed"
            target.mkdir()
            first = target / skills[0]
            first.mkdir()
            (first / "kept.txt").write_text("kept", encoding="utf-8")
            (target / skills[-1]).symlink_to(Path(tmp) / "missing")
            for extra in (("--dry-run",), ("--force",)):
                with self.subTest(extra=extra):
                    completed = self.run_installer("artifact-tools", "--target", str(target), "--force", *extra)
                    self.assertEqual(completed.returncode, 2, completed.stdout)
                    self.assertIn("symbolic-link destination", completed.stderr)
                    self.assertTrue((first / "kept.txt").is_file())
                    self.assertTrue((target / skills[-1]).is_symlink())

    def test_dry_run_does_not_create_the_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "preview"
            completed = self.run_installer("artifact-tools", "--target", str(target), "--dry-run")
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertFalse(target.exists())

    def test_repository_skills_tree_is_never_an_install_target(self) -> None:
        completed = self.run_installer(
            "artifact-tools",
            "--target",
            str(ROOT / "skills"),
            "--force",
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("inside the source repository", completed.stderr)

    def test_repository_root_is_never_an_install_target(self) -> None:
        completed = self.run_installer(
            "artifact-tools",
            "--target",
            str(ROOT),
            "--force",
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("inside the source repository", completed.stderr)

    def test_pack_name_cannot_traverse_outside_manifest_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            completed = self.run_installer("../skills", "--target", tmp)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("invalid choice", completed.stderr)

    def test_installed_skill_clis_run_from_the_installed_folder(self) -> None:
        """Every installed CLI must start with nothing but its own folder."""

        with tempfile.TemporaryDirectory() as tmp:
            temporary_root = Path(tmp)
            target = temporary_root / "installed"
            installed_skills = []
            for manifest_path in sorted((ROOT / "packs").glob("*.json")):
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                # A cross-country skill is installed by both manifests.
                pack_target = target / manifest["name"]
                installed = self.run_installer(
                    manifest["name"], "--target", str(pack_target)
                )
                self.assertEqual(installed.returncode, 0, installed.stderr)
                self.assertCountEqual([path.name for path in pack_target.iterdir()], manifest["skills"])
                installed_skills.extend(pack_target / name for name in manifest["skills"])
            self.assertEqual([path.name for path in temporary_root.iterdir()], ["installed"])

            environment = os.environ.copy()
            environment.pop("PYTHONPATH", None)
            failures = []
            for skill in installed_skills:
                cli = skill / "scripts" / "cli.py"
                completed = subprocess.run(
                    [sys.executable, str(cli), "--help"],
                    cwd=temporary_root,
                    env=environment,
                    text=True,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                if completed.returncode != 0:
                    diagnostic = (completed.stderr or completed.stdout).strip().splitlines()
                    failures.append(f"{skill}: {diagnostic[-1] if diagnostic else 'no diagnostic'}")

            self.assertEqual(
                failures,
                [],
                "installed skill CLIs did not start from the installed folder:\n"
                + "\n".join(failures),
            )


if __name__ == "__main__":
    unittest.main()
