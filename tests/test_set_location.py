import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
PWSH = shutil.which("pwsh")
SH_SCRIPT = ROOT / "workflow/phototools_set_location.sh"
PS_SCRIPT = ROOT / "workflow/phototools_set_location.ps1"

# A fake exiftool. A read (-p) prints the lines of LOCATION_TEST_FILES
# ("<path>\t<latitude>\t<longitude>"); a write appends its arguments, one per
# line, to LOCATION_TEST_WRITES. A path in LOCATION_TEST_FAIL makes the write fail.
# The PowerShell script passes its arguments in an argument file (-@), so that is
# followed too.
FAKE_EXIFTOOL = r"""#!/bin/sh
args="$*"
if [ "$1" = "-charset" ] && [ "$2" = "UTF8" ] && [ "$3" = "-@" ]; then
    args=$(tr '\n' ' ' < "$4")
fi
case "$args" in
    *" -p "*) cat "$LOCATION_TEST_FILES"; exit 0 ;;
esac
case "$args" in
    *"$LOCATION_TEST_FAIL"*) exit 1 ;;
esac
echo "$args" >> "$LOCATION_TEST_WRITES"
"""


class SetLocationMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.directory = self.root / "photos"
        self.directory.mkdir()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        exiftool = bin_dir / "exiftool"
        exiftool.write_text(FAKE_EXIFTOOL)
        exiftool.chmod(0o755)
        self.listing = self.root / "listing.txt"
        self.writes = self.root / "writes.txt"
        self.env = os.environ.copy()
        self.env["PATH"] = str(bin_dir) + os.pathsep + self.env.get("PATH", "")
        self.env["LOCATION_TEST_FILES"] = str(self.listing)
        self.env["LOCATION_TEST_WRITES"] = str(self.writes)
        self.env["LOCATION_TEST_FAIL"] = "no-such-path"

    def make(self, name, lat="-", lon="-"):
        path = self.directory / name
        path.write_bytes(b"photo")
        with self.listing.open("a") as handle:
            handle.write("{}\t{}\t{}\n".format(path, lat, lon))
        return path

    def written(self):
        return self.writes.read_text().splitlines() if self.writes.exists() else []

    def test_writes_city_state_and_country(self):
        a = self.make("A.dng")
        result = self.run_tool(*self.location_args("Detroit", "Michigan", "United States"), str(self.directory))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK    {} -> Detroit, Michigan, United States".format(a), result.stdout)
        self.assertIn("Updated: 1   Skipped: 0   Failed: 0", result.stdout)
        writes = self.written()
        self.assertEqual(len(writes), 1)
        for expected in ("-MWG:City=Detroit", "-MWG:State=Michigan", "-MWG:Country=United States", str(a)):
            self.assertIn(expected, writes[0])

    def test_only_the_given_fields_are_written(self):
        self.make("A.dng")
        result = self.run_tool(*self.location_args(city="Detroit"), str(self.directory))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        writes = self.written()
        self.assertIn("-MWG:City=Detroit", writes[0])
        self.assertNotIn("-MWG:State", writes[0])
        self.assertNotIn("-MWG:Country", writes[0])

    def test_gps_photo_warns_and_is_skipped(self):
        gps = self.make("GPS.dng", "42 deg 19' N", "83 deg 2' W")
        plain = self.make("Plain.jpg")
        result = self.run_tool(*self.location_args("Detroit"), str(self.directory))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  {} has GPS coordinates".format(gps), result.stderr)
        self.assertIn("SKIP  {}".format(gps), result.stderr)
        self.assertIn("Updated: 1   Skipped: 1   Failed: 0", result.stdout)
        writes = self.written()
        self.assertEqual(len(writes), 1)
        self.assertIn(str(plain), writes[0])
        self.assertNotIn(str(gps), writes[0])

    def test_force_writes_to_gps_photo_after_warning(self):
        gps = self.make("GPS.dng", "42 deg 19' N", "-")
        result = self.run_tool(*self.location_args("Detroit"), self.force_arg, str(self.directory))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  {} has GPS coordinates".format(gps), result.stderr)
        self.assertIn("OK    {} -> Detroit".format(gps), result.stdout)
        self.assertIn("Updated: 1   Skipped: 0   Failed: 0", result.stdout)
        self.assertEqual(len(self.written()), 1)

    def test_dry_run_changes_nothing(self):
        self.make("A.dng")
        self.make("GPS.dng", "42", "83")
        result = self.run_tool(*self.location_args("Detroit"), self.dry_run_arg, str(self.directory))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WOULD", result.stdout)
        self.assertIn("has GPS coordinates", result.stderr)
        self.assertIn("Dry run complete", result.stdout)
        self.assertEqual(self.written(), [])

    def test_failed_write_is_reported(self):
        self.env["LOCATION_TEST_FAIL"] = "Bad.dng"
        bad = self.make("Bad.dng")
        self.make("Good.dng")
        result = self.run_tool(*self.location_args("Detroit"), str(self.directory))

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("FAIL  {}".format(bad), result.stderr)
        self.assertIn("Updated: 1   Skipped: 0   Failed: 1", result.stdout)

    def test_requires_a_location(self):
        result = self.run_tool(str(self.directory))
        self.assertEqual(result.returncode, 1)
        self.assertIn("a location is required", result.stderr)

    def test_requires_a_directory(self):
        result = self.run_tool(*self.location_args("Detroit"), str(self.root / "missing"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a directory", result.stderr)


@unittest.skipUnless(BASH and os.name != "nt", "Bash and a Unix-like test host are required")
class ShellSetLocationTest(SetLocationMixin, unittest.TestCase):
    force_arg = "-f"
    dry_run_arg = "-n"

    @staticmethod
    def location_args(city=None, state=None, country=None):
        args = []
        for flag, value in (("-c", city), ("-s", state), ("-C", country)):
            if value:
                args += [flag, value]
        return args

    def run_tool(self, *args):
        return subprocess.run([BASH, str(SH_SCRIPT), *args], capture_output=True, text=True,
                              env=self.env, stdin=subprocess.DEVNULL)


@unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and a Unix-like test host are required")
class PowerShellSetLocationTest(SetLocationMixin, unittest.TestCase):
    force_arg = "-Force"
    dry_run_arg = "-DryRun"

    @staticmethod
    def location_args(city=None, state=None, country=None):
        args = []
        for flag, value in (("-City", city), ("-State", state), ("-Country", country)):
            if value:
                args += [flag, value]
        return args

    def run_tool(self, *args):
        return subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-File", str(PS_SCRIPT), *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
