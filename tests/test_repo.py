import importlib.util
import re
import subprocess
import unittest

from sdd.check import check
from sdd.jobs import foreman
from sdd.spec import load
from tests.helpers import EXAMPLE, ROOT

LONG_DASHES = f"[{chr(8211)}{chr(8212)}]"


def fit():
    spec = importlib.util.spec_from_file_location(
        "foreman_fit", ROOT / "bench" / "foreman_fit.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Repository(unittest.TestCase):
    def test_no_private_details_and_no_long_dashes(self):
        listed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
            capture_output=True,
            text=True,
        )
        for path in (ROOT / name for name in listed.stdout.splitlines()):
            if not path.is_file():
                continue
            text = path.read_text(errors="replace")
            with self.subTest(path.name):
                self.assertIsNone(re.search(LONG_DASHES, text))
                mail = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
                self.assertEqual(
                    [m for m in mail if not re.search(r"@[\w.-]*(example|invalid)", m)],
                    [],
                )
                self.assertIsNone(re.search(r"/(Users|home)/[a-z]\w+/\w", text))
                self.assertIsNone(re.search(r"\b(192\.168|10\.\d+)\.\d+\.\d+\b", text))


class ForemanFit(unittest.TestCase):
    def test_our_own_jobs_fit(self):
        for path in (ROOT / "specs/sdd.md", EXAMPLE / "specs/loans.md"):
            self.assertEqual(
                {k: v for k, v in fit().faults(foreman(load(path))).items() if v}, {}
            )

    def test_the_integration_document_is_a_sound_spec(self):
        spec = load(ROOT / "docs/foreman-integration.md")
        self.assertEqual(check([spec]), [])
        self.assertEqual(
            {k: v for k, v in fit().faults(foreman(spec)).items() if v}, {}
        )

    def test_the_check_notices_a_bad_plan(self):
        plan = foreman(load(EXAMPLE / "specs/loans.md"))
        plan["issues"][1].update(
            depends_on=[], files=["library/*.py", "library/loans.py"], extra=1
        )
        self.assertEqual(len(fit().faults(plan)["give-back"]), 3)
