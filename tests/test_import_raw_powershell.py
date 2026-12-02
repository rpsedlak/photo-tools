import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")
IMPORT_SCRIPT = ROOT / "workflow/phototools_import_photos.ps1"
FORMATS = ("NEF", "CRW", "CR2", "CR3")
CAPTURE = "20261017201845"
DAY = CAPTURE[:8]
STEM = CAPTURE + "37"

# Small executable stand-ins exercise the real import and rename scripts, including
# exiftool argument files, without requiring Adobe or real camera files.
EXIFTOOL = r"""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
while "-@" in args:
    i = args.index("-@")
    args[i:i + 2] = Path(args[i + 1]).read_text(encoding="utf-8").splitlines()
with open(os.environ["TEST_EXIF_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
if "-validate" in args:
    print("1 Error" if Path(args[-1]).read_bytes().startswith(b"INVALID") else "OK")
elif "-DNGVersion" in args:
    print("1.4.0.0")
elif any(a.startswith("-MWG:Copyright=") for a in args):
    if os.environ.get("TEST_FAIL_RIGHTS"):
        sys.exit(1)
elif "-p" in args:
    template = args[args.index("-p") + 1]
    ext = args[args.index("-ext") + 1].upper() if "-ext" in args else None
    files = []
    for arg in args:
        if arg.startswith("-"):
            continue
        path = Path(arg)
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files.extend(sorted(p for p in path.iterdir() if p.is_file()))
    for path in files:
        if path.name.startswith(".") or (ext and path.suffix.upper() != "." + ext):
            continue
        parts = path.read_text(encoding="utf-8").split("|")
        dto, sub = parts[:2] if len(parts) >= 2 else ("-", "-")
        if args[args.index("-d") + 1] == "%Y%m%d":
            dto = dto[:8]
        name = path.as_posix() if "$Directory" in template else path.name
        print(name + "\t" + dto + ("\t" + sub if "$SubSecTimeOriginal" in template else ""))
"""

CONVERTER = r"""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
i = args.index("-d")
out = Path(args[i + 1])
files = [Path(p) for p in args[i + 2:]]
with open(os.environ["TEST_CONVERT_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({"args": args, "files": [str(p) for p in files]}) + "\n")
for path in files:
    ext = path.suffix[1:].upper()
    if ext in os.environ.get("TEST_FAIL_FORMATS", "").split(","):
        continue
    data = b"INVALID" if ext in os.environ.get("TEST_PARTIAL_FORMATS", "").split(",") else b"DNG:" + path.read_bytes()
    (out / (path.stem + ".dng")).write_bytes(data)
"""


@unittest.skipUnless(PWSH and os.name != "nt", "requires PowerShell and POSIX executable stubs")
class PowerShellRawImportTest(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory(prefix="raw-import-test-", dir="/tmp")
        self.addCleanup(self.workspace.cleanup)
        self.root = Path(self.workspace.name)
        self.source = self.root / "card"
        self.card = self.source / "DCIM"
        self.card.mkdir(parents=True)
        self.dest = self.root / "destination"
        self.dest.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.exif_log = self.root / "exif.jsonl"
        self.convert_log = self.root / "convert.jsonl"
        for name, body in (("exiftool", EXIFTOOL), ("converter", CONVERTER)):
            path = self.bin / name
            path.write_text("#!" + sys.executable + "\n" + body, encoding="utf-8")
            path.chmod(0o755)
        self.env = os.environ.copy()
        for key in ("PHOTO_COMPRESS_NEF", "DNG_OPTS", "PHOTO_COPYRIGHT_OWNER",
                    "TEST_FAIL_RIGHTS", "TEST_FAIL_FORMATS", "TEST_PARTIAL_FORMATS"):
            self.env.pop(key, None)
        self.env.update({
            "PATH": str(self.bin) + os.pathsep + self.env.get("PATH", ""),
            "DNG_CONVERTER": str(self.bin / "converter"),
            "TEST_EXIF_LOG": str(self.exif_log),
            "TEST_CONVERT_LOG": str(self.convert_log),
            "TMPDIR": str(self.root),
        })

    def raw(self, ext, name="IMG_0001", payload=None, capture=CAPTURE):
        data = f"{capture}|37|{payload or ext.upper()}".encode()
        path = self.card / f"{name}.{ext}"
        path.write_bytes(data)
        return path

    def mixed(self):
        return {ext: self.raw(ext.lower() if i % 2 else ext)
                for i, ext in enumerate(FORMATS)}

    def run_import(self, *args, event="Test Event", code=0, env=None):
        result = subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-File", str(IMPORT_SCRIPT),
             "-EventName", event, "-Source", str(self.source),
             "-Destination", str(self.dest), *args],
            text=True, capture_output=True, env={**self.env, **(env or {})},
            timeout=90,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("ParserError", result.stderr)
        self.assertNotIn("InvalidOperation", result.stderr)
        return result

    def records(self, path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def dngs(self, day=DAY):
        return sorted((self.dest / day / "DNG").glob("*.dng"))

    def snapshot_card(self):
        return {p.relative_to(self.source): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.source.rglob("*") if p.is_file()}

    def test_mixed_formats_rename_convert_metadata_and_share_serials(self):
        sources = self.mixed()
        jpg = self.raw("JPG", payload="jpeg")
        movie = self.raw("MOV", payload="movie")
        before = self.snapshot_card()
        self.run_import("-NoCompress", "-VerifyBytes", "-Date", "20270101",
                        "-CopyrightOwner", "Studio Å")
        dngs = self.dngs("20270101")
        self.assertEqual([p.name for p in dngs],
                         [f"{DAY}-test-event-{i:05}.dng" for i in range(1, 5)])
        self.assertEqual({p.read_bytes() for p in dngs},
                         {b"DNG:" + p.read_bytes() for p in sources.values()})
        day = self.dest / "20270101"
        for ext, source in sources.items():
            self.assertEqual((day / ext / (STEM + source.suffix)).read_bytes(), source.read_bytes())
            self.assertFalse((day / ext / ".incoming").exists())
        self.assertEqual((day / "JPG" / (STEM + ".JPG")).read_bytes(), jpg.read_bytes())
        self.assertEqual((day / "MOV" / movie.name).read_bytes(), movie.read_bytes())
        self.assertTrue((day / "prod").is_dir())
        self.assertFalse(list(day.glob("*.zip")))
        conversions = self.records(self.convert_log)
        self.assertEqual(len(conversions), 4)
        for conversion in conversions:
            self.assertEqual(conversion["args"][:2], ["-c", "-p1"])
        calls = self.records(self.exif_log)
        for ext in (*FORMATS, "jpg"):
            self.assertTrue(any("-ext" in a and a[a.index("-ext") + 1] == ext
                                and "%Y%m%d%H%M%S" in a for a in calls))
        rights = [a for a in calls if any(s.startswith("-MWG:Copyright=") for s in a)]
        self.assertEqual(len(rights), 4)
        for args in rights:
            self.assertIn("-MWG:Copyright=© 2026 Studio Å", args)
            self.assertIn("-MWG:Creator=Studio Å", args)
            self.assertIn("-XMP-xmpRights:Marked=True", args)
            self.assertIn("-overwrite_original", args)
        self.assertEqual(self.snapshot_card(), before)

    def test_archives_restore_duplicates_and_append_without_overwriting(self):
        sources = self.mixed()
        self.run_import()
        original_dngs = {p.name: p.read_bytes() for p in self.dngs()}
        for ext in FORMATS:
            day = self.dest / DAY
            self.assertFalse((day / ext).exists())
            with zipfile.ZipFile(day / (ext + ".zip")) as archive:
                self.assertEqual(len(archive.namelist()), 1)
                self.assertTrue(archive.namelist()[0].startswith(ext + "/" + STEM))
                self.assertEqual(archive.read(archive.namelist()[0]), sources[ext].read_bytes())
            self.raw(ext, name="IMG_0002", payload=ext + "-new")
            self.raw(ext, name="BACKUP", payload=ext + "-new")
        before = self.snapshot_card()
        result = self.run_import("-Force")
        self.assertIn("Dropped 8 duplicate raw file(s).", result.stdout)
        self.assertEqual(len(self.dngs()), 8)
        for name, data in original_dngs.items():
            self.assertEqual((self.dest / DAY / "DNG" / name).read_bytes(), data)
        for ext in FORMATS:
            with zipfile.ZipFile(self.dest / DAY / (ext + ".zip")) as archive:
                self.assertEqual(len(archive.namelist()), 2)
                self.assertEqual({archive.read(name) for name in archive.namelist()},
                                 {sources[ext].read_bytes(),
                                  (self.card / f"IMG_0002.{ext}").read_bytes()})
        self.assertEqual(len(self.records(self.convert_log)), 8)
        result = self.run_import()
        self.assertIn("Nothing new to import.", result.stdout)
        self.assertEqual(len(self.records(self.convert_log)), 8)
        self.assertEqual(self.snapshot_card(), before)

    def test_copyright_failure_resumes_each_format_and_legacy_nef_staging(self):
        sources = self.mixed()
        before = self.snapshot_card()
        self.run_import("-CopyrightOwner", "Owner", code=2, env={"TEST_FAIL_RIGHTS": "1"})
        for ext, source in sources.items():
            incoming = self.dest / DAY / ext / ".incoming"
            self.assertEqual((incoming / ".event").read_text().strip(), "test-event")
            self.assertEqual((incoming / (STEM + source.suffix)).read_bytes(), source.read_bytes())
            din = self.dest / DAY / "DNG" / ".incoming"
            if ext != "NEF":
                din /= ext
            self.assertEqual((din / (STEM + ".dng")).read_bytes(), b"DNG:" + source.read_bytes())
            self.assertFalse((self.dest / DAY / (ext + ".zip")).exists())
        self.assertEqual(self.dngs(), [])
        result = self.run_import("-CopyrightOwner", "Owner", event="Different Event")
        for ext in FORMATS:
            self.assertIn(f"{ext}(s) in {DAY}/{ext}/.incoming", result.stdout)
            self.assertTrue((self.dest / DAY / (ext + ".zip")).is_file())
            with zipfile.ZipFile(self.dest / DAY / (ext + ".zip")) as archive:
                self.assertEqual([archive.read(name) for name in archive.namelist()],
                                 [sources[ext].read_bytes()])
        self.assertEqual(len(self.records(self.convert_log)), 4)
        self.assertEqual([p.name for p in self.dngs()],
                         [f"{DAY}-test-event-{i:05}.dng" for i in range(1, 5)])
        self.assertEqual({p.read_bytes() for p in self.dngs()},
                         {b"DNG:" + p.read_bytes() for p in sources.values()})
        self.assertFalse((self.dest / DAY / "DNG" / ".incoming").exists())
        self.assertEqual(self.snapshot_card(), before)

    def test_failed_and_invalid_conversions_retry_only_pending_formats(self):
        sources = self.mixed()
        before = self.snapshot_card()
        self.run_import(code=2, env={"TEST_FAIL_FORMATS": "CR2", "TEST_PARTIAL_FORMATS": "CR3"})
        self.assertEqual(len(self.dngs()), 2)
        for ext in ("NEF", "CRW"):
            self.assertTrue((self.dest / DAY / (ext + ".zip")).exists())
        for ext in ("CR2", "CR3"):
            self.assertTrue((self.dest / DAY / ext / ".incoming" / ".event").exists())
            self.assertFalse((self.dest / DAY / (ext + ".zip")).exists())
        self.assertFalse(list((self.dest / DAY / "DNG" / ".incoming").rglob("*.dng")))
        self.run_import()
        conversions = self.records(self.convert_log)
        self.assertEqual(len(conversions), 6)
        self.assertEqual([Path(c["files"][0]).suffix.upper() for c in conversions[4:]],
                         [".CR2", ".CR3"])
        self.assertEqual({p.read_bytes() for p in self.dngs()},
                         {b"DNG:" + p.read_bytes() for p in sources.values()})
        self.assertEqual(self.snapshot_card(), before)

    def test_skip_dng_still_renames_all_raws_and_jpeg_without_compression(self):
        self.mixed()
        self.raw("jpg", payload="jpeg")
        before = self.snapshot_card()
        self.run_import("-SkipDng", env={"DNG_CONVERTER": str(self.root / "missing")})
        for ext in (*FORMATS, "JPG"):
            folder = self.dest / DAY / ext
            photos = [p for p in folder.iterdir() if p.is_file()]
            self.assertEqual(len(photos), 1)
            self.assertEqual(photos[0].stem, STEM)
            self.assertFalse((folder / ".incoming").exists())
        self.assertFalse(list(self.dest.rglob("*.zip")))
        self.assertEqual(self.records(self.convert_log), [])
        self.assertEqual(self.snapshot_card(), before)

    def test_legacy_compression_switch_disables_all_formats_and_options_survive(self):
        self.mixed()
        self.run_import(env={"PHOTO_COMPRESS_NEF": "FaLsE", "DNG_OPTS": "-u -p0"})
        self.assertFalse(list(self.dest.rglob("*.zip")))
        self.assertEqual(len(self.dngs()), 4)
        for ext in FORMATS:
            self.assertTrue((self.dest / DAY / ext).is_dir())
        for call in self.records(self.convert_log):
            self.assertEqual(call["args"][:2], ["-u", "-p0"])

    def test_pending_event_is_checked_before_copy_for_every_format(self):
        self.mixed()
        before = self.snapshot_card()
        for ext in FORMATS:
            with self.subTest(format=ext):
                incoming = self.dest / DAY / ext / ".incoming"
                incoming.mkdir(parents=True)
                (incoming / ".event").write_text("pending-event\n")
                result = self.run_import(code=1)
                self.assertIn("pending-event", result.stderr)
                self.assertEqual(list(incoming.iterdir()), [incoming / ".event"])
                self.assertFalse(any(self.dest.rglob("IMG_0001.*")))
                shutil.rmtree(self.dest / DAY)
        self.assertEqual(self.records(self.convert_log), [])
        self.assertEqual(self.snapshot_card(), before)

    def test_corrupt_archives_keep_all_incoming_raws_for_retry(self):
        self.mixed()
        before = self.snapshot_card()
        day = self.dest / DAY
        day.mkdir()
        for ext in FORMATS:
            (day / (ext + ".zip")).write_bytes(b"broken archive")
        result = self.run_import(code=2)
        for ext in FORMATS:
            self.assertIn(f"could not unpack {DAY}/{ext}.zip", result.stderr)
            self.assertEqual((day / (ext + ".zip")).read_bytes(), b"broken archive")
            self.assertTrue((day / ext / ".incoming" / ".event").exists())
        self.assertEqual(self.records(self.convert_log), [])
        self.assertEqual(self.snapshot_card(), before)

    def test_dry_run_changes_neither_card_nor_destination(self):
        self.mixed()
        before = self.snapshot_card()
        result = self.run_import("-DryRun")
        for ext in FORMATS:
            self.assertIn(f"{DAY}/{ext}/", result.stdout)
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertEqual(self.snapshot_card(), before)
        self.assertEqual(self.records(self.convert_log), [])

    def test_missing_capture_date_uses_date_override_for_name_and_copyright(self):
        self.raw("CR3", capture="-")
        self.run_import("-Date", "20270102", "-CopyrightOwner", "Owner")
        self.assertEqual([p.name for p in self.dngs("20270102")],
                         ["20270102-test-event-00001.dng"])
        rights = [a for a in self.records(self.exif_log)
                  if "-MWG:Copyright=© 2027 Owner" in a]
        self.assertEqual(len(rights), 1)
        with zipfile.ZipFile(self.dest / "20270102" / "CR3.zip") as archive:
            self.assertEqual(archive.namelist(), ["CR3/IMG_0001.CR3"])


if __name__ == "__main__":
    unittest.main()
