import shutil
import subprocess
import os
import select
import tempfile
import time
import unittest
import zipfile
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


CONVERTED_RAW_TYPES = "3FR DCR DCS DRF ERF FFF IIQ KDC MEF MOS MRW PEF RAW RWL SRW".split()
UNCONVERTED_RAW_TYPES = "BAY CAP CS1 DC2 EIP GPR J6I K25 KC2 MDC MFW ORI PTX PXN RWZ STI X3F".split()


@unittest.skipUnless(
    BASH and shutil.which("zip") and shutil.which("unzip"),
    "bash, zip and unzip are required",
)
class ImportCr2ConversionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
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
            "log = os.environ.get('EXIFTOOL_LOG')\n"
            "if log and '-common_args' in args:\n"
            " open(log, 'a').write(' '.join(args) + '\\n' + "
            "pathlib.Path(args[args.index('-@') + 1]).read_text() + '--\\n')\n"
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
            "TMPDIR": str(root),
        })
        env.pop("PHOTO_COMPRESS_NEF", None)
        env.pop("PHOTO_COMPRESS_RAW", None)
        self.card, self.dcim, self.destination, self.env = card, dcim, destination, env

    def run_import(self, *args, expected=0):
        result = subprocess.run(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(self.card),
             "-d", str(self.destination), *args],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def archive(self, ext):
        return self.destination / "20261017" / f"{ext}.zip"

    def contents(self, ext):
        with zipfile.ZipFile(self.archive(ext)) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    def test_eject_before_conversion_and_import_replacement(self):
        fake_bin = Path(self.env["DNG_CONVERTER"]).parent
        log = fake_bin / "order"
        diskutil = fake_bin / "diskutil"
        diskutil.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, shutil, sys\n"
            f"pathlib.Path({str(log)!r}).open('a').write('eject\\n')\n"
            "shutil.rmtree(sys.argv[2])\n"
        )
        diskutil.chmod(0o755)
        converter = Path(self.env["DNG_CONVERTER"])
        text = converter.read_text()
        text = text.replace(
            "args = sys.argv[1:]\n",
            f"log = pathlib.Path({str(log)!r})\n"
            "log.open('a').write('convert\\n')\n"
            f"card = pathlib.Path({str(self.dcim)!r})\n"
            "if log.read_text().count('convert') == 1:\n"
            " card.mkdir(parents=True)\n"
            " (card / 'IMG_0002.CR2').write_bytes(b'other raw')\n"
            "args = sys.argv[1:]\n",
        )
        converter.write_text(text)
        result = self.run_import("-x", "-F")
        self.assertEqual(log.read_text().splitlines(), ["eject", "convert", "eject", "convert"])
        self.assertIn("Checking replacement card", result.stdout)
        self.assertEqual(len(list((self.destination / "20261017/DNG").glob("*.dng"))), 2)

    def test_eject_is_skipped_for_dry_run_and_copy_failure(self):
        fake_bin = Path(self.env["DNG_CONVERTER"]).parent
        marker = fake_bin / "ejected"
        diskutil = fake_bin / "diskutil"
        diskutil.write_text(f"#!/bin/sh\ntouch {marker}\n")
        diskutil.chmod(0o755)
        self.run_import("-x", "-n")
        self.assertFalse(marker.exists())
        cp = fake_bin / "cp"
        cp.write_text("#!/bin/sh\nexit 1\n")
        cp.chmod(0o755)
        result = self.run_import("-x", expected=2)
        self.assertIn("FAIL  copy", result.stderr)
        self.assertFalse(marker.exists())
        self.assertTrue(self.card.exists())

    def test_wait_for_card_is_optional_and_quit_is_respected(self):
        fake_bin = Path(self.env["DNG_CONVERTER"]).parent
        diskutil = fake_bin / "diskutil"
        diskutil.write_text("#!/bin/sh\nexit 0\n")
        diskutil.chmod(0o755)
        result = subprocess.run(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(self.card),
             "-d", str(self.destination), "-x", "-w", "-k", "-S"],
            input="q\n", capture_output=True, text=True, env=self.env, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("press Enter", result.stdout)
        self.assertNotIn("Checking replacement card", result.stdout)
        result = subprocess.run(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(self.card),
             "-d", str(self.destination), "-x", "-w", "-k", "-F"],
            input="\n", capture_output=True, text=True, env=self.env, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Checking replacement card", result.stdout)
        self.assertIn("Nothing new to import.", result.stdout)
        self.assertEqual(result.stdout.count("Copied "), 1)

    def test_failed_eject_does_not_repeat_an_unchanged_forced_import(self):
        fake_bin = Path(self.env["DNG_CONVERTER"]).parent
        diskutil = fake_bin / "diskutil"
        diskutil.write_text("#!/bin/sh\nexit 1\n")
        diskutil.chmod(0o755)
        result = self.run_import("-x", "-k", "-F")
        self.assertIn("eject it in Finder before switching", result.stdout)
        self.assertIn("Nothing new to import.", result.stdout)
        self.assertEqual(result.stdout.count("Copied "), 1)

    @unittest.skipIf(os.name == "nt", "select on pipes requires Unix")
    def test_timestamped_wait_shows_prompt_before_input(self):
        diskutil = Path(self.env["DNG_CONVERTER"]).parent / "diskutil"
        diskutil.write_text("#!/bin/sh\nexit 0\n")
        diskutil.chmod(0o755)
        process = subprocess.Popen(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(self.card),
             "-d", str(self.destination), "-x", "-w", "-k", "-S"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env,
        )
        try:
            output = b""
            deadline = time.monotonic() + 30
            while b"press Enter" not in output and time.monotonic() < deadline:
                ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
                if not ready:
                    break
                chunk = os.read(process.stdout.fileno(), 4096)
                if not chunk:
                    break
                output += chunk
            self.assertIn(b"press Enter", output)
            remaining, _ = process.communicate(b"q\n", timeout=30)
            self.assertEqual(process.returncode, 0, (output + remaining).decode(errors="replace"))
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()

    def test_auto_detects_replacement_at_a_different_mount_point(self):
        root = self.card.parent
        volumes = root / "volumes"
        volumes.mkdir()
        self.card.rename(volumes / "first")
        fake_bin = Path(self.env["DNG_CONVERTER"]).parent
        diskutil = fake_bin / "diskutil"
        diskutil.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, shutil, sys\n"
            "card = pathlib.Path(sys.argv[2])\n"
            "shutil.rmtree(card)\n"
            "if card.name == 'first':\n"
            " next_card = card.parent / 'second' / 'DCIM'\n"
            " next_card.mkdir(parents=True)\n"
            " (next_card / 'other.X3F').write_bytes(b'other')\n"
        )
        diskutil.chmod(0o755)
        self.env["VOLUMES_DIR"] = str(volumes)
        result = subprocess.run(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-d", str(self.destination),
             "-x", "-k"], capture_output=True, text=True, env=self.env, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"Checking replacement card: {volumes / 'second'}", result.stdout)
        self.assertEqual((self.destination / "20261017/X3F/other.X3F").read_bytes(), b"other")
        (volumes / "first/DCIM").mkdir(parents=True)
        (volumes / "first/DCIM/first.X3F").write_bytes(b"first")
        (volumes / "unrelated/DCIM").mkdir(parents=True)
        (volumes / "unrelated/DCIM/leave.X3F").write_bytes(b"unrelated")
        second_dest = root / "second-destination"
        second_dest.mkdir()
        result = subprocess.run(
            [BASH, str(IMPORT_SCRIPT), "-e", "Event", "-s", str(volumes / "first"),
             "-d", str(second_dest), "-x", "-k"],
            capture_output=True, text=True, env=self.env, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"Checking replacement card: {volumes / 'second'}", result.stdout)
        self.assertEqual((second_dest / "20261017/X3F/other.X3F").read_bytes(), b"other")
        self.assertFalse((second_dest / "20261017/X3F/leave.X3F").exists())

    def test_cr2_and_generic_raw_archive_repeated_imports_and_dng_exclusion(self):
        (self.dcim / "photo.X3f").write_bytes(b"sony one")
        (self.dcim / "image.dNg").write_bytes(b"original dng")
        day = self.destination / "20261017"
        (day / "X3F").mkdir(parents=True)
        (day / "X3F" / "keep.DnG").write_bytes(b"sony one")
        (day / "X3F" / "link.X3F").symlink_to(self.dcim / "photo.X3f")
        self.run_import()
        self.assertEqual(list(self.contents("CR2").values()), [b"cr2 image"])
        self.assertEqual(list(self.contents("X3F").values()), [b"sony one"])
        self.assertEqual((day / "X3F" / "keep.DnG").read_bytes(), b"sony one")
        self.assertTrue((day / "X3F" / "link.X3F").is_symlink())
        self.assertEqual(
            (day / "DNG" / "2026101710184512-Canon-EOS-5D.dNg").read_bytes(), b"original dng")
        self.assertFalse((day / "DNG" / "image.dNg").exists())
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 1)
        # -z restores previous ZIPs for duplicate checks, while leaving them intact.
        (day / "X3F" / "link.X3F").unlink()
        (self.dcim / "other.X3F").write_bytes(b"sony one")
        (self.dcim / "new.x3f").write_bytes(b"sony two")
        self.run_import("-z", "-F")
        self.assertEqual(len(list((day / "X3F").glob("*.[xX]3[fF]"))), 2)
        self.assertEqual(len(self.contents("X3F")), 1)
        self.run_import("-F")
        self.assertEqual(set(self.contents("X3F").values()), {b"sony one", b"sony two"})
        self.assertEqual(list(self.contents("CR2").values()), [b"cr2 image"])
        self.assertEqual((day / "X3F" / "keep.DnG").read_bytes(), b"sony one")

    def test_recognized_extension_list_and_unknown_files(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        types = (
            "3FR ARW BAY CAP CR2 CR3 CRW CS1 DC2 DCR DCS DRF EIP ERF FFF GPR IIQ J6I K25 KC2 KDC "
            "MDC MEF MFW MOS MRW NEF NRW ORF ORI PEF PTX PXN RAF RAW RWL RW2 RWZ SR2 SRF SRW STI X3F"
        ).split()
        for ext in types:
            (self.dcim / f"photo.{ext.lower()}").write_bytes(ext.encode())
        (self.dcim / "photo.unknown").write_bytes(b"unknown")
        self.run_import()
        for ext in types:
            with self.subTest(ext=ext):
                self.assertIn(ext.encode(), self.contents(ext).values())
        self.assertFalse(self.archive("UNKNOWN").exists())

    def test_environment_precedence_and_legacy_fallback(self):
        self.env["PHOTO_COMPRESS_NEF"] = "0"
        self.env["PHOTO_COMPRESS_RAW"] = ""
        self.run_import()
        self.assertFalse(self.archive("CR2").exists())
        self.env["PHOTO_COMPRESS_RAW"] = "1"
        (self.dcim / "extra.X3F").write_bytes(b"x3f")
        self.run_import()
        self.assertTrue(self.archive("CR2").exists())
        self.assertTrue(self.archive("X3F").exists())

    def test_existing_archive_collision_is_merged_without_overwrite(self):
        (self.dcim / "old.x3f").write_bytes(b"archived")
        (self.dcim / "photo.nef").write_bytes(b"nef")
        self.run_import()
        self.assertEqual(list(self.contents("NEF").values()), [b"nef"])
        raw = self.archive("X3F").parent / "X3F"
        raw.mkdir()
        (raw / "old.x3f").write_bytes(b"local")
        (self.dcim / "new.x3f").write_bytes(b"new")
        self.run_import()
        self.assertEqual(set(self.contents("X3F").values()), {b"archived", b"local", b"new"})

    def test_zip_failure_keeps_files_and_previous_archive(self):
        (self.dcim / "old.x3f").write_bytes(b"original")
        self.run_import()
        archive = self.archive("X3F")
        before = archive.read_bytes()
        (self.dcim / "new.x3f").write_bytes(b"new")
        fake_zip = Path(self.env["DNG_CONVERTER"]).parent / "zip"
        fake_zip.write_text("#!/bin/sh\nexit 1\n")
        fake_zip.chmod(0o755)
        self.run_import(expected=2)
        self.assertEqual(archive.read_bytes(), before)
        raw = archive.parent / "X3F"
        self.assertEqual((raw / "old.x3f").read_bytes(), b"original")
        self.assertEqual((raw / "new.x3f").read_bytes(), b"new")

    def test_archive_symlink_is_not_followed(self):
        archive = self.archive("CR2")
        archive.parent.mkdir(parents=True)
        external = archive.parent / "valuable"
        external.write_bytes(b"valuable")
        archive.symlink_to(external)
        self.run_import(expected=2)
        self.assertTrue(archive.is_symlink())
        self.assertEqual(external.read_bytes(), b"valuable")

    def test_date_symlink_does_not_modify_external_directory(self):
        external = self.card.parent / "outside"
        (external / "X3F").mkdir(parents=True)
        original = external / "X3F" / "existing.x3f"
        original.write_bytes(b"outside")
        (self.destination / "20261017").symlink_to(external, target_is_directory=True)
        (self.dcim / "new.x3f").write_bytes(b"new")
        self.run_import(expected=2)
        self.assertEqual(original.read_bytes(), b"outside")
        self.assertEqual(sorted(p.name for p in external.iterdir()), ["X3F"])
        self.assertEqual(sorted(p.name for p in (external / "X3F").iterdir()), ["existing.x3f"])

    def test_raw_incoming_symlinks_are_never_followed_without_archives(self):
        day = self.destination / "20261017"
        external = self.card.parent / "outside"
        external.mkdir()
        sentinel = external / "keep"
        sentinel.write_bytes(b"outside")
        for ext in ("NEF", "CR2", "CR3", "CRW", "RAF", "RW2", "ORF", "NRW", "SR2", "SRF", "ARW"):
            (day / ext).mkdir(parents=True)
            (day / ext / ".incoming").symlink_to(external, target_is_directory=True)
        (self.dcim / "new.nef").write_bytes(b"nef")
        self.run_import(expected=2)
        self.assertEqual(sentinel.read_bytes(), b"outside")
        self.assertEqual([p.name for p in external.iterdir()], ["keep"])
        for ext in ("NEF", "CR2", "CR3", "CRW", "RAF", "RW2", "ORF", "NRW", "SR2", "SRF", "ARW"):
            self.assertTrue((day / ext / ".incoming").is_symlink())
            self.assertFalse(self.archive(ext).exists())

    def test_failed_conversion_remains_uncompressed(self):
        Path(self.env["DNG_CONVERTER"]).write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "CR2" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.CR2"))), 1)
        self.assertFalse(self.archive("CR2").exists())

    def test_bad_archive_preserved_and_import_fails(self):
        self.archive("CR2").parent.mkdir(parents=True)
        self.archive("CR2").write_bytes(b"broken")
        self.run_import("-z", expected=2)
        self.assertEqual(self.archive("CR2").read_bytes(), b"broken")
        self.assertEqual((self.dcim / "IMG_0001.CR2").read_bytes(), b"cr2 image")

    def test_newline_and_stale_temp_files_are_not_deleted(self):
        day = self.destination / "20261017"
        raw = day / "X3F"
        raw.mkdir(parents=True)
        (raw / "bad\nname.X3F").write_bytes(b"bad")
        (day / ".X3F.tmp.zip").write_bytes(b"user data")
        (self.dcim / "new.x3f").write_bytes(b"new")
        self.run_import(expected=2)
        self.assertEqual((raw / "bad\nname.X3F").read_bytes(), b"bad")
        self.assertEqual((raw / "new.x3f").read_bytes(), b"new")
        self.assertEqual((day / ".X3F.tmp.zip").read_bytes(), b"user data")
        self.assertFalse(self.archive("X3F").exists())

    def test_cr3_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "IMG_0002.CR3").write_bytes(b"cr3 image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("CR3").values()), [b"cr3 image"])
        self.assertFalse((day / "CR3").exists())
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"cr3 image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("CR3").values()), [b"cr3 image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_cr3_failed_conversion_remains_uncompressed(self):
        (self.dcim / "IMG_0002.CR3").write_bytes(b"cr3 image")
        Path(self.env["DNG_CONVERTER"]).write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "CR3" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.CR3"))), 1)
        self.assertFalse(self.archive("CR3").exists())

    def test_crw_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "IMG_0003.CRW").write_bytes(b"crw image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("CRW").values()), [b"crw image"])
        self.assertFalse((day / "CRW").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"crw image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("CRW").values()), [b"crw image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_crw_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "IMG_0003.CRW").write_bytes(b"crw image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "CRW" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.CRW"))), 1)
        self.assertFalse(self.archive("CRW").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("CRW").values()), [b"crw image"])
        self.assertFalse(pending.exists())

    def test_raf_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "DSCF0004.RAF").write_bytes(b"raf image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("RAF").values()), [b"raf image"])
        self.assertFalse((day / "RAF").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"raf image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("RAF").values()), [b"raf image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_raf_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "DSCF0004.RAF").write_bytes(b"raf image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "RAF" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.RAF"))), 1)
        self.assertFalse(self.archive("RAF").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("RAF").values()), [b"raf image"])
        self.assertFalse(pending.exists())

    def test_raf_dry_run_mentions_raf(self):
        (self.dcim / "DSCF0004.RAF").write_bytes(b"raf image")
        result = self.run_import("-n")
        self.assertIn("RAFs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "RAF").exists())

    def test_rw2_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "P1000004.RW2").write_bytes(b"rw2 image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("RW2").values()), [b"rw2 image"])
        self.assertFalse((day / "RW2").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"rw2 image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("RW2").values()), [b"rw2 image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_rw2_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "P1000004.RW2").write_bytes(b"rw2 image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "RW2" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.RW2"))), 1)
        self.assertFalse(self.archive("RW2").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("RW2").values()), [b"rw2 image"])
        self.assertFalse(pending.exists())

    def test_rw2_dry_run_mentions_rw2(self):
        (self.dcim / "P1000004.RW2").write_bytes(b"rw2 image")
        result = self.run_import("-n")
        self.assertIn("RW2s", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "RW2").exists())

    def test_orf_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "P2100004.ORF").write_bytes(b"orf image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("ORF").values()), [b"orf image"])
        self.assertFalse((day / "ORF").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"orf image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("ORF").values()), [b"orf image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_orf_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "P2100004.ORF").write_bytes(b"orf image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "ORF" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.ORF"))), 1)
        self.assertFalse(self.archive("ORF").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("ORF").values()), [b"orf image"])
        self.assertFalse(pending.exists())

    def test_orf_dry_run_mentions_orf(self):
        (self.dcim / "P2100004.ORF").write_bytes(b"orf image")
        result = self.run_import("-n")
        self.assertIn("ORFs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "ORF").exists())

    def test_nrw_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "DSCN0004.NRW").write_bytes(b"nrw image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("NRW").values()), [b"nrw image"])
        self.assertFalse((day / "NRW").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"nrw image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("NRW").values()), [b"nrw image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_nrw_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "DSCN0004.NRW").write_bytes(b"nrw image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "NRW" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.NRW"))), 1)
        self.assertFalse(self.archive("NRW").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("NRW").values()), [b"nrw image"])
        self.assertFalse(pending.exists())

    def test_nrw_dry_run_mentions_nrw(self):
        (self.dcim / "DSCN0004.NRW").write_bytes(b"nrw image")
        result = self.run_import("-n")
        self.assertIn("NRWs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "NRW").exists())

    def test_sr2_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "DSC00004.SR2").write_bytes(b"sr2 image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("SR2").values()), [b"sr2 image"])
        self.assertFalse((day / "SR2").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"sr2 image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("SR2").values()), [b"sr2 image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_sr2_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "DSC00004.SR2").write_bytes(b"sr2 image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "SR2" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.SR2"))), 1)
        self.assertFalse(self.archive("SR2").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("SR2").values()), [b"sr2 image"])
        self.assertFalse(pending.exists())

    def test_sr2_dry_run_mentions_sr2(self):
        (self.dcim / "DSC00004.SR2").write_bytes(b"sr2 image")
        result = self.run_import("-n")
        self.assertIn("SR2s", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "SR2").exists())

    def test_srf_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "DSC00004.SRF").write_bytes(b"srf image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("SRF").values()), [b"srf image"])
        self.assertFalse((day / "SRF").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"cr2 image", b"srf image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("SRF").values()), [b"srf image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_srf_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "DSC00004.SRF").write_bytes(b"srf image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "SRF" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.SRF"))), 1)
        self.assertFalse(self.archive("SRF").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("SRF").values()), [b"srf image"])
        self.assertFalse(pending.exists())

    def test_srf_dry_run_mentions_srf(self):
        (self.dcim / "DSC00004.SRF").write_bytes(b"srf image")
        result = self.run_import("-n")
        self.assertIn("SRFs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "SRF").exists())

    def test_arw_converts_to_dng_and_is_archived_like_cr2(self):
        (self.dcim / "DSC00004.ARW").write_bytes(b"arw image")
        self.run_import()
        day = self.destination / "20261017"
        self.assertEqual(list(self.contents("ARW").values()), [b"arw image"])
        self.assertFalse((day / "ARW").exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            [b"arw image", b"cr2 image"],
        )
        self.run_import("-F")
        self.assertEqual(list(self.contents("ARW").values()), [b"arw image"])
        self.assertEqual(len(list((day / "DNG").glob("*.dng"))), 2)

    def test_arw_failed_conversion_remains_uncompressed_and_resumes(self):
        (self.dcim / "DSC00004.ARW").write_bytes(b"arw image")
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        self.run_import(expected=2)
        pending = self.destination / "20261017" / "ARW" / ".incoming"
        self.assertEqual(len(list(pending.glob("*.ARW"))), 1)
        self.assertFalse(self.archive("ARW").exists())
        converter.write_text(working)
        self.run_import()
        self.assertEqual(list(self.contents("ARW").values()), [b"arw image"])
        self.assertFalse(pending.exists())

    def test_arw_dry_run_mentions_arw(self):
        (self.dcim / "DSC00004.ARW").write_bytes(b"arw image")
        result = self.run_import("-n")
        self.assertIn("ARWs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "ARW").exists())

    def test_additional_raw_formats_convert_to_dng_and_are_archived(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        day = self.destination / "20261017"
        for ext in CONVERTED_RAW_TYPES:
            (self.dcim / f"DSC00004.{ext.lower()}").write_bytes(f"{ext} image".encode())
        self.run_import()
        for ext in CONVERTED_RAW_TYPES:
            with self.subTest(ext=ext):
                self.assertEqual(list(self.contents(ext).values()), [f"{ext} image".encode()])
                self.assertTrue(next(iter(self.contents(ext))).startswith(f"{ext}/2026101710184512-Canon-EOS-5D"))
                self.assertFalse((day / ext).exists())
        self.assertEqual(
            sorted(p.read_bytes() for p in (day / "DNG").glob("*.dng")),
            sorted(f"{ext} image".encode() for ext in CONVERTED_RAW_TYPES),
        )

    def test_additional_raw_formats_failed_conversion_remains_uncompressed_and_resumes(self):
        converter = Path(self.env["DNG_CONVERTER"])
        working = converter.read_text()
        converter.write_text("#!/bin/sh\nexit 1\n")
        for ext in CONVERTED_RAW_TYPES:
            (self.dcim / f"DSC00004.{ext.upper()}").write_bytes(f"{ext} image".encode())
        self.run_import(expected=2)
        for ext in CONVERTED_RAW_TYPES:
            with self.subTest(ext=ext):
                pending = self.destination / "20261017" / ext / ".incoming"
                self.assertEqual(len(list(pending.glob(f"*.{ext}"))), 1)
                self.assertFalse(self.archive(ext).exists())
        converter.write_text(working)
        self.run_import()
        for ext in CONVERTED_RAW_TYPES:
            with self.subTest(ext=ext):
                self.assertEqual(list(self.contents(ext).values()), [f"{ext} image".encode()])
                self.assertFalse((self.destination / "20261017" / ext / ".incoming").exists())

    def test_additional_raw_formats_dry_run_mentions_them(self):
        (self.dcim / "DSC00004.MEF").write_bytes(b"mef image")
        result = self.run_import("-n")
        output = result.stdout + result.stderr
        for ext in CONVERTED_RAW_TYPES:
            self.assertIn(f"{ext}s", output)
        self.assertFalse((self.destination / "20261017" / "MEF").exists())

    def test_formats_adobe_cannot_convert_are_archived_without_rename_or_conversion(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        day = self.destination / "20261017"
        for ext in UNCONVERTED_RAW_TYPES:
            (self.dcim / f"DSC00004.{ext.lower()}").write_bytes(f"{ext} image".encode())
        self.run_import()
        for ext in UNCONVERTED_RAW_TYPES:
            with self.subTest(ext=ext):
                self.assertEqual(self.contents(ext), {f"{ext}/DSC00004.{ext.lower()}": f"{ext} image".encode()})
        self.assertEqual(list((day / "DNG").glob("*")), [])

    def test_crw_dry_run_mentions_crw(self):
        (self.dcim / "IMG_0003.CRW").write_bytes(b"crw image")
        result = self.run_import("-n")
        self.assertIn("CRWs", result.stdout + result.stderr)
        self.assertFalse((self.destination / "20261017" / "CRW").exists())

    def stamp_log(self, *args, **env):
        log = Path(self.tmp.name) / "exiftool.log"
        log.unlink(missing_ok=True)
        self.env.pop("PHOTO_COPYRIGHT_OWNER", None)
        self.env.pop("PHOTO_PHOTOGRAPHER", None)
        self.env.pop("PHOTO_KEYWORDS", None)
        for name in ("PHOTO_CONTACT_EMAIL", "PHOTO_CONTACT_PHONE", "PHOTO_CONTACT_WEBSITE"):
            self.env.pop(name, None)
        self.env.update({"EXIFTOOL_LOG": str(log), **env})
        self.run_import(*args)
        return log.read_text() if log.exists() else ""

    def test_photographer_option_is_written_as_keyword(self):
        text = self.stamp_log("-c", "Studio", "-p", "Jane Doe")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", text)
        self.assertIn("-MWG:Creator=Studio", text)
        self.assertNotIn("Creator=Jane Doe", text)
        self.assertIn("-MWG:Copyright=\u00a9 2026 Studio", text)

    def test_photographer_environment_default_and_option_override(self):
        text = self.stamp_log(PHOTO_PHOTOGRAPHER="Env Person")
        self.assertIn("-MWG:Keywords+=photographer=Env Person", text)
        self.assertNotIn("-MWG:Creator", text)
        self.assertNotIn("-MWG:Copyright=", text)
        self.assertNotIn("xmpRights:Marked", text)
        self.destination.joinpath(".photo-import-manifest.tsv").unlink()
        shutil.rmtree(self.destination / "20261017")
        text = self.stamp_log("-p", "Option Person", PHOTO_PHOTOGRAPHER="Env Person")
        self.assertIn("-MWG:Keywords+=photographer=Option Person", text)
        self.assertNotIn("Env Person", text)

    def test_copyright_owner_without_photographer_adds_no_keyword(self):
        text = self.stamp_log("-c", "Studio")
        self.assertIn("-MWG:Creator=Studio", text)
        self.assertNotIn("Keywords", text)

    def test_no_rights_written_without_owner_or_photographer(self):
        self.env.pop("PHOTO_PHOTOGRAPHER", None)
        self.env.pop("PHOTO_COPYRIGHT_OWNER", None)
        self.assertEqual(self.stamp_log(), "")

    def test_keywords_option_is_written_to_each_dng(self):
        text = self.stamp_log("-K", "wedding, Detroit,,wedding,2026 summer")
        for keyword in ("wedding", "Detroit", "2026 summer"):
            self.assertIn(f"-MWG:Keywords+={keyword}", text)
        self.assertEqual(text.count("-MWG:Keywords+=wedding"), 1)
        self.assertNotIn("-MWG:Creator", text)
        self.assertNotIn("-MWG:Copyright=", text)

    def test_keywords_option_can_be_repeated(self):
        text = self.stamp_log("-K", "wedding", "-K", "Detroit,Riverwalk")
        for keyword in ("wedding", "Detroit", "Riverwalk"):
            self.assertIn(f"-MWG:Keywords+={keyword}", text)

    def test_keywords_environment_default_and_option_override(self):
        text = self.stamp_log(PHOTO_KEYWORDS="env-one,env-two")
        self.assertIn("-MWG:Keywords+=env-one", text)
        self.assertIn("-MWG:Keywords+=env-two", text)
        self.destination.joinpath(".photo-import-manifest.tsv").unlink()
        shutil.rmtree(self.destination / "20261017")
        text = self.stamp_log("-K", "option-one", PHOTO_KEYWORDS="env-one,env-two")
        self.assertIn("-MWG:Keywords+=option-one", text)
        self.assertNotIn("env-", text)

    def test_keywords_are_combined_with_photographer_and_copyright(self):
        text = self.stamp_log("-c", "Studio", "-p", "Jane Doe", "-K", "wedding")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", text)
        self.assertIn("-MWG:Keywords+=wedding", text)
        self.assertIn("-MWG:Creator=Studio", text)

    def test_blank_keywords_write_nothing(self):
        self.assertEqual(self.stamp_log("-K", " , "), "")

    def test_keywords_are_not_written_with_k(self):
        self.assertEqual(self.stamp_log("-k", "-K", "wedding"), "")
    def test_caption_option_is_written_as_description(self):
        text = self.stamp_log("-C", "Opening ceremony")
        self.assertIn("-MWG:Description=Opening ceremony", text)
        self.assertNotIn("-MWG:Creator", text)
        self.assertNotIn("Keywords", text)

    def test_caption_with_other_rights_and_leading_dash(self):
        text = self.stamp_log("-c", "Studio", "-p", "Jane Doe", "-C", "-Day one, \"quoted\"")
        self.assertIn("-MWG:Description=-Day one, \"quoted\"", text)
        self.assertIn("-MWG:Creator=Studio", text)
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", text)

    def test_caption_is_written_to_imported_dng(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        (self.dcim / "image.DNG").write_bytes(b"original dng")
        text = self.stamp_log("-C", "Opening ceremony")
        self.assertIn("-MWG:Description=Opening ceremony", text)
        self.assertIn("2026101710184512-Canon-EOS-5D.DNG", text)

    def test_caption_is_not_written_with_k(self):
        self.assertEqual(self.stamp_log("-k", "-C", "Opening ceremony"), "")

    def test_caption_is_shown_in_settings(self):
        result = self.run_import("-n", "-C", "Opening ceremony")
        self.assertIn("Caption: Opening ceremony", result.stdout)

    def test_contact_options_are_written_as_creator_contact_info(self):
        text = self.stamp_log("-E", "me@example.com", "-T", "+1 313 555 0100", "-W", "https://example.com")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=me@example.com", text)
        self.assertIn("-XMP-iptcCore:CreatorWorkTelephone=+1 313 555 0100", text)
        self.assertIn("-XMP-iptcCore:CreatorWorkURL=https://example.com", text)
        self.assertNotIn("-MWG:Creator", text)
        self.assertNotIn("Keywords", text)

    def test_contact_environment_defaults_and_option_override(self):
        text = self.stamp_log(PHOTO_CONTACT_EMAIL="env@example.com", PHOTO_CONTACT_PHONE="111",
                              PHOTO_CONTACT_WEBSITE="https://env.example.com")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=env@example.com", text)
        self.assertIn("-XMP-iptcCore:CreatorWorkTelephone=111", text)
        self.assertIn("-XMP-iptcCore:CreatorWorkURL=https://env.example.com", text)
        self.destination.joinpath(".photo-import-manifest.tsv").unlink()
        shutil.rmtree(self.destination / "20261017")
        text = self.stamp_log("-E", "opt@example.com", PHOTO_CONTACT_EMAIL="env@example.com")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=opt@example.com", text)
        self.assertNotIn("env@example.com", text)

    def test_contact_email_alone_writes_only_the_email(self):
        text = self.stamp_log("-E", "me@example.com")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=me@example.com", text)
        self.assertNotIn("CreatorWorkTelephone", text)
        self.assertNotIn("CreatorWorkURL", text)

    def test_contact_is_written_to_imported_dng(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        (self.dcim / "image.DNG").write_bytes(b"original dng")
        text = self.stamp_log("-W", "https://example.com")
        self.assertIn("-XMP-iptcCore:CreatorWorkURL=https://example.com", text)
        self.assertIn("2026101710184512-Canon-EOS-5D.DNG", text)

    def test_contact_is_not_written_with_k(self):
        self.assertEqual(self.stamp_log("-k", "-E", "me@example.com"), "")

    def test_contact_is_shown_in_settings(self):
        result = self.run_import("-n", "-E", "me@example.com", "-T", "555", "-W", "example.com")
        self.assertIn("Contact: email me@example.com", result.stdout)
        self.assertIn("Contact: phone 555", result.stdout)
        self.assertIn("Contact: website example.com", result.stdout)

    def test_imported_dng_is_renamed_like_other_raws_and_tagged(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        (self.dcim / "image.DNG").write_bytes(b"original dng")
        text = self.stamp_log("-c", "Studio", "-p", "Jane Doe")
        dng = self.destination / "20261017" / "DNG"
        self.assertEqual(
            [p.name for p in dng.iterdir()], ["2026101710184512-Canon-EOS-5D.DNG"])
        self.assertFalse((dng / ".incoming").exists())
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", text)
        self.assertIn("-MWG:Creator=Studio", text)
        self.assertIn("-MWG:Copyright=\u00a9 2026 Studio", text)
        self.assertIn(str(dng / ".incoming" / "2026101710184512-Canon-EOS-5D.DNG"), text)

    def test_imported_dng_is_not_tagged_or_converted_with_k(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        (self.dcim / "image.dng").write_bytes(b"original dng")
        text = self.stamp_log("-k", "-c", "Studio", "-p", "Jane Doe")
        self.assertEqual(text, "")
        self.assertTrue(
            (self.destination / "20261017" / "DNG" / "2026101710184512-Canon-EOS-5D.dng").exists())

    def test_imported_dng_duplicate_is_dropped_and_resume_files_it(self):
        (self.dcim / "IMG_0001.CR2").unlink()
        (self.dcim / "image.dng").write_bytes(b"original dng")
        self.run_import()
        (self.dcim / "copy.dng").write_bytes(b"original dng")
        self.run_import("-F")
        dng = self.destination / "20261017" / "DNG"
        self.assertEqual(len(list(dng.glob("*.dng"))), 1)
        pending = dng / ".incoming"
        pending.mkdir()
        (pending / "left.dng").write_bytes(b"left over")
        self.run_import()
        self.assertEqual(len(list(dng.glob("*.dng"))), 2)
        self.assertFalse(pending.exists())

    def test_k_restores_archive_but_does_not_compress(self):
        self.run_import()
        self.run_import("-k", "-F")
        self.assertTrue(self.archive("CR2").exists())
        self.assertEqual(len(list((self.archive("CR2").parent / "CR2").glob("*.CR2"))), 1)


if __name__ == "__main__":
    unittest.main()
