import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
SCRIPT = ROOT / "workflow/phototools_rename_nef.sh"


@unittest.skipUnless(BASH, "bash is not installed")
class Cr2RenameTest(unittest.TestCase):
    def test_renames_cr2_and_xmp_sidecar(self):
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
                "printf '%s\\t20261017201845\\t37\\tCanon\\tEOS-5D\\n' "
                "\"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                [BASH, str(SCRIPT), "-e", "cr2", str(directory)],
                capture_output=True, text=True, env=env,
            )

            renamed = directory / "2026101720184537-Canon-EOS-5D.CR2"
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(renamed.is_file())
            self.assertTrue((directory / "2026101720184537-Canon-EOS-5D.xmp").is_file())
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
