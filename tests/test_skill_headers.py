"""A quote inside a quoted description ends it early, and strict YAML readers then cannot load the skill."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SkillHeaders(unittest.TestCase):
    def test_quoted_values_have_no_loose_quotes(self):
        for path in sorted(ROOT.glob("skills/*/SKILL.md")):
            header = path.read_text(encoding="utf-8").split("---")[1]
            for line in header.splitlines():
                value = line.partition(": ")[2].strip()
                if value.startswith('"'):
                    with self.subTest(skill=path.parent.name, line=line[:40]):
                        self.assertRegex(value, r'^"(?:[^"\\]|\\.)*"$')
                elif value.startswith("'"):
                    with self.subTest(skill=path.parent.name, line=line[:40]):
                        self.assertRegex(value, r"^'(?:[^']|'')*'$")


if __name__ == "__main__":
    unittest.main()
