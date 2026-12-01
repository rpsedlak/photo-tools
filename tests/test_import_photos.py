import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
IMPORT_SCRIPT = ROOT / "workflow/phototools_import_photos.sh"


@unittest.skipUnless(BASH, "bash is not installed")
class ImportPhotosArgumentsTest(unittest.TestCase):
    def run_script(self, *args):
        return subprocess.run(
            [BASH, str(IMPORT_SCRIPT), *args],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )

    def assert_event_required(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("an event name is required (-e)", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

    def test_no_arguments_reports_missing_event(self):
        self.assert_event_required(self.run_script())

    def test_missing_event_with_other_options_reports_missing_event(self):
        self.assert_event_required(self.run_script("-n"))


if __name__ == "__main__":
    unittest.main()
