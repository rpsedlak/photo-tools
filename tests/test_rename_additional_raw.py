import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow" / "phototools_rename_raw.sh"
FORMATS = (
    "3FR BAY CAP CS1 DC2 DCR DCS DRF EIP ERF FFF GPR IIQ J6I K25 KC2 KDC MDC "
    "MEF MFW MOS MRW ORI PEF PTX PXN RAW RWL RWZ SRW STI X3F"
).split()


class AdditionalRawRenameTest(unittest.TestCase):
    def test_renames_each_format_and_xmp_sidecar(self):
        for ext in FORMATS:
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                directory = root / "photos"
                directory.mkdir()
                source = directory / f"IMG_0144.{ext}"
                source.write_bytes(b"raw")
                (directory / f"IMG_0144.{ext}.xmp").write_text("sidecar")

                executable_dir = root / "bin"
                executable_dir.mkdir()
                exiftool = executable_dir / "exiftool"
                exiftool.write_text(
                    "#!/bin/sh\n"
                    "printf '%s\\t20261017201845\\t37\\tMaker\\tModel-1\\n' "
                    "\"$RENAME_TEST_SOURCE\"\n"
                )
                exiftool.chmod(0o755)
                env = os.environ.copy()
                env["PATH"] = str(executable_dir) + os.pathsep + env.get("PATH", "")
                env["RENAME_TEST_SOURCE"] = str(source)

                result = subprocess.run(
                    ["bash", str(SCRIPT), "-e", ext.lower(), str(directory)],
                    capture_output=True, text=True, env=env,
                )

                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue((directory / f"2026101720184537-Maker-Model-1.{ext}").is_file())
                self.assertTrue((directory / f"2026101720184537-Maker-Model-1.{ext}.xmp").is_file())
                self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
