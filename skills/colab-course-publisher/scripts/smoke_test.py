#!/usr/bin/env python3
"""Smoke test for the colab-course-publisher validator."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
CLI = SKILL_ROOT / "scripts" / "cli.py"


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def build_fixture(root: Path) -> None:
    write(
        root / "courses" / "sample-course" / "course.json",
        json.dumps(
            {
                "id": "sample-course",
                "title": "Sample Course",
                "description": "A small supported course.",
                "estimatedDuration": "30 minutes",
                "coverImage": "cover.png",
                "welcomePath": "welcome.md",
                "modules": ["sample-module"],
            },
            indent=2,
        ),
    )
    write(root / "courses" / "sample-course" / "welcome.md", "# Welcome\n\nStart here.\n")
    write(root / "courses" / "sample-course" / "assets" / "cover.png", b"png")
    write(
        root / "modules" / "sample-module" / "manifest.json",
        json.dumps(
            {
                "id": "sample-module",
                "title": "Sample Module",
                "description": "A module with media and a quiz.",
                "lessons": [
                    {"id": "intro", "title": "Intro", "type": "content", "markdownPath": "intro.md"},
                    {"id": "quiz", "title": "Quiz", "type": "quiz", "quizPath": "quiz.json"},
                ],
            },
            indent=2,
        ),
    )
    write(
        root / "modules" / "sample-module" / "intro.md",
        """# Intro

![Diagram](./assets/diagram.webp)

<video controls playsinline preload="metadata">
  <source src="./assets/intro.mp4" type="video/mp4">
</video>

:::widget readiness-check
title: Readiness check
:::
""",
    )
    write(root / "modules" / "sample-module" / "assets" / "diagram.webp", b"webp")
    write(root / "modules" / "sample-module" / "assets" / "intro.mp4", b"mp4")
    write(
        root / "modules" / "sample-module" / "quiz.json",
        json.dumps(
            {
                "title": "Sample Quiz",
                "type": "quiz",
                "passingScore": 70,
                "questions": [
                    {
                        "id": "q1",
                        "questionNumber": 1,
                        "type": "MULTIPLE_CHOICE",
                        "question": "Which option is correct?",
                        "answers": [
                            {"id": "q1_a", "text": "A", "correct": False},
                            {"id": "q1_b", "text": "B", "correct": True},
                        ],
                    },
                    {
                        "id": "q2",
                        "questionNumber": 2,
                        "type": "MULTIPLE_RESPONSE",
                        "question": "Select all correct options.",
                        "answers": [
                            {"id": "q2_a", "text": "A", "correct": True},
                            {"id": "q2_b", "text": "B", "correct": True},
                            {"id": "q2_c", "text": "C", "correct": False},
                        ],
                    },
                    {
                        "id": "q3",
                        "questionNumber": 3,
                        "type": "MATCHING",
                        "question": "Match the pairs.",
                        "answers": [
                            {"id": "q3_a", "text": "Left A", "matchText": "Right A", "correct": True},
                            {"id": "q3_b", "text": "Left B", "matchText": "Right B", "correct": True},
                        ],
                    },
                ],
            },
            indent=2,
        ),
    )
    write(
        root / "widgets" / "readiness-check.html",
        """<!doctype html>
<html><body><main>Ready?</main><script>
function notify() {
  parent.postMessage({ type: 'widget-ready' }, '*');
  parent.postMessage({ type: 'widget-resize', height: document.body.scrollHeight }, '*');
}
window.addEventListener('load', notify);
</script></body></html>
""",
    )


def assert_valid(target: Path, label: str, *, strict: bool = False) -> dict:
    args = ["validate", str(target), "--json"]
    if strict:
        args.append("--strict")
    result = run_cli(*args)
    if result.returncode != 0:
        raise AssertionError(f"{label} unexpectedly failed (rc={result.returncode}):\n{result.stdout}\n{result.stderr}")
    payload = json.loads(result.stdout)
    if not payload.get("ok"):
        raise AssertionError(f"{label} reported ok=False:\n{result.stdout}")
    return payload


def assert_invalid(target: Path, label: str, expected_substring: str, *, strict: bool = False) -> dict:
    args = ["validate", str(target), "--json"]
    if strict:
        args.append("--strict")
    result = run_cli(*args)
    if result.returncode == 0:
        raise AssertionError(f"{label} unexpectedly passed:\n{result.stdout}")
    payload = json.loads(result.stdout)
    if payload.get("ok"):
        raise AssertionError(f"{label} reported ok=True:\n{result.stdout}")
    messages = [f.get("message", "") for f in payload.get("findings", []) if f.get("severity") in {"error", "warning"}]
    if not any(expected_substring in msg for msg in messages):
        raise AssertionError(f"{label} missing expected message {expected_substring!r}; got: {messages}")
    return payload


def run_regression_checks(base_fixture: Path, work_parent: Path) -> None:
    def clone(name: str) -> Path:
        dest = work_parent / name
        shutil.copytree(base_fixture, dest)
        return dest

    # 1. Markdown fenced/indented/inline code blocks must not trigger false findings
    md_code = clone("md-code")
    write(md_code / "modules" / "sample-module" / "assets" / "my diagram.webp", b"webp")
    write(
        md_code / "modules" / "sample-module" / "intro.md",
        """# Intro

## Code Examples

```python
# python comment
### looks like an H3 jump
<script>alert("demo")</script>
<img src="./assets/fake.png" onclick="boom()">
![Fake](./assets/does-not-exist.png)
:::widget nonexistent-widget
:::
```

~~~markdown
[Broken in tilde fence](./missing-tilde.md)
~~~

````markdown
```html
<div>nested</div>
```
![Fake after inner fence](./still-inside-4-ticks.png)
````

Indented code block example:

    # indented comment
    <script>alert("indented")</script>
    ![Fake indented](./missing-indented.png)
    :::widget missing-indented

Inline code like `<script>`, `![Fake](./missing-inline.png)`, and `:::widget missing-inline-code` is ignored.

- List item continuation still validates real assets:

    ![Diagram](./assets/diagram.webp "List diagram")

![Diagram](./assets/diagram.webp "Architecture diagram")
![Diagram Single](./assets/diagram.webp 'Architecture (v2)')
![Spaced](<./assets/my diagram.webp> "Spaced (v1)")
[Welcome](../../courses/sample-course/welcome.md 'Welcome page')
[Welcome Paren](../../courses/sample-course/welcome.md (Welcome page))
[Spec](https://example.com/path_(1) "External spec")

Use :::widget missing-prose-widget in prose without anchoring to line start.

  :::widget readiness-check
  title: Indented valid widget
  :::
""",
    )
    assert_valid(md_code, "markdown code blocks, titles, and non-anchored :::widget", strict=True)

    # Neighboring invalid markdown cases: missing file with title, real script, real heading jump, real anchored widget
    md_missing_titled = clone("md-missing-titled")
    write(
        md_missing_titled / "modules" / "sample-module" / "intro.md",
        '# Intro\n\n![Missing](./assets/nope.webp "Still missing")\n',
    )
    assert_invalid(md_missing_titled, "missing image with title", "referenced local file not found: ./assets/nope.webp")

    md_real_script = clone("md-real-script")
    write(
        md_real_script / "modules" / "sample-module" / "intro.md",
        "# Intro\n\n<script>alert(1)</script>\n",
    )
    assert_invalid(md_real_script, "real inline script in lesson", "inline <script>", strict=True)

    md_heading_jump = clone("md-heading-jump")
    write(
        md_heading_jump / "modules" / "sample-module" / "intro.md",
        "# Intro\n\n### Skipped H2\n",
    )
    assert_invalid(md_heading_jump, "real heading jump", "heading level jumps from H1 to H3", strict=True)

    md_tab_heading = clone("md-tab-heading")
    write(
        md_tab_heading / "modules" / "sample-module" / "intro.md",
        "#\tIntro\n\n##\tSection\n",
    )
    assert_valid(md_tab_heading, "tab-separated markdown headings", strict=True)

    md_anchored_missing_widget = clone("md-anchored-missing-widget")
    write(
        md_anchored_missing_widget / "modules" / "sample-module" / "intro.md",
        "# Intro\n\n:::widget missing-anchored\ntitle: Missing\n:::\n",
    )
    assert_invalid(md_anchored_missing_widget, "anchored missing widget", "widget file not found: widgets/missing-anchored.html")

    md_unsafe_widget = clone("md-unsafe-widget")
    write(
        md_unsafe_widget / "modules" / "sample-module" / "intro.md",
        "# Intro\n\n:::widget ../escape\n:::\n",
    )
    assert_invalid(md_unsafe_widget, "unsafe anchored widget name", "widget name is not safe")

    # 2. validate_cover() path-traversal containment and neighboring valid paths
    outside_file = work_parent / "outside-secret.png"
    write(outside_file, b"secret")
    for case_name, cover_value in [
        ("cover-rel-traversal", "../../modules/sample-module/assets/diagram.webp"),
        ("cover-assets-traversal", "assets/../../../modules/sample-module/assets/diagram.webp"),
        ("cover-abs-path", str(outside_file)),
        ("cover-encoded-traversal", "%2e%2e/%2e%2e/modules/sample-module/assets/diagram.webp"),
    ]:
        bad_cover = clone(case_name)
        cpath = bad_cover / "courses" / "sample-course" / "course.json"
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        cdata["coverImage"] = cover_value
        write(cpath, json.dumps(cdata, indent=2))
        assert_invalid(bad_cover, case_name, "coverImage must be course-relative")

    symlink_cover = clone("cover-symlink-escape")
    (symlink_cover / "courses" / "sample-course" / "assets" / "escape.png").symlink_to(outside_file)
    cpath = symlink_cover / "courses" / "sample-course" / "course.json"
    cdata = json.loads(cpath.read_text(encoding="utf-8"))
    cdata["coverImage"] = "escape.png"
    write(cpath, json.dumps(cdata, indent=2))
    assert_invalid(symlink_cover, "cover symlink escape", "coverImage must be course-relative")

    dir_cover = clone("cover-dir")
    cpath = dir_cover / "courses" / "sample-course" / "course.json"
    cdata = json.loads(cpath.read_text(encoding="utf-8"))
    cdata["coverImage"] = "assets"
    write(cpath, json.dumps(cdata, indent=2))
    assert_invalid(dir_cover, "cover pointing to directory", "coverImage not found")

    for case_name, cover_value, extra_file in [
        ("cover-valid-assets-prefix", "assets/cover.png", None),
        ("cover-valid-dot-assets", "./assets/cover.png", None),
        ("cover-valid-course-root", "root-cover.png", "root-cover.png"),
    ]:
        ok_cover = clone(case_name)
        if extra_file:
            write(ok_cover / "courses" / "sample-course" / extra_file, b"png")
        cpath = ok_cover / "courses" / "sample-course" / "course.json"
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        cdata["coverImage"] = cover_value
        write(cpath, json.dumps(cdata, indent=2))
        assert_valid(ok_cover, case_name, strict=True)

    # 3. JSON booleans and non-finite numbers in passingScore and minSelections/maxSelections
    for case_name, raw_score, expected_msg in [
        ("quiz-bool-true", "true", "passingScore must be a number from 0 to 100"),
        ("quiz-bool-false", "false", "passingScore must be a number from 0 to 100"),
        ("quiz-nan", "NaN", "non-finite JSON constant"),
        ("quiz-inf", "Infinity", "non-finite JSON constant"),
        ("quiz-neg-inf", "-Infinity", "non-finite JSON constant"),
    ]:
        bad_quiz = clone(case_name)
        qpath = bad_quiz / "modules" / "sample-module" / "quiz.json"
        qtext = qpath.read_text(encoding="utf-8").replace('"passingScore": 70', f'"passingScore": {raw_score}')
        write(qpath, qtext)
        assert_invalid(bad_quiz, case_name, expected_msg)

    for case_name, valid_score in [("quiz-score-zero", 0), ("quiz-score-float", 75.5), ("quiz-score-hundred", 100)]:
        ok_quiz = clone(case_name)
        qpath = ok_quiz / "modules" / "sample-module" / "quiz.json"
        qdata = json.loads(qpath.read_text(encoding="utf-8"))
        qdata["passingScore"] = valid_score
        write(qpath, json.dumps(qdata, indent=2))
        assert_valid(ok_quiz, case_name, strict=True)

    def make_blueprint(name: str, min_raw: str, max_raw: str) -> Path:
        bp = clone(name)
        (bp / "courses" / "sample-course" / "course.json").unlink()
        bp_json = (
            '{\n'
            '  "id": "sample-course",\n'
            '  "title": "Sample Blueprint",\n'
            '  "coverImage": "cover.png",\n'
            '  "welcomePath": "welcome.md",\n'
            '  "coreModules": [{"slotId": "core-1", "moduleId": "sample-module"}],\n'
            '  "electiveGroups": [\n'
            '    {\n'
            '      "groupId": "track",\n'
            '      "title": "Track",\n'
            f'      "minSelections": {min_raw},\n'
            f'      "maxSelections": {max_raw},\n'
            '      "options": [{"slotId": "opt-1", "moduleId": "sample-module"}]\n'
            '    }\n'
            '  ]\n'
            '}\n'
        )
        write(bp / "courses" / "sample-course" / "blueprint.json", bp_json)
        return bp

    for case_name, min_raw, max_raw, expected_msg in [
        ("bp-bool-min", "false", "1", "invalid minSelections/maxSelections"),
        ("bp-bool-max", "0", "true", "invalid minSelections/maxSelections"),
        ("bp-bool-both", "true", "true", "invalid minSelections/maxSelections"),
        ("bp-nan-min", "NaN", "1", "non-finite JSON constant"),
    ]:
        assert_invalid(make_blueprint(case_name, min_raw, max_raw), case_name, expected_msg)

    assert_valid(make_blueprint("bp-valid-ints", "0", "1"), "valid blueprint integer selections", strict=True)


def main() -> int:
    outline_result = run_cli("outline", "--json")
    if outline_result.returncode != 0:
        print(outline_result.stderr or outline_result.stdout)
        return 1
    parsed = json.loads(outline_result.stdout)
    if "recommended_structure" not in parsed:
        print("outline JSON missing recommended_structure")
        return 1

    temp_root = Path(tempfile.mkdtemp(prefix="colab-course-publisher-"))
    bad_root = temp_root.parent / f"{temp_root.name}-bad"
    regression_root = temp_root.parent / f"{temp_root.name}-regressions"
    try:
        build_fixture(temp_root)
        ok_result = run_cli("validate", str(temp_root), "--json")
        if ok_result.returncode != 0:
            print(ok_result.stdout)
            print(ok_result.stderr)
            return 1
        ok_payload = json.loads(ok_result.stdout)
        if not ok_payload.get("ok"):
            print(ok_result.stdout)
            return 1
        course_result = run_cli("validate", str(temp_root / "courses" / "sample-course"), "--json")
        if course_result.returncode != 0:
            print(course_result.stdout)
            print(course_result.stderr)
            return 1
        course_payload = json.loads(course_result.stdout)
        checked = course_payload.get("checked", [])
        if "module:sample-module" not in checked:
            print("single-course validation did not follow referenced module")
            print(course_result.stdout)
            return 1

        shutil.copytree(temp_root, bad_root)
        quiz_path = bad_root / "modules" / "sample-module" / "quiz.json"
        quiz = json.loads(quiz_path.read_text(encoding="utf-8"))
        quiz["questions"][0]["answers"][1]["isCorrect"] = True
        quiz["questions"][0]["answers"][1].pop("correct")
        quiz_path.write_text(json.dumps(quiz, indent=2), encoding="utf-8")
        bad_result = run_cli("validate", str(bad_root / "courses" / "sample-course"), "--json")
        if bad_result.returncode == 0:
            print("bad fixture unexpectedly passed")
            print(bad_result.stdout)
            return 1
        bad_payload = json.loads(bad_result.stdout)
        if bad_payload["summary"]["errors"] < 1:
            print("bad fixture did not report an error")
            print(bad_result.stdout)
            return 1

        regression_root.mkdir(parents=True, exist_ok=True)
        run_regression_checks(temp_root, regression_root)
    except AssertionError as exc:
        print(f"[FAIL] {exc}")
        return 1
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
        shutil.rmtree(bad_root, ignore_errors=True)
        shutil.rmtree(regression_root, ignore_errors=True)

    print("[PASS] fixture publisher validator accepts valid bundles and rejects invalid bundles and regressions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
