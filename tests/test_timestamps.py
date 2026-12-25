import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
PWSH = shutil.which("pwsh")
STAMP = re.compile(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] ")
SHELL_TOOLS = sorted(
    path for folder in ("workflow", "cloud", "tools") for path in (ROOT / folder).glob("phototools_*.sh"))
POWERSHELL_TOOLS = sorted(
    path for folder in ("workflow", "cloud", "tools") for path in (ROOT / folder).glob("phototools_*.ps1"))


def lines_of(text):
    return [line for line in text.splitlines() if line.strip()]


@unittest.skipUnless(BASH and os.name != "nt", "Bash and a Unix-like test host are required")
class ShellTimestampTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        exiftool = bin_dir / "exiftool"
        exiftool.write_text('#!/bin/sh\nprintf "%s\\t20261017201845\\t37\\tNikon\\tZ 8\\n" "$RENAME_TEST_FILE"\n')
        exiftool.chmod(0o755)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        self.photo = self.photos / "DSC_0001.NEF"
        self.photo.write_bytes(b"nef")
        self.env = os.environ.copy()
        self.env["PATH"] = str(bin_dir) + os.pathsep + self.env.get("PATH", "")
        self.env["RENAME_TEST_FILE"] = str(self.photo)
        for name in ("PHOTO_AZ_ACCOUNT", "AWS_BUCKET", "PHOTOTOOLS_TIMESTAMPING"):
            self.env.pop(name, None)

    def run_tool(self, script, *args):
        return subprocess.run([BASH, str(script), *args], capture_output=True, text=True,
                              env=self.env, stdin=subprocess.DEVNULL)

    def test_every_output_line_is_stamped_with_the_option(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.sh", "-S", "-n", str(self.photos))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = lines_of(result.stdout)
        self.assertGreaterEqual(len(output), 2, result.stdout)
        for line in output:
            self.assertRegex(line, STAMP)
        self.assertTrue(any("WOULD " in line and "2026101720184537-Nikon-Z-8.NEF" in line for line in output))
        self.assertTrue(any("Dry run complete" in line for line in output))
        self.assertTrue(self.photo.exists(), "a dry run must not rename anything")

    def test_stamps_stay_off_by_default(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.sh", "-n", str(self.photos))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for line in lines_of(result.stdout):
            self.assertNotRegex(line, STAMP)

    def test_stamped_run_still_does_the_work_and_keeps_stderr_lines_in_order(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.sh", "-S", str(self.photos))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.photo.exists())
        self.assertTrue((self.photos / "2026101720184537-Nikon-Z-8.NEF").exists())
        output = lines_of(result.stdout)
        self.assertRegex(output[0], STAMP)
        self.assertIn("OK ", output[0])
        self.assertRegex(output[-1], r"Renamed: 1   Skipped: 0   Failed: 0$")

    def test_exit_status_is_kept(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.sh", "-S", str(self.root / "missing"))

        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stdout.strip(), STAMP.pattern + r"Error: '.*missing' is not a directory$")

    def test_every_shell_tool_accepts_the_option(self):
        self.assertGreaterEqual(len(SHELL_TOOLS), 11)
        for script in SHELL_TOOLS:
            with self.subTest(script=script.name):
                self.assertIn("-S ", script.read_text(), "-S must be documented")
                result = self.run_tool(script, "-S", str(self.root / "missing"))
                output = lines_of(result.stdout)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertTrue(output, "the tool printed nothing")
                for line in output:
                    self.assertRegex(line, STAMP)


@unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and a Unix-like test host are required")
class PowerShellTimestampTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        exiftool = bin_dir / "exiftool"
        exiftool.write_text('#!/bin/sh\nprintf "%s\\t20261017201845\\t37\\n" "$RENAME_TEST_FILE"\n')
        exiftool.chmod(0o755)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        self.photo = self.photos / "DSC_0001.NEF"
        self.photo.write_bytes(b"nef")
        self.env = os.environ.copy()
        self.env["PATH"] = str(bin_dir) + os.pathsep + self.env.get("PATH", "")
        self.env["RENAME_TEST_FILE"] = str(self.photo)
        self.env["DNG_CONVERTER"] = str(exiftool)

    def run_tool(self, script, *args):
        return subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-File", str(script), *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def test_output_is_stamped_with_the_switch(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.ps1", "-DryRun", "-Timestamp", str(self.photos))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = lines_of(result.stdout)
        self.assertGreaterEqual(len(output), 2, result.stdout)
        for line in output:
            self.assertRegex(line, STAMP)
        self.assertTrue(any("WOULD " in line for line in output))

    def test_stamps_stay_off_by_default(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.ps1", "-DryRun", str(self.photos))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for line in lines_of(result.stdout):
            self.assertNotRegex(line, STAMP)

    def test_error_messages_are_stamped(self):
        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.ps1", "-Timestamp", str(self.root / "missing"))

        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr.strip(), STAMP.pattern + r"Error: '.*missing' is not a directory$")

        result = self.run_tool(ROOT / "workflow/phototools_rename_raw.ps1", str(self.root / "missing"))
        self.assertNotRegex(result.stderr, STAMP)

    def test_host_messages_are_stamped(self):
        for name in ("card/DCIM", "dest"):
            (self.root / name).mkdir(parents=True)
        result = self.run_tool(
            ROOT / "workflow/phototools_import_photos.ps1", "-EventName", "test", "-DryRun", "-Timestamp",
            "-Source", str(self.root / "card"), "-Destination", str(self.root / "dest"), "-Date", "20261017")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = lines_of(result.stdout)
        self.assertGreaterEqual(len(output), 3, result.stdout)
        for line in output:
            self.assertRegex(line, STAMP)
        self.assertTrue(any("Nothing new to import." in line for line in output))

    def test_every_powershell_tool_has_the_switch(self):
        self.assertGreaterEqual(len(POWERSHELL_TOOLS), 11)
        script = r"""
foreach ($path in $env:TOOL_SCRIPTS -split [IO.Path]::PathSeparator) {
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$null, [ref]$null)
    $parameter = $ast.ParamBlock.Parameters | Where-Object { $_.Name.VariablePath.UserPath -eq 'Timestamp' }
    if (-not $parameter -or $parameter.StaticType -ne [System.Management.Automation.SwitchParameter]) { $path }
}
"""
        env = dict(self.env, TOOL_SCRIPTS=os.pathsep.join(str(path) for path in POWERSHELL_TOOLS))
        result = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-Command", script],
                                capture_output=True, text=True, env=env)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "", "scripts without a -Timestamp switch")


if __name__ == "__main__":
    unittest.main()
