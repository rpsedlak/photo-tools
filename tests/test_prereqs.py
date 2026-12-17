import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class MacPrerequisitesTest(unittest.TestCase):
    def test_installs_python_tk_when_tkinter_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bin_dir = tmp_path / "bin"
            bin_dir.mkdir()
            marker = tmp_path / "python-tk-installed"

            def executable(name, contents):
                path = bin_dir / name
                path.write_text(contents)
                path.chmod(0o755)
                return path

            executable("uname", "#!/bin/sh\necho Darwin\n")
            executable(
                "brew",
                "#!/bin/sh\n"
                "case \"$1\" in\n"
                "  --version) echo 'Homebrew 4.0.0' ;;\n"
                "  --prefix) echo /fake/homebrew ;;\n"
                f"  install) [ \"$2\" = python-tk ] && touch '{marker}' ;;\n"
                "esac\n",
            )
            executable("exiftool", "#!/bin/sh\necho 12.0\n")
            for command in ("az", "azcopy", "aws", "jq"):
                executable(command, "#!/bin/sh\nexit 0\n")
            executable(
                "python3",
                "#!/bin/sh\n"
                f"[ -f '{marker}' ] && exit 0\n"
                "exit 1\n",
            )
            dng = executable("dng-converter", "#!/bin/sh\nexit 0\n")
            env = os.environ.copy()
            env.update({"PATH": f"{bin_dir}:/usr/bin:/bin", "DNG_CONVERTER": str(dng)})

            result = subprocess.run(
                ["bash", str(ROOT / "tools/phototools_prereqs.sh")],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(marker.exists())
            self.assertIn("Installing tkinter with Homebrew...", result.stdout)
            self.assertIn("All prerequisites are installed.", result.stdout)


if __name__ == "__main__":
    unittest.main()
