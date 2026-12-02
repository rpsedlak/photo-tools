import shutil
import subprocess
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
IMPORT_SCRIPT = ROOT / "workflow/phototools_import_photos.sh"


@unittest.skipUnless(BASH, "bash is not installed")
class ImportPhotosArgumentsTest(unittest.TestCase):
    def run_script(self, *args):
        return subprocess.run(
            [BASH, str(IMPORT_SCRIPT), *args],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )

    def assert_event_required(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("an event name is required (-e)", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

    def test_no_arguments_reports_missing_event(self):
        self.assert_event_required(self.run_script())

    def test_missing_event_with_other_options_reports_missing_event(self):
        self.assert_event_required(self.run_script("-n"))


@unittest.skipUnless(BASH, "bash is not installed")
class ImportCr2ConversionTest(unittest.TestCase):
    def test_imports_cr2_and_converts_it_to_dng(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            card = root / "card"
            dcim = card / "DCIM"
            dcim.mkdir(parents=True)
            source = dcim / "IMG_0001.CR2"
            source.write_bytes(b"cr2 image")
            destination = root / "photos"
            destination.mkdir()
            fake_bin = root / "bin"
            fake_bin.mkdir()

            exiftool = fake_bin / "exiftool"
            exiftool.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "args = sys.argv[1:]\n"
                "ext = next((args[i + 1].lower().lstrip('.') for i, a in enumerate(args[:-1]) "
                "if a == '-ext'), None)\n"
                "if '-@' in args:\n"
                " paths = pathlib.Path(args[args.index('-@') + 1]).read_text().splitlines()\n"
                "else:\n"
                " root = pathlib.Path(args[-1])\n"
                " paths = [str(p) for p in root.iterdir() if p.is_file()]\n"
                "for name in paths:\n"
                " p = pathlib.Path(name)\n"
                " if ext and p.suffix.lower().lstrip('.') != ext: continue\n"
                " fields = [str(p), '20261017101845']\n"
                " template = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == '-p'), '')\n"
                " if '$SubSecTimeOriginal' in template: fields.append('12')\n"
                " if '$Make' in template: fields.extend(['Canon', 'EOS-5D'])\n"
                " print('\\t'.join(fields))\n"
            )
            exiftool.chmod(0o755)
            converter = fake_bin / "dng-converter"
            converter.write_text(
                "#!/usr/bin/env python3\n"
                "import pathlib, shutil, sys\n"
                "args = sys.argv[1:]\n"
                "out = pathlib.Path(args[args.index('-d') + 1])\n"
                "out.mkdir(parents=True, exist_ok=True)\n"
                "for value in args[args.index('-d') + 2:]:\n"
                " src = pathlib.Path(value)\n"
                " if src.is_file(): shutil.copyfile(src, out / (src.stem + '.dng'))\n"
            )
            converter.chmod(0o755)
            env = os.environ.copy()
            env.update({
                "PATH": str(fake_bin) + os.pathsep + env.get("PATH", ""),
                "DNG_CONVERTER": str(converter),
                "PHOTO_COMPRESS_NEF": "0",
            })

            result = subprocess.run(
                [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(card),
                 "-d", str(destination)],
                capture_output=True, text=True, env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            raw_dir = destination / "20261017" / "CR2"
            dng_dir = destination / "20261017" / "DNG"
            self.assertEqual(len(list(raw_dir.glob("*.CR2"))), 1)
            self.assertEqual(len(list(dng_dir.glob("*.dng"))), 1)
            self.assertIn("Converted 1 raw file(s) to DNG", result.stdout)


if __name__ == "__main__":
    unittest.main()
