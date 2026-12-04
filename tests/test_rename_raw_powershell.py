import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")


@unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and a Unix-like test host are required")
class PowerShellRawRenameTest(unittest.TestCase):
    def test_cr2_extension_renames_cr2_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.CR2"
            source.write_bytes(b"cr2")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "cr2", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.CR2").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_cr3_extension_renames_cr3_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.CR3"
            source.write_bytes(b"cr3")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "cr3", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.CR3").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_crw_extension_renames_crw_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.CRW"
            source.write_bytes(b"crw")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "crw", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.CRW").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_raf_extension_renames_raf_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.RAF"
            source.write_bytes(b"raf")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "raf", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.RAF").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_rw2_extension_renames_rw2_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.RW2"
            source.write_bytes(b"rw2")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "rw2", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.RW2").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_orf_extension_renames_orf_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.ORF"
            source.write_bytes(b"orf")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "orf", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.ORF").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_nrw_extension_renames_nrw_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.NRW"
            source.write_bytes(b"nrw")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "nrw", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.NRW").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_sr2_extension_renames_sr2_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.SR2"
            source.write_bytes(b"sr2")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "sr2", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.SR2").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_srf_extension_renames_srf_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.SRF"
            source.write_bytes(b"srf")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "srf", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.SRF").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_arw_extension_renames_arw_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.ARW"
            source.write_bytes(b"arw")
            (directory / "IMG.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"),
                 "-Extension", "arw", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.ARW").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())

    def test_sidecar_destination_is_reserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG.NEF"
            source.write_bytes(b"nef")
            (directory / "IMG.xmp").write_text("sidecar")
            (directory / "IMG.NEF.xmp").write_text("qualified sidecar")
            (directory / "20261017201845.xmp").write_text("existing sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t-\\n' \"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File",
                 str(ROOT / "workflow/phototools_rename_raw.ps1"), str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "20261017201845_1.NEF").is_file())
            self.assertTrue((directory / "20261017201845.xmp").is_file())
            self.assertTrue((directory / "20261017201845_1.xmp").is_file())
            self.assertTrue((directory / "20261017201845_1.NEF.xmp").is_file())
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
