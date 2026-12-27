import re
import unittest
from pathlib import Path

from app.version import VERSION


class VersionTests(unittest.TestCase):
    def test_macos_and_backend_versions_match(self):
        root = Path(__file__).resolve().parents[2]
        settings = (root / "macos/Sources/OmniDevMac/Support/AppSettings.swift").read_text(encoding="utf-8")
        match = re.search(r'static let version = "([^"]+)"', settings)
        self.assertIsNotNone(match)
        self.assertEqual(VERSION, match.group(1))


if __name__ == "__main__":
    unittest.main()
