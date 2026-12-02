import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")
SCRIPT = ROOT / "workflow" / "phototools_rename_crw.ps1"


@unittest.skipUnless(PWSH and os.name != "nt", "PowerShell and a Unix-like test host are required")
class PowerShellCanonCrwRenameTest(unittest.TestCase):
    def test_renames_crw_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "IMG_0001.CRW"
            source.write_bytes(b"crw")
            (directory / "IMG_0001.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "while [ $# -gt 0 ]; do\n"
                "  if [ \"$1\" = '-@' ]; then\n"
                "    grep -qx 'CRW' \"$2\" && "
                "printf '%s\\t20261017201845\\t37\\n' \"$RENAME_TEST_SOURCE\"\n"
                "    exit 0\n"
                "  fi\n"
                "  shift\n"
                "done\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File", str(SCRIPT), str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537.CRW").is_file())
            self.assertTrue((directory / "2026101720184537.xmp").is_file())
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
