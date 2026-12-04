import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow" / "phototools_rename_raw.sh"


class NrwRenameTest(unittest.TestCase):
    def test_renames_nrw_and_xmp_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "photos"
            directory.mkdir()
            source = directory / "DSCN0143.NRW"
            source.write_bytes(b"nrw")
            (directory / "DSCN0143.NRW.xmp").write_text("sidecar")

            executable_dir = root / "bin"
            executable_dir.mkdir()
            exiftool = executable_dir / "exiftool"
            exiftool.write_text(
                "#!/bin/sh\n"
                "printf '%s\\t20261017201845\\t37\\tNikon\\tCoolpix-P1000\\n' "
                "\"$RENAME_TEST_SOURCE\"\n"
            )
            exiftool.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
            env["RENAME_TEST_SOURCE"] = str(source)

            result = subprocess.run(
                ["bash", str(SCRIPT), "-e", "nrw", str(directory)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "2026101720184537-Nikon-Coolpix-P1000.NRW").is_file())
            self.assertTrue((directory / "2026101720184537-Nikon-Coolpix-P1000.NRW.xmp").is_file())
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
