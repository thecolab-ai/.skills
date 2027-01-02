import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_smoke_tests as runner


class ChangedSkillsTests(unittest.TestCase):
    def test_only_discovery_metadata_is_exempt(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, "REPO_ROOT", Path(tmp)):
            def git(*args):
                subprocess.run(["git", "-c", "user.email=test@example.org", "-c", "user.name=test",
                                *args], cwd=tmp, check=True, capture_output=True)

            git("init")
            old = ('---\ndescription: read\nmetadata:\n  thecolab.pack: "nz-public-data"\n'
                   '  thecolab.category: retail\n  thecolab.auth: none\n---\n  thecolab.place: body\n')
            labels = old.replace("nz-", "au-").replace(
                "retail", "shopping-and-food\n  thecolab.country: au\n  thecolab.region: qld\n  thecolab.place: cairns"
            )
            changed = {"labels": labels, "global": labels.replace("au-public", "global-public"),
                       "code": labels, "trust": labels.replace("public-data", "commercial-web"),
                       "access": labels.replace("none", "mixed"), "instructions": labels.replace("body", "other"),
                       "trigger": labels.replace("read", "write"), "new": labels}
            for name in changed:
                if name != "new":
                    folder = Path(tmp, "skills", name)
                    folder.mkdir(parents=True)
                    (folder / "SKILL.md").write_text(old)
            git("add", ".")
            git("commit", "-m", "base")
            for name, content in changed.items():
                folder = Path(tmp, "skills", name)
                folder.mkdir(exist_ok=True)
                (folder / "SKILL.md").write_text(content)
            Path(tmp, "skills/code/cli.py").touch()
            git("add", ".")
            git("commit", "-m", "head")
            self.assertEqual(runner.changed_skills("HEAD^"), sorted(changed.keys() - {"labels", "global"}))
