import os
import re
import subprocess
import tempfile
import unittest

from sdd.sandbox import isolation
from tests.helpers import EXAMPLE, ROOT


class Walkthrough(unittest.TestCase):
    """The README commands work, in order, from an empty folder."""

    def setUp(self):
        text = (ROOT / "README.md").read_text()
        part = text.split("## From an empty folder to jobs")[1].split("\n## ")
        # The spec inside the walkthrough has ## headings of its own.
        whole = "\n## ".join(part).split("\n## After the work")[0]
        self.blocks = re.findall(r"^```bash\n(.*?)^```$", whole, re.M | re.S)

    def test_every_command_works(self):
        script = "set -e\n" + "".join(self.blocks)
        self.assertIn("sdd preflight loans", script)
        if not isolation():
            script = script.replace("sdd preflight loans", "sdd preflight loans --weak")
        env = {**os.environ, "PATH": f"{ROOT / 'bin'}:{os.environ['PATH']}"}
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run(
                ["bash", "-c", script],
                cwd=empty,
                env=env,
                capture_output=True,
                text=True,
            )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for expected in ("size small", "0 errors", "2 jobs", "borrow: ready"):
            self.assertIn(expected, done.stdout)

    def test_the_spec_is_the_example(self):
        self.assertIn((EXAMPLE / "specs/loans.md").read_text(), "".join(self.blocks))
