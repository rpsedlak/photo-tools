import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow" / "phototools_rename_raw.sh"


class Rw2RenameTest(unittest.TestCase):
    def test_renames_rw2_and_xmp_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "P1000143.RW2"
            source.write_bytes(b"rw2")
            (directory / "P1000143.RW2.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\tPanasonic\\tDC-S5\\n' "
                "\"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                ["bash", str(SCRIPT), "-e", "rw2", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537-Panasonic-DC-S5.RW2").is_file())
            self.assertTrue((directory / "2026101720184537-Panasonic-DC-S5.RW2.xmp").is_file())
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
