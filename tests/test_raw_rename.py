import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")
FAKE_EXIFTOOL = """#!/usr/bin/env python3
import sys
from pathlib import Path
args = sys.argv[1:]
if '-@' in args:
    args = Path(args[args.index('-@') + 1]).read_text().splitlines()
extension = args[args.index('-ext') + 1].lower()
directory = Path(args[-1])
files = directory.rglob('*') if '-r' in args else directory.iterdir()
for file in sorted(files):
    if not file.is_file() or file.suffix.lower() != '.' + extension:
        continue
    fields = [str(file), '-' if file.stem == 'missing' else '20261017201845', '37']
    if '$Make' in args[args.index('-p') + 1]:
        fields += ['Canon', 'EOS R5']
    print('\\t'.join(fields))
"""


class RawRenameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.photos = self.root / "photos with spaces"
        self.photos.mkdir()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        executable = bin_dir / "exiftool"
        executable.write_text(FAKE_EXIFTOOL)
        executable.chmod(0o755)
        self.env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])

    def run_rename(self, extension, powershell=False, preview=False, directory=None,
                   extension_override=None):
        if powershell:
            command = [PWSH, "-NoLogo", "-NoProfile", "-File",
                       str(ROOT / "workflow" / f"phototools_rename_{extension}.ps1"),
                       "-Recurse"]
            if preview:
                command.append("-DryRun")
        else:
            command = ["bash", str(ROOT / "workflow" / f"phototools_rename_{extension}.sh"),
                       "-r"]
            if preview:
                command.append("-n")
        if extension_override:
            command += ["-Extension" if powershell else "-e", extension_override]
        return subprocess.run(
            command + [str(directory or self.photos)],
            capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL,
        )

    def check_formats(self, powershell=False):
        for extension in ("crw", "cr2", "cr3"):
            with self.subTest(extension=extension):
                folder = self.photos / extension
                folder.mkdir()
                (folder / f"A.{extension.upper()}").write_bytes(b"first raw")
                (folder / f"B.{extension}").write_bytes(b"second raw")
                (folder / f"missing.{extension}").write_bytes(b"no metadata")
                (folder / "A.xmp").write_text("sidecar")
                (folder / f"A.{extension.upper()}.xmp").write_text("qualified sidecar")
                (folder / "keep.JPG").write_bytes(b"jpeg")
                before = {p.name: p.read_bytes() for p in folder.iterdir()}
                preview = self.run_rename(extension, powershell, preview=True)
                self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
                self.assertIn("WOULD", preview.stdout)
                self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})
                result = self.run_rename(extension, powershell)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                stem = "2026101720184537" + ("" if powershell else "-Canon-EOS-R5")
                self.assertEqual((folder / f"{stem}.{extension.upper()}").read_bytes(), b"first raw")
                self.assertEqual((folder / f"{stem}.xmp").read_text(), "sidecar")
                self.assertEqual((folder / f"{stem}.{extension.upper()}.xmp").read_text(),
                                 "qualified sidecar")
                self.assertTrue((folder / f"missing.{extension}").is_file())
                self.assertEqual((folder / "keep.JPG").read_bytes(), b"jpeg")

    def test_bash_canon_formats(self):
        self.check_formats()

    def test_installed_bash_canon_tools_and_uninstall(self):
        repository = self.root / "repository"
        for directory in ("install", "tools", "workflow", "cloud"):
            (repository / directory).mkdir(parents=True)
        for name in ("install.sh", "uninstall.sh"):
            shutil.copy2(ROOT / "install" / name, repository / "install" / name)
        for extension in ("nef", "crw", "cr2", "cr3"):
            name = f"phototools_rename_{extension}.sh"
            shutil.copy2(ROOT / "workflow" / name, repository / "workflow" / name)
        (repository / "tools" / "phototools_prereqs.sh").write_text("#!/bin/sh\nexit 0\n")
        (repository / "cloud" / "phototools_upload_azure.sh").write_text("#!/bin/sh\n")
        destination = self.root / "installed"
        install = subprocess.run(
            ["bash", str(repository / "install" / "install.sh"), "-d", str(destination)],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
        for extension in ("crw", "cr2", "cr3"):
            source = self.photos / f"photo.{extension}"
            source.write_bytes(extension.encode())
            command = destination / f"phototools_rename_{extension}.sh"
            result = subprocess.run(
                [str(command), "-n", str(self.photos)],
                capture_output=True, text=True, env=self.env,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("WOULD", result.stdout)
            self.assertTrue(source.is_file())
        uninstall = subprocess.run(
            ["bash", str(repository / "install" / "uninstall.sh"), "-d", str(destination)],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(uninstall.returncode, 0, uninstall.stdout + uninstall.stderr)
        self.assertEqual(list(destination.iterdir()), [])

    @unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and Unix-like host required")
    def test_powershell_canon_formats(self):
        self.check_formats(powershell=True)

    @unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and Unix-like host required")
    def test_powershell_wrappers_propagate_failure(self):
        for extension in ("crw", "cr2", "cr3"):
            with self.subTest(extension=extension):
                result = self.run_rename(extension, powershell=True,
                                         directory=self.root / "nonexistent")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("not a directory", result.stderr)

    def test_jpeg_extension_override(self):
        source = self.photos / "photo.JPG"
        source.write_bytes(b"jpeg")
        for powershell in (False, True):
            if powershell and (not PWSH or os.name == "nt"):
                continue
            for extension in ("crw", "cr2", "cr3"):
                with self.subTest(powershell=powershell, extension=extension):
                    result = self.run_rename(extension, powershell=powershell, preview=True,
                                             extension_override="jpg")
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("WOULD", result.stdout)
                    self.assertTrue(source.is_file())


if __name__ == "__main__":
    unittest.main()
