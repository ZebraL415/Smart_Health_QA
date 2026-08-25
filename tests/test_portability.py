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


if __name__ == "__main__":
    unittest.main()
