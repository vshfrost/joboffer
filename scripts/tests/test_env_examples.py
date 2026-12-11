import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "check-env-examples.py"


class EnvExamples(unittest.TestCase):
    def check_example(self, path, content):
        with tempfile.TemporaryDirectory() as directory:
            example = Path(directory) / path
            example.parent.mkdir(parents=True)
            example.write_text(content)
            return subprocess.run(
                [sys.executable, CHECK], cwd=directory, capture_output=True, text=True
            )

    def test_allowed_placeholders_and_empty_values(self):
        for value in ("", "change-me", "change-me-at-least-32-characters-long", "e2e-test-only"):
            with self.subTest(value=value):
                result = self.check_example("infra/.env.prod.example", f"APP_SECRET={value}\n")
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_literal_in_nested_documentation(self):
        result = self.check_example("docs/setup/guide.md", "Run `export APP_API_KEY='fixture only'`.\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/setup/guide.md:1", result.stderr)
        self.assertNotIn("fixture only", result.stderr)

    def test_literal_in_commented_dotfile_example(self):
        result = self.check_example("infra/.env.example", "# APP_TOKEN=change-me-extra\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("APP_TOKEN", result.stderr)


if __name__ == "__main__":
    unittest.main()
