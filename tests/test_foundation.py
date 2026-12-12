"""Small integration smoke test plus verifier failure-path checks."""

from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import studioflow_ai
from scripts.verify_environment import check_tool


ROOT = Path(__file__).resolve().parents[1]


class FoundationSmokeTest(unittest.TestCase):
    def test_package_and_environment(self) -> None:
        self.assertEqual(
            Path(studioflow_ai.__file__).resolve().parent, ROOT / "studioflow_ai"
        )
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "verify_environment.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=70,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("6/6 checks passed.", result.stdout)

    @patch("scripts.verify_environment.shutil.which", return_value=None)
    def test_missing_tool_fails(self, _which) -> None:
        result = check_tool("Node.js", "node", "--version", required_major=22)
        self.assertFalse(result.ok)
        self.assertIn("not found on PATH", result.detail)

    @patch("scripts.verify_environment.shutil.which", return_value="/example/node")
    @patch("scripts.verify_environment.subprocess.run")
    def test_old_node_version_fails(self, run, _which) -> None:
        run.return_value = subprocess.CompletedProcess(
            args=["/example/node", "--version"],
            returncode=0,
            stdout="v16.20.2\n",
            stderr="",
        )
        result = check_tool("Node.js", "node", "--version", required_major=22)
        self.assertFalse(result.ok)
        self.assertIn("requires Node.js 22.x", result.detail)

    @patch("scripts.verify_environment.shutil.which", return_value="/example/node")
    @patch("scripts.verify_environment.subprocess.run")
    def test_tool_timeout_fails(self, run, _which) -> None:
        run.side_effect = subprocess.TimeoutExpired(cmd="node", timeout=10)
        result = check_tool("Node.js", "node", "--version", required_major=22)
        self.assertFalse(result.ok)
        self.assertIn("could not run", result.detail)


if __name__ == "__main__":
    unittest.main()
