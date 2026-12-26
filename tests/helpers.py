"""Small repositories for the tests, built from the lending example."""

import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sdd.cli import main
from sdd.spec import load

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "library"


def git(root, *args):
    who = [
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
    ]
    return subprocess.run(
        ["git", "-C", str(root), *who, *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class Repo(unittest.TestCase):
    """self.root is a fresh git repository that holds the example."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "library"
        shutil.copytree(
            EXAMPLE,
            self.root,
            ignore=shutil.ignore_patterns("__pycache__", "*.approval.json"),
        )
        self.path = self.root / "specs" / "loans.md"
        git(self.root, "init", "-q", "-b", "main")
        self.commit("start")

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", message)

    def spec(self):
        return load(self.path)

    def swap(self, path, old, new):
        path = self.root / path
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new))

    def run_sdd(self, *args):
        """(exit code, parsed JSON)"""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main([*args, "--json", "--root", str(self.root)])
        return code, json.loads(out.getvalue())

    def files(self):
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts
        }
