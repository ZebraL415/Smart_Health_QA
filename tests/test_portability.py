from __future__ import annotations

import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class PortabilityTest(unittest.TestCase):
    def test_cross_platform_launchers_exist(self) -> None:
        for path in (
            PROJECT_ROOT / "scripts" / "setup_mac.sh",
            PROJECT_ROOT / "scripts" / "run_mac.command",
            PROJECT_ROOT / "scripts" / "setup_windows.bat",
            PROJECT_ROOT / "scripts" / "run_windows.bat",
        ):
            self.assertTrue(path.is_file(), path)

    def test_source_code_has_no_personal_absolute_path(self) -> None:
        patterns = [re.compile(r"/Users/[^/]+"), re.compile(r"[A-Za-z]:\\Users\\")]
        checked = [PROJECT_ROOT / "app.py", *sorted((PROJECT_ROOT / "src").rglob("*.py"))]
        for path in checked:
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                self.assertIsNone(pattern.search(text), f"{path} 包含个人绝对路径")

    def test_frontend_has_no_external_runtime_dependency(self) -> None:
        for path in (PROJECT_ROOT / "web" / "index.html", PROJECT_ROOT / "web" / "app.js", PROJECT_ROOT / "web" / "styles.css"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("https://", text)
            self.assertNotIn("http://", text)

    def test_scope_topics_are_keyboard_accessible_shortcuts(self) -> None:
        html = (PROJECT_ROOT / "web" / "index.html").read_text(encoding="utf-8")
        javascript = (PROJECT_ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertEqual(html.count('data-preset-question="'), 6)
        self.assertIn("startPresetConversation", javascript)
        self.assertIn("await createConversation()", javascript)
        self.assertIn("await submitQuery(query)", javascript)

    def test_clarification_choices_are_interactive(self) -> None:
        javascript = (PROJECT_ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (PROJECT_ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        self.assertIn('data.status === "needs_clarification"', javascript)
        self.assertIn("clarification.options", javascript)
        self.assertIn("submitQuery(option.query)", javascript)
        self.assertIn(".clarification-choice", styles)


if __name__ == "__main__":
    unittest.main()
