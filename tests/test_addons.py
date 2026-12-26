import re
import subprocess
import sys
import unittest

from tests.helpers import ROOT


class Addons(unittest.TestCase):
    def test_SDD_44_each_command_they_name_exists(self):
        for name in ("addons/claude/SKILL.md", "addons/codex/AGENTS.md"):
            text = (ROOT / name).read_text()
            commands = set(re.findall(r"`sdd ([a-z]+)", text))
            self.assertGreaterEqual(len(commands), 6)
            for c in commands:
                p = subprocess.run(
                    [sys.executable, "-m", "sdd", c, "--help"],
                    cwd=ROOT,
                    capture_output=True,
                )
                self.assertEqual(p.returncode, 0, c)
            self.assertLess(len(text.split()), 300)
