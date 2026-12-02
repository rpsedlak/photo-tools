"""Shell import integration tests with deterministic metadata/converter doubles."""

import json
import os
import shutil
import subprocess
import unittest
import uuid
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow/phototools_import_photos.sh"
FORMATS = ("NEF", "CRW", "CR2", "CR3")
BASH = shutil.which("bash")

# Exercise the real importer and renamer; only external photo tools are doubled.
PHOTO_TOOL = r'''#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
tool = Path(sys.argv[0]).name
with open(os.environ["MOCK_LOG"], "a") as log:
    log.write(json.dumps([tool, args]) + "\n")

if tool == "converter":
    dest = Path(args[args.index("-d") + 1])
    for arg in args[args.index("-d") + 2:]:
        src = Path(arg)
        if src.suffix[1:].upper() in os.environ.get("MOCK_FAIL_FORMAT", "").split(","):
            continue
        suffix = ".DNG" if os.environ.get("MOCK_DNG_UPPER") else ".dng"
        (dest / (src.stem + suffix)).write_bytes(src.read_bytes())
    sys.exit(0)

if "-common_args" in args:
    if os.environ.get("MOCK_RIGHTS_FAIL"):
        sys.exit(1)
    lines = Path(args[args.index("-@") + 1]).read_text().splitlines()
    copyright_value = None
    creator = next(a.split("=", 1)[1] for a in args if a.startswith("-MWG:Creator="))
    for line in lines:
        if line.startswith("-MWG:Copyright="):
            copyright_value = line.split("=", 1)[1]
        elif not line.startswith("-"):
            path = Path(line)
            data = json.loads(path.read_text())
            data.update(copyright=copyright_value, creator=creator, marked=True)
            path.write_text(json.dumps(data))
            print(".")
    sys.exit(0)

if "-@" in args:
    files = [Path(p) for p in Path(args[args.index("-@") + 1]).read_text().splitlines()]
else:
    ext = args[args.index("-ext") + 1].upper()
    files = sorted(p for p in Path(args[-1]).iterdir()
                   if p.is_file() and p.suffix[1:].upper() == ext)
template = args[args.index("-p") + 1]
for path in files:
    data = json.loads(path.read_text())
    date = data.get("date", "-")
    if args[args.index("-d") + 1] == "%Y%m%d":
        print(path.name + "\t" + date[:8])
    else:
        fields = [str(path), date, data.get("subsec", "37")]
        if "$Make" in template:
            fields += [data.get("make", "Canon"), data.get("model", "EOS R5")]
        print("\t".join(fields))
'''


@unittest.skipUnless(BASH and shutil.which("zip") and shutil.which("unzip"),
                     "bash, zip and unzip are required")
class ImportRawTest(unittest.TestCase):
    def setUp(self):
        # Keep all fixtures/work files in the repository, not system temp space.
        self.work = ROOT / "tests" / ("import-raw-" + uuid.uuid4().hex)
        self.bin = self.work / "bin"
        self.card = self.work / "card"
        self.dest = self.work / "dest"
        self.bin.mkdir(parents=True)
        (self.card / "DCIM").mkdir(parents=True)
        self.dest.mkdir()
        self.addCleanup(shutil.rmtree, self.work)
        for name in ("exiftool", "converter"):
            path = self.bin / name
            path.write_text(PHOTO_TOOL)
            path.chmod(0o755)
        self.log = self.work / "calls.jsonl"
        self.env = os.environ.copy()
        for key in ("PHOTO_IMPORT_DEST", "PHOTO_COPYRIGHT_OWNER", "PHOTO_COMPRESS_NEF",
                    "DNG_OPTS", "MOCK_FAIL_FORMAT", "MOCK_RIGHTS_FAIL", "MOCK_DNG_UPPER"):
            self.env.pop(key, None)
        self.env.update(PATH=str(self.bin) + os.pathsep + self.env["PATH"],
                        DNG_CONVERTER=str(self.bin / "converter"), MOCK_LOG=str(self.log),
                        TMPDIR=str(self.work))

    def photo(self, name, **metadata):
        path = self.card / "DCIM" / name
        data = dict(date="20261017201845", token=name)
        data.update(metadata)
        path.write_text(json.dumps(data))
        return path

    def mixed_card(self):
        for fmt in FORMATS:
            self.photo("IMG_0001." + fmt.lower())

    def snapshot(self):
        return {str(p.relative_to(self.card)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.card.rglob("*") if p.is_file()}

    def run_import(self, *args, expected=0, cwd=ROOT, **env):
        before = self.snapshot()
        result = subprocess.run(
            [BASH, str(SCRIPT), "-e", "Mixed Event", "-s", str(self.card),
             "-d", str(self.dest), *args],
            env=dict(self.env, **env), cwd=cwd, capture_output=True, text=True,
            stdin=subprocess.DEVNULL, timeout=60,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertNotIn("unbound variable", result.stderr)
        self.assertEqual(self.snapshot(), before, "source card was modified")
        return result

    def dngs(self):
        return sorted((self.dest / "20261017" / "DNG").glob("*.dng"))

    def calls(self, tool):
        return [args for name, args in map(json.loads, self.log.read_text().splitlines())
                if name == tool]

    def test_mixed_formats_rename_convert_metadata_and_shared_names(self):
        self.mixed_card()
        self.photo("IMG_0001.JPG")
        movie = self.photo("CLIP.MOV")
        self.run_import("-z", "-c", "Photo Owner", MOCK_DNG_UPPER="1")
        self.assertEqual(len(self.dngs()), 4)
        self.assertEqual(len({p.stem for p in self.dngs()}), 4)
        for fmt in FORMATS:
            raw, = (self.dest / "20261017" / fmt).glob("*." + fmt.lower())
            self.assertTrue(raw.name.startswith("2026101720184537-Canon-EOS-R5"))
            self.assertEqual(raw.read_bytes(), (self.card / "DCIM" / ("IMG_0001." + fmt.lower())).read_bytes())
            dng = json.loads((raw.parent.parent / "DNG" / (raw.stem + ".dng")).read_text())
            self.assertEqual(dng["token"], "IMG_0001." + fmt.lower())
            self.assertEqual(dng["copyright"], "© 2026 Photo Owner")
            self.assertEqual(dng["creator"], "Photo Owner")
            self.assertTrue(dng["marked"])
        jpg, = (self.dest / "20261017" / "JPG").glob("*.JPG")
        self.assertTrue(jpg.name.startswith("2026101720184537-Canon-EOS-R5"))
        self.assertEqual((self.dest / "20261017" / "MOV" / movie.name).read_bytes(), movie.read_bytes())
        self.assertTrue((self.dest / "20261017" / "prod").is_dir())
        exts = {args[args.index("-ext") + 1].upper()
                for args in self.calls("exiftool") if "-ext" in args}
        self.assertTrue(set(FORMATS).issubset(exts))

    def test_default_archives_restore_and_forced_duplicates(self):
        self.mixed_card()
        self.run_import()
        day = self.dest / "20261017"
        for fmt in FORMATS:
            self.assertFalse((day / fmt).exists())
            with zipfile.ZipFile(day / (fmt + ".zip")) as archive:
                raws = [n for n in archive.namelist() if n.lower().endswith("." + fmt.lower())]
                self.assertEqual(len(raws), 1)
                self.assertEqual(archive.read(raws[0]), (self.card / "DCIM" / ("IMG_0001." + fmt.lower())).read_bytes())
        converters = len(self.calls("converter"))
        self.run_import("-F")
        self.assertEqual(len(self.dngs()), 4)
        self.assertEqual(len(self.calls("converter")), converters)
        for fmt in FORMATS:
            self.assertFalse((day / fmt).exists())
            self.assertTrue((day / (fmt + ".zip")).exists())
        result = self.run_import()
        self.assertIn("Nothing new to import", result.stdout)

    def test_restore_with_z_still_detects_renamed_card_duplicates(self):
        self.mixed_card()
        self.run_import()
        for path in (self.card / "DCIM").iterdir():
            path.rename(path.with_name("BACKUP" + path.suffix))
        self.run_import("-z")
        self.assertEqual(len(self.dngs()), 4)
        self.assertEqual(len(self.calls("converter")), 4)
        for fmt in FORMATS:
            self.assertEqual(len(list((self.dest / "20261017" / fmt).glob("*." + fmt.lower()))), 1)

    def test_new_card_same_capture_time_continues_shared_collision_sequence(self):
        self.mixed_card()
        self.run_import()
        for fmt in FORMATS:
            self.photo("IMG_0002." + fmt)
        self.run_import()
        self.assertEqual(len(self.dngs()), 8)
        self.assertEqual(len({json.loads(p.read_text())["token"] for p in self.dngs()}), 8)
        for fmt in FORMATS:
            with zipfile.ZipFile(self.dest / "20261017" / (fmt + ".zip")) as archive:
                self.assertEqual(len([n for n in archive.namelist()
                                      if n.lower().endswith("." + fmt.lower())]), 2)

    def test_skip_conversion_renames_all_formats_without_compression(self):
        self.mixed_card()
        self.run_import("-k", DNG_CONVERTER=str(self.work / "missing"))
        self.assertFalse(self.dngs())
        self.assertFalse(self.calls("converter"))
        for fmt in FORMATS:
            self.assertEqual(len(list((self.dest / "20261017" / fmt).glob("*." + fmt.lower()))), 1)
            self.assertFalse((self.dest / "20261017" / (fmt + ".zip")).exists())

    def test_legacy_compression_environment_disables_all_archives(self):
        self.mixed_card()
        self.run_import(PHOTO_COMPRESS_NEF="FaLsE")
        self.assertEqual(len(self.dngs()), 4)
        self.assertFalse(list(self.dest.rglob("*.zip")))
        for fmt in FORMATS:
            self.assertTrue((self.dest / "20261017" / fmt).is_dir())

    def test_conversion_failure_resumes_all_pending_formats_without_new_card_files(self):
        self.mixed_card()
        self.run_import(expected=2, MOCK_FAIL_FORMAT="CR2,CR3")
        self.assertEqual(len(self.dngs()), 2)
        for fmt in ("CR2", "CR3"):
            incoming = self.dest / "20261017" / fmt / ".incoming"
            self.assertTrue((incoming / ".event").is_file())
            self.assertFalse((incoming.parent.parent / (fmt + ".zip")).exists())
        for path in (self.card / "DCIM").iterdir():
            path.unlink()
        self.run_import()
        self.assertEqual(len(self.dngs()), 4)
        for fmt in FORMATS:
            self.assertTrue((self.dest / "20261017" / (fmt + ".zip")).is_file())
            self.assertFalse((self.dest / "20261017" / fmt).exists())

    def test_copyright_failure_keeps_all_raws_pending_until_retry(self):
        self.mixed_card()
        self.run_import("-c", "Owner", expected=2, MOCK_RIGHTS_FAIL="1")
        self.assertFalse(self.dngs())
        self.assertFalse(list(self.dest.rglob("*.zip")))
        for fmt in FORMATS:
            self.assertTrue((self.dest / "20261017" / fmt / ".incoming").is_dir())
        self.run_import("-c", "Owner")
        self.assertEqual(len(self.dngs()), 4)
        self.assertTrue(all(json.loads(p.read_text())["creator"] == "Owner" for p in self.dngs()))

    def test_corrupt_archive_does_not_get_overwritten_or_lose_pending_raw(self):
        self.photo("IMG_0001.CR3")
        day = self.dest / "20261017"
        day.mkdir()
        archive = day / "CR3.zip"
        archive.write_bytes(b"corrupt archive")
        self.run_import(expected=2)
        self.assertEqual(archive.read_bytes(), b"corrupt archive")
        self.assertTrue((day / "CR3" / ".incoming" / "IMG_0001.CR3").is_file())
        self.assertFalse(self.calls("converter"))

    def test_dry_run_does_not_import_or_convert_any_format(self):
        self.mixed_card()
        result = self.run_import("-n")
        self.assertFalse(list(self.dest.iterdir()))
        self.assertFalse(self.calls("converter"))
        for fmt in FORMATS:
            self.assertIn("/" + fmt + "/", result.stdout)

    def test_running_from_card_never_creates_work_files_on_card(self):
        self.mixed_card()
        before = {p: p.stat().st_mtime_ns for p in (self.card, self.card / "DCIM")}
        self.run_import("-k", cwd=self.card)
        self.assertEqual({p: p.stat().st_mtime_ns for p in before}, before)
        self.assertEqual({p.name for p in self.card.iterdir()}, {"DCIM"})

    def test_forced_folder_keeps_capture_year_copyright_for_all_formats(self):
        for fmt in FORMATS:
            self.photo("OLD." + fmt, date="20251231235959")
        self.run_import("-D", "20261017", "-c", "Owner")
        self.assertEqual(len(self.dngs()), 4)
        self.assertTrue(all(json.loads(p.read_text())["copyright"] == "© 2025 Owner"
                            for p in self.dngs()))


if __name__ == "__main__":
    unittest.main()
