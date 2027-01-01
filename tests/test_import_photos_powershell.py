import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")
IMPORT_SCRIPT = ROOT / "workflow/phototools_import_photos.ps1"
CONVERTED_TYPES = (
    "NEF CR2 CR3 CRW RAF RW2 ORF NRW SR2 SRF ARW "
    "3FR DCR DCS DRF ERF FFF IIQ KDC MEF MOS MRW PEF RAW RWL SRW"
).split()


@unittest.skipUnless(PWSH, "PowerShell is not installed")
class PowerShellPhotoImportTest(unittest.TestCase):
    def run_function(self, function_name, body, extra_env):
        script = rf"""
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:IMPORT_SCRIPT, [ref]$tokens, [ref]$errors)
$function = $ast.Find({{ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq '{function_name}' }}, $true)
. ([scriptblock]::Create($function.Extent.Text))
$rights = $ast.Find({{ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Write-DngRights' }}, $true)
. ([scriptblock]::Create($rights.Extent.Text))
{body}
"""
        env = os.environ.copy()
        env.update({"IMPORT_SCRIPT": str(IMPORT_SCRIPT), **extra_env})
        return subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-Command", script],
            capture_output=True, text=True, env=env,
        )

    def run_archive(self, root, body):
        return self.run_function(
            "Compress-Raw",
            r"""
foreach ($name in @('Restore-RawZip', 'Assert-SafeRawPath', 'Get-SafeRawFiles', 'Assert-ZipCrc', 'Remove-VerifiedRawFile',
                    'Get-CleanPath', 'Compare-Stream', 'Read-Full', 'Remove-EmptyDir')) {
    $definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true)
    . ([scriptblock]::Create($definition.Extent.Text))
}
function Write-Line { param([string]$Text) }
function Write-Err { param([string]$Text) }
$script:DestRoot = $env:DEST_ROOT
$script:Failed = 0
$script:NefZipped = 0
$nameCompare = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
$sep = [string][IO.Path]::DirectorySeparatorChar
$latin1 = [Text.Encoding]::GetEncoding(28591)
""" + body,
            {"DEST_ROOT": str(root)},
        )

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def run_import(self, root, options=(), settings=None, input_text=None):
        env = os.environ.copy()
        env.pop("PHOTO_COMPRESS_RAW", None)
        env.pop("PHOTO_COMPRESS_NEF", None)
        env.update({
            "PATH": str(root / "bin") + os.pathsep + env["PATH"],
            "DNG_CONVERTER": str(root / "bin" / "converter"),
            "TMPDIR": str(root),
        })
        env.update(settings or {})
        return subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-File", str(IMPORT_SCRIPT),
             "-EventName", "test", "-Source", str(root / "card"),
             "-Destination", str(root / "dest"), "-Date", "20261017", *options],
            capture_output=True, text=True, env=env, input=input_text,
        )

    def make_import_root(self, root):
        for path in ("card/DCIM", "dest", "bin"):
            (root / path).mkdir(parents=True)
        for name in ("exiftool", "converter"):
            stub = root / "bin" / name
            stub.write_text("#!/bin/sh\nexit 0\n")
            stub.chmod(0o755)

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_eject_before_processing_and_import_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            (root / "card/DCIM/one.CR2").write_bytes(b"first")
            script = IMPORT_SCRIPT.read_text(encoding="utf-8")
            start = script.index("function Invoke-DateStep ")
            end = script.index("# ---------- main", start)
            script = script[:start] + r"""
function Invoke-DateStep {
    param($Day, $RawType)
    if ($RawType -ne 'CR2') { return }
    $incoming = Join-Path $DestRoot "$Day/CR2/.incoming"
    if (-not [IO.Directory]::Exists($incoming)) { return }
    [IO.File]::AppendAllText($env:ORDER, "convert`n")
    [IO.Directory]::Delete($incoming, $true)
    if (-not [IO.File]::Exists($env:SWAPPED)) {
        [IO.File]::WriteAllText($env:SWAPPED, '')
        $null = [IO.Directory]::CreateDirectory((Join-Path $Source 'DCIM'))
        [IO.File]::WriteAllText((Join-Path $Source 'DCIM/two.CR2'), 'second')
    }
}
function Invoke-EjectCard {
    [IO.File]::AppendAllText($env:ORDER, "eject`n")
    [IO.Directory]::Delete($Source, $true)
    return $true
}
""" + script[end:]
            importer = root / "phototools_import_photos.ps1"
            importer.write_text(script, encoding="utf-8")
            shutil.copy2(IMPORT_SCRIPT.parent / "phototools_rename_raw.ps1", root)
            env = os.environ.copy()
            env.update({
                "PATH": str(root / "bin") + os.pathsep + env["PATH"],
                "DNG_CONVERTER": str(root / "bin/converter"),
                "ORDER": str(root / "order"),
                "SWAPPED": str(root / "swapped"),
            })
            result = subprocess.run(
                [PWSH, "-NoLogo", "-NoProfile", "-File", str(importer),
                 "-EventName", "test", "-Source", str(root / "card"),
                 "-Destination", str(root / "dest"), "-Date", "20261017",
                 "-Eject", "-Force", "-NoCompress"],
                capture_output=True, text=True, env=env, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((root / "order").read_text().splitlines(),
                             ["eject", "convert", "eject", "convert"])
            self.assertIn("Checking replacement card", result.stdout)
            self.assertEqual(len((root / "dest/.photo-import-manifest.tsv").read_text().splitlines()), 2)

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_failed_eject_and_dry_run_do_not_repeat_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            (root / "card/DCIM/one.X3F").write_bytes(b"raw")
            dry = self.run_import(root, ("-Eject", "-WaitForCard", "-DryRun"))
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertNotIn("Could not eject", dry.stdout)
            self.assertNotIn("Insert another card", dry.stdout)
            result = self.run_import(root, ("-Eject", "-SkipDng", "-Force"))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("before switching cards", result.stdout)
            self.assertIn("Nothing new to import.", result.stdout)
            self.assertEqual(result.stdout.count("Copied "), 1)
            waited = self.run_import(root, ("-Eject", "-WaitForCard", "-SkipDng", "-Force"),
                                     input_text="\n")
            self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
            self.assertIn("Insert another card", waited.stdout)
            self.assertIn("Nothing new to import.", waited.stdout)
            self.assertEqual(waited.stdout.count("Copied "), 1)

    def test_recognized_extensions_match_shared_list(self):
        result = self.run_function(
            "Get-ExtOf",
            r"""
$assignment = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$RawExtensions' }, $true)
. ([scriptblock]::Create($assignment.Extent.Text))
@($RawExtensions) | ConvertTo-Json -Compress
""",
            {},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            "3FR ARW BAY CAP CR2 CR3 CRW CS1 DC2 DCR DCS DRF EIP ERF FFF GPR IIQ J6I K25 KC2 KDC MDC MEF MFW MOS MRW NEF NRW ORF ORI PEF PTX PXN RAF RAW RWL RW2 RWZ SR2 SRF SRW STI X3F".split(),
        )

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_import_generic_raws_and_restore_before_uncompressed_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            card = root / "card/DCIM"
            for name in ("one.x3f", "two.BaY", "three.PxN", "four.dNg", "five.JPG2"):
                (card / name).write_bytes(name.encode())
            first = self.run_import(root)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            day = root / "dest/20261017"
            for ext, name in (("X3F", "one.x3f"), ("BAY", "two.BaY"), ("PXN", "three.PxN")):
                with zipfile.ZipFile(day / f"{ext}.zip") as archive:
                    self.assertEqual(archive.read(f"{ext}/{name}"), name.encode())
            self.assertTrue((day / "DNG/four.dNg").exists())
            self.assertFalse((day / "DNG.zip").exists())
            self.assertTrue((day / "JPG2/five.JPG2").exists())

            (card / "one.x3f").write_bytes(b"new")
            second = self.run_import(root, ("-NoCompress", "-Force"))
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual((day / "X3F/one.x3f").read_bytes(), b"one.x3f")
            self.assertEqual((day / "X3F/one_1.x3f").read_bytes(), b"new")
            with zipfile.ZipFile(day / "X3F.zip") as archive:
                self.assertEqual(archive.read("X3F/one.x3f"), b"one.x3f")

            third = self.run_import(root, ("-Force",))
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
            with zipfile.ZipFile(day / "X3F.zip") as archive:
                self.assertEqual(archive.read("X3F/one.x3f"), b"one.x3f")
                self.assertEqual(archive.read("X3F/one_1.x3f"), b"new")

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_compression_controls_and_precedence(self):
        cases = [
            ({"PHOTO_COMPRESS_NEF": "0"}, (), False),
            ({"PHOTO_COMPRESS_RAW": "off", "PHOTO_COMPRESS_NEF": "1"}, (), False),
            ({"PHOTO_COMPRESS_RAW": "1", "PHOTO_COMPRESS_NEF": "0"}, (), True),
            ({"PHOTO_COMPRESS_RAW": "", "PHOTO_COMPRESS_NEF": "0"}, (), False),
            ({"PHOTO_COMPRESS_RAW": "1"}, ("-SkipDng",), False),
            ({"PHOTO_COMPRESS_RAW": "1"}, ("-NoCompress",), False),
        ]
        for settings, options, compressed in cases:
            with self.subTest(settings=settings, options=options), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.make_import_root(root)
                (root / "card/DCIM/one.X3F").write_bytes(b"raw")
                result = self.run_import(root, options, settings)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                day = root / "dest/20261017"
                self.assertEqual((day / "X3F.zip").exists(), compressed)
                self.assertEqual((day / "X3F/one.X3F").exists(), not compressed)

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_bad_archive_blocks_direct_copy_even_without_compression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            (root / "card/DCIM/photo.X3F").write_bytes(b"new")
            day = root / "dest/20261017"
            day.mkdir()
            archive = day / "X3F.zip"
            archive.write_bytes(b"corrupt")
            result = self.run_import(root, ("-NoCompress",))
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertEqual(archive.read_bytes(), b"corrupt")
            self.assertFalse((day / "X3F/photo.X3F").exists())
            self.assertEqual((root / "dest/.photo-import-manifest.tsv").read_text(), "")

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_generic_raw_duplicate_with_different_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            card = root / "card/DCIM"
            (card / "original.X3F").write_bytes(b"identical")
            first = self.run_import(root)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            (card / "original.X3F").unlink()
            (card / "different.x3f").write_bytes(b"identical")
            second = self.run_import(root, ("-NoCompress",))
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            raw = root / "dest/20261017/X3F"
            self.assertEqual([f.name for f in raw.iterdir()], ["original.X3F"])

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_symlink_raw_directory_without_archive_is_rejected_with_skip_dng(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            (root / "card/DCIM/photo.X3F").write_bytes(b"raw")
            outside = root / "outside"
            outside.mkdir()
            day = root / "dest/20261017"
            day.mkdir()
            (day / "X3F").symlink_to(outside, target_is_directory=True)
            result = self.run_import(root, ("-SkipDng",))
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertEqual(list(outside.iterdir()), [])
            self.assertEqual((root / "dest/.photo-import-manifest.tsv").read_text(), "")

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_resume_scan_rejects_linked_incoming_directories(self):
        for raw_type in (*CONVERTED_TYPES, "JPG"):
            with self.subTest(raw_type=raw_type), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.make_import_root(root)
                outside = root / "outside"
                outside.mkdir()
                photo = outside / f"photo.{raw_type}"
                photo.write_bytes(b"untouched")
                raw = root / "dest/20261017" / raw_type
                raw.mkdir(parents=True)
                (raw / ".incoming").symlink_to(outside, target_is_directory=True)
                result = self.run_import(root, ("-SkipDng",))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(photo.read_bytes(), b"untouched")
                self.assertEqual([p.name for p in outside.iterdir()], [photo.name])

    def test_processing_rechecks_linked_incoming_directories(self):
        for raw_type in (*CONVERTED_TYPES, "JPG"):
            with self.subTest(raw_type=raw_type), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                outside = root / "outside"
                outside.mkdir()
                photo = outside / f"photo.{raw_type}"
                photo.write_bytes(b"untouched")
                raw = root / "20261017" / raw_type
                raw.mkdir(parents=True)
                (raw / ".incoming").symlink_to(outside, target_is_directory=True)
                function = "Invoke-JpgStep" if raw_type == "JPG" else "Invoke-DateStep"
                result = self.run_function(
                    function,
                    r"""
$definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Assert-SafeRawPath' }, $true)
. ([scriptblock]::Create($definition.Extent.Text))
function Write-Err { param([string]$Text) }
function Get-IncomingFiles { throw 'must not enumerate unsafe incoming' }
$script:DestRoot = $env:DEST_ROOT
$script:Failed = 0
$SkipDng = $true
if ($env:RAW_TYPE -eq 'JPG') { Invoke-JpgStep '20261017' }
else { Invoke-DateStep '20261017' $env:RAW_TYPE }
$script:Failed | ConvertTo-Json -Compress
""",
                    {"DEST_ROOT": str(root), "RAW_TYPE": raw_type},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), 1)
                self.assertEqual(photo.read_bytes(), b"untouched")

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_symlink_date_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_import_root(root)
            (root / "card/DCIM/photo.ARW").write_bytes(b"new")
            outside = root / "outside"
            raw = outside / "ARW"
            raw.mkdir(parents=True)
            (raw / "existing.ARW").write_bytes(b"old")
            (root / "dest/20261017").symlink_to(outside, target_is_directory=True)
            result = self.run_import(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((raw / "existing.ARW").read_bytes(), b"old")
            self.assertFalse((outside / "ARW.zip").exists())
            self.assertFalse((raw / "photo.ARW").exists())

    def test_corrupt_entry_crc_prevents_restore_and_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = root / "20261017"
            raw = day / "ARW"
            raw.mkdir(parents=True)
            (raw / "new.ARW").write_bytes(b"new")
            archive_path = day / "ARW.zip"
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as archive:
                archive.writestr("ARW/old.ARW", b"original")
            contents = bytearray(archive_path.read_bytes())
            name_length = int.from_bytes(contents[26:28], "little")
            extra_length = int.from_bytes(contents[28:30], "little")
            contents[30 + name_length + extra_length] ^= 1
            archive_path.write_bytes(contents)
            result = self.run_archive(root, "Compress-Raw '20261017' 'ARW'; $script:Failed | ConvertTo-Json -Compress")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), 1)
            self.assertEqual(archive_path.read_bytes(), contents)
            self.assertEqual((raw / "new.ARW").read_bytes(), b"new")
            self.assertFalse((raw / "old.ARW").exists())

    def test_compress_rejects_symlinked_date_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "dest"
            dest.mkdir()
            outside = root / "outside"
            raw = outside / "ARW"
            raw.mkdir(parents=True)
            (raw / "photo.ARW").write_bytes(b"raw")
            (dest / "20261017").symlink_to(outside, target_is_directory=True)
            result = self.run_archive(dest, "Compress-Raw '20261017' 'ARW'; $script:Failed | ConvertTo-Json -Compress")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), 1)
            self.assertEqual((raw / "photo.ARW").read_bytes(), b"raw")
            self.assertFalse((outside / "ARW.zip").exists())

    def test_unavailable_crc_validation_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = root / "20261017"
            raw = day / "ARW"
            raw.mkdir(parents=True)
            (raw / "new.ARW").write_bytes(b"new")
            archive_path = day / "ARW.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("ARW/old.ARW", b"old")
            original = archive_path.read_bytes()
            result = self.run_archive(root, r"""
function Assert-ZipCrc { param($Zip) throw 'CRC metadata unavailable' }
Compress-Raw '20261017' 'ARW'
$script:Failed | ConvertTo-Json -Compress
""")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), 1)
            self.assertEqual(archive_path.read_bytes(), original)
            self.assertEqual((raw / "new.ARW").read_bytes(), b"new")
            self.assertFalse((raw / "old.ARW").exists())

    def test_changed_raw_is_retained_after_archive_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "20261017/ARW"
            raw.mkdir(parents=True)
            photo = raw / "photo.ARW"
            photo.write_bytes(b"original")
            result = self.run_archive(root, r"""
$original = ${function:Remove-VerifiedRawFile}
function Remove-VerifiedRawFile {
    param($Entry, $Path)
    [IO.File]::WriteAllText($Path, 'changed')
    & $original $Entry $Path
}
Compress-Raw '20261017' 'ARW'
$script:Failed | ConvertTo-Json -Compress
""")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), 1)
            self.assertEqual(photo.read_bytes(), b"changed")
            with zipfile.ZipFile(root / "20261017/ARW.zip") as archive:
                self.assertEqual(archive.read("ARW/photo.ARW"), b"original")

    def test_converted_types_check_archived_duplicates_even_with_skip_dng(self):
        for raw_type in CONVERTED_TYPES:
            with self.subTest(raw_type=raw_type), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                day = root / "20261017"
                raw = day / raw_type
                incoming = raw / ".incoming"
                incoming.mkdir(parents=True)
                name = f"20261017101845.{raw_type}"
                (incoming / name).write_bytes(b"original")
                with zipfile.ZipFile(day / f"{raw_type}.zip", "w") as archive:
                    archive.writestr(f"{raw_type}/{name}", b"original")
                result = self.run_function(
                    "Invoke-DateStep",
                    r"""
foreach ($name in @('Restore-RawZip', 'Assert-SafeRawPath', 'Assert-ZipCrc', 'Get-CleanPath',
    'Compare-Stream', 'Read-Full', 'Compare-FileBytes', 'Get-IncomingFiles',
    'Get-FolderNames', 'Test-Duplicate', 'Remove-FileQuiet', 'Remove-EmptyDir')) {
    $definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true)
    . ([scriptblock]::Create($definition.Extent.Text))
}
function Write-Line { param([string]$Text) }
function Write-Err { param([string]$Text) }
function Invoke-Rename { param($Dir, $Count, $Ext) }
$script:DestRoot = $env:DEST_ROOT
$script:EventSlug = 'test'
$script:Failed = 0
$script:Dupes = 0
$SkipDng = $true
$sep = [string][IO.Path]::DirectorySeparatorChar
$nameCompare = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
$latin1 = [Text.Encoding]::GetEncoding(28591)
Invoke-DateStep '20261017' $env:RAW_TYPE
@($script:Failed, $script:Dupes) | ConvertTo-Json -Compress
""",
                    {"DEST_ROOT": str(root), "RAW_TYPE": raw_type},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), [0, 1])
                self.assertEqual((raw / name).read_bytes(), b"original")
                self.assertFalse((incoming / name).exists())
                self.assertTrue((day / f"{raw_type}.zip").exists())

    def test_archive_merge_preserves_dng_and_pending_files(self):
        for raw_type in tuple(t for t in CONVERTED_TYPES if t != "NEF"):
            with self.subTest(raw_type=raw_type):
                self.check_archive_merge(raw_type)

    def check_archive_merge(self, raw_type):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = root / "20261017"
            raw = day / raw_type
            raw.mkdir(parents=True)
            (raw / f"new.{raw_type}").write_bytes(b"new")
            (raw / "keep.dNg").write_bytes(b"dng")
            with zipfile.ZipFile(day / f"{raw_type}.zip", "w") as archive:
                archive.writestr(f"{raw_type}/old.{raw_type}", b"old")
                archive.writestr(f"{raw_type}/old.DNG", b"old dng")
            result = self.run_archive(root, f"Compress-Raw '20261017' '{raw_type}'; @($script:Failed, $script:NefZipped) | ConvertTo-Json -Compress")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), [0, 1])
            with zipfile.ZipFile(day / f"{raw_type}.zip") as archive:
                self.assertEqual(set(archive.namelist()), {f"{raw_type}/new.{raw_type}", f"{raw_type}/old.{raw_type}"})
            self.assertEqual((raw / "keep.dNg").read_bytes(), b"dng")
            self.assertEqual((raw / "old.DNG").read_bytes(), b"old dng")
            (raw / ".incoming").mkdir()
            (raw / f".incoming/pending.{raw_type}").write_bytes(b"pending")
            (raw / f"next.{raw_type}").write_bytes(b"next")
            previous = (day / f"{raw_type}.zip").read_bytes()
            result = self.run_archive(root, f"Compress-Raw '20261017' '{raw_type}'")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((day / f"{raw_type}.zip").read_bytes(), previous)
            self.assertTrue((raw / f"next.{raw_type}").exists())

    def test_archive_conflicts_corruption_and_links_preserve_files(self):
        for scenario in ("conflict", "corrupt", "link", "traversal", "temp"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                day = root / "20261017"
                raw = day / "ARW"
                raw.mkdir(parents=True)
                (raw / "file.ARW").write_bytes(b"loose")
                archive_path = day / "ARW.zip"
                if scenario == "corrupt":
                    archive_path.write_bytes(b"not a zip")
                elif scenario in ("conflict", "traversal"):
                    with zipfile.ZipFile(archive_path, "w") as archive:
                        archive.writestr("ARW/file.ARW" if scenario == "conflict" else "../outside", b"archived")
                elif scenario == "link":
                    (raw / "link").symlink_to(root, target_is_directory=True)
                else:
                    (day / ".ARW.tmp.zip").write_bytes(b"existing")
                previous = archive_path.read_bytes() if archive_path.exists() else None
                result = self.run_archive(root, "Compress-Raw '20261017' 'ARW'; $script:Failed | ConvertTo-Json -Compress")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), 1)
                self.assertEqual((raw / "file.ARW").read_bytes(), b"loose")
                if previous is not None:
                    self.assertEqual(archive_path.read_bytes(), previous)
                else:
                    self.assertFalse(archive_path.exists())
                if scenario == "temp":
                    self.assertEqual((day / ".ARW.tmp.zip").read_bytes(), b"existing")

    def test_scan_enumeration_error_aborts(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_function(
                "Get-ScanFiles",
                "function Stop-Import { param([string]$Message) throw $Message }\n"
                "Get-ScanFiles (Join-Path $env:TEST_ROOT 'missing')",
                {"TEST_ROOT": tmp},
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot read folder", result.stderr)

    def test_failed_filing_is_counted_and_keeps_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "incoming" / "photo.NEF"
            source.parent.mkdir()
            source.write_bytes(b"photo")
            result = self.run_function(
                "Move-ToFinal",
                r"""
function Test-PathExists { param([string]$Path) [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }
function Write-Err { param([string]$Text) }
$script:Failed = 0
$names = New-Object 'System.Collections.Generic.List[string]'
$filed = Move-ToFinal $env:SOURCE_PATH $env:DESTINATION_PATH $names
@($filed, $script:Failed, [IO.File]::Exists($env:SOURCE_PATH)) | ConvertTo-Json -Compress
""",
                {"SOURCE_PATH": str(source), "DESTINATION_PATH": str(root / "missing")},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [False, 1, True])

    def test_filed_photo_rollback_restores_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "incoming"
            filed = root / "filed"
            incoming.mkdir()
            filed.mkdir()
            destination = filed / "renamed.NEF"
            (filed / "renamed.NEF.xmp").write_text("qualified")
            (filed / "renamed.xmp").write_text("stem")
            destination.write_bytes(b"photo")
            source = incoming / "original.NEF"
            result = self.run_function(
                "Restore-FiledPhoto",
                r"""
function Write-Err { param([string]$Text) }
$restored = Restore-FiledPhoto $env:FILED_PATH $env:SOURCE_PATH
@($restored, [IO.File]::Exists($env:SOURCE_PATH),
  [IO.File]::Exists($env:SOURCE_PATH + '.xmp'),
  [IO.File]::Exists((Join-Path (Split-Path $env:SOURCE_PATH) 'original.xmp'))) | ConvertTo-Json -Compress
""",
                {"FILED_PATH": str(destination), "SOURCE_PATH": str(source)},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [True, True, True, True])

    def test_dng_output_must_be_complete_and_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "photo.dng"
            path.write_bytes(b"partial")
            result = self.run_function(
                "Test-DngOutput",
                r"""
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $script:ExifExit = 0
    if ($ToolArgs -contains '-validate') {
        $env:DNG_VALIDATION
        if ($ToolArgs -ccontains '-Validate') { $env:DNG_VALIDATION }
    }
    else { $env:DNG_VERSION }
}
$valid = Test-DngOutput $env:DNG_PATH
$env:DNG_VALIDATION = '2 Warnings (all minor)'
$minor = Test-DngOutput $env:DNG_PATH
$env:DNG_VALIDATION = '1 Warning (minor)'
$singleMinor = Test-DngOutput $env:DNG_PATH
$empty = Test-DngOutput $env:EMPTY_DNG_PATH
@($valid, $minor, $singleMinor, $empty) | ConvertTo-Json -Compress
""",
                {
                    "DNG_PATH": str(path),
                    "EMPTY_DNG_PATH": str(Path(tmp) / "empty.dng"),
                    "DNG_VALIDATION": "OK",
                    "DNG_VERSION": "1.4.0.0",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [True, True, True, False])

    def test_dng_output_with_validation_errors_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "photo.dng"
            path.write_bytes(b"truncated")
            result = self.run_function(
                "Test-DngOutput",
                r"""
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $script:ExifExit = 0
    if ($ToolArgs -contains '-validate') { $env:DNG_VALIDATION }
    else { '1.4.0.0' }
}
$errorResult = Test-DngOutput $env:DNG_PATH
$env:DNG_VALIDATION = '1 Warning'
$warningResult = Test-DngOutput $env:DNG_PATH
@($errorResult, $warningResult) | ConvertTo-Json -Compress
""",
                {"DNG_PATH": str(path), "DNG_VALIDATION": "1 Error"},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [False, False])

    def run_date_step_rights(self, owner, photographer, caption="", keywords="", contact=("", "", "")):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "20261017" / "CR2" / ".incoming"
            incoming.mkdir(parents=True)
            raw = incoming / "2026101710184512-Canon-EOS-5D.CR2"
            raw.write_bytes(b"cr2")
            (incoming / ".event").write_text("my-event\n")
            result = self.run_function(
                "Invoke-DateStep",
                r"""
function Get-IncomingFiles {
    param([string]$Dir, [string]$Ext)
    @(Get-ChildItem -LiteralPath $Dir -File | Where-Object {
        $_.Extension -ieq ".$Ext" -and -not $_.Name.StartsWith('.')
    } | ForEach-Object FullName)
}
function Assert-SafeRawPath { param([string]$Root, [string]$Path) }
function Restore-RawZip { param([string]$Day, [string]$RawType) $true }
function Remove-FileQuiet { param([string]$Path) }
function Remove-EmptyDir { param([string]$Path) }
function Write-Line { param([string]$Text) }
function Write-Err { param([string]$Text) }
function Invoke-Rename { param([string]$Inc, [int]$Total, [string]$Ext) }
function Get-FolderNames { param([string]$Dir) New-Object 'System.Collections.Generic.List[string]' }
function Test-Duplicate { param($File, $Dir, $Names, $AdditionalFiles) $false }
function Get-ElapsedSec { 0 }
function Format-Hms { param($Seconds) '0s' }
function Get-IntDiv { param($A, $B) 0 }
function Show-Status { param($Percent, $Text) }
function Clear-Status {}
function Test-PathExists { param([string]$Path) [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }
function Test-DngOutput { param([string]$Path) [IO.File]::Exists($Path) }
function Get-NextSerial { param([string]$Dir, [string]$Prefix) 1 }
function Invoke-DngConvert {
    param([string[]]$Files, [string]$OutDir, [long]$Start)
    foreach ($file in $Files) {
        $stem = [IO.Path]::GetFileNameWithoutExtension($file)
        [IO.File]::WriteAllText((Join-Path $OutDir "$stem.dng"), 'converted')
    }
}
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $script:ExifExit = 0
    if ($CommonArgs -contains '-overwrite_original') {
        $script:Rights = ($ToolArgs | ForEach-Object { if ($_ -like '*.dng') { '<dng>' } else { $_ } }) -join '|'
        $script:Common = $CommonArgs -join '|'
        return
    }
    "$([IO.Path]::GetFileName($env:RAW_PATH))`t20261017"
}
function Move-ToFinal {
    param([string]$Src, [string]$FinalDir, $Names)
    $target = Join-Path $FinalDir ([IO.Path]::GetFileName($Src))
    [IO.File]::Move($Src, $target)
    [void]$Names.Add([IO.Path]::GetFileName($target))
    $script:LastFiledTarget = $target
    $true
}
function Remove-Tree { param([string]$Path) if ([IO.Directory]::Exists($Path)) { [IO.Directory]::Delete($Path, $true) } }
$script:DestRoot = $env:DEST_ROOT
$script:EventSlug = 'my-event'
$script:ExifExit = 0
$script:Converted = 0
$script:ConvFailed = 0
$script:Failed = 0
$script:Dupes = 0
$script:LastFiledTarget = $null
$script:Rights = ''
$script:Common = ''
$SkipDng = $false
$CopyrightOwner = $env:TEST_OWNER
$Photographer = $env:TEST_PHOTOGRAPHER
$KeywordList = @($env:TEST_KEYWORDS -split ',' | Where-Object { $_ })
$Caption = $env:TEST_CAPTION
$ContactEmail = $env:TEST_CONTACT_EMAIL
$ContactPhone = $env:TEST_CONTACT_PHONE
$ContactWebsite = $env:TEST_CONTACT_WEBSITE
Invoke-DateStep '20261017' 'CR2'
@($script:Rights, $script:Common) | ConvertTo-Json -Compress
""",
                {"DEST_ROOT": str(root), "RAW_PATH": str(raw),
                 "TEST_OWNER": owner, "TEST_PHOTOGRAPHER": photographer,
                 "TEST_KEYWORDS": keywords, "TEST_CAPTION": caption,
                 "TEST_CONTACT_EMAIL": contact[0], "TEST_CONTACT_PHONE": contact[1],
                 "TEST_CONTACT_WEBSITE": contact[2]},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_date_step_writes_photographer_as_keyword(self):
        rights, common = self.run_date_step_rights("Studio", "Jane Doe")
        self.assertRegex(rights, r"^-MWG:Copyright=.* 2026 Studio\|<dng>$")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", common)
        self.assertIn("-MWG:Creator=Studio", common)
        self.assertIn("-XMP-xmpRights:Marked=True", common)

    def test_date_step_photographer_without_copyright_owner(self):
        rights, common = self.run_date_step_rights("", "Jane Doe")
        self.assertEqual(rights, "<dng>")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", common)
        self.assertNotIn("Creator", common)
        self.assertNotIn("xmpRights", common)

    def test_date_step_copyright_owner_without_photographer_adds_no_keyword(self):
        _, common = self.run_date_step_rights("Studio", "")
        self.assertIn("-MWG:Creator=Studio", common)
        self.assertNotIn("Keywords", common)

    def test_date_step_writes_caption_as_description(self):
        rights, common = self.run_date_step_rights("", "", "Opening ceremony")
        self.assertEqual(rights, "<dng>")
        self.assertIn("-MWG:Description=Opening ceremony", common)
        self.assertNotIn("Creator", common)
        self.assertNotIn("Keywords", common)

    def test_date_step_caption_with_owner_and_photographer(self):
        rights, common = self.run_date_step_rights("Studio", "Jane Doe", "Opening ceremony")
        self.assertRegex(rights, r"^-MWG:Copyright=.* 2026 Studio\|<dng>$")
        self.assertIn("-MWG:Description=Opening ceremony", common)
        self.assertIn("-MWG:Creator=Studio", common)

    def test_date_step_writes_creator_contact_info(self):
        rights, common = self.run_date_step_rights(
            "", "", contact=("me@example.com", "+1 313 555 0100", "https://example.com"))
        self.assertEqual(rights, "<dng>")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=me@example.com", common)
        self.assertIn("-XMP-iptcCore:CreatorWorkTelephone=+1 313 555 0100", common)
        self.assertIn("-XMP-iptcCore:CreatorWorkURL=https://example.com", common)
        self.assertNotIn("Creator=", common)

    def test_date_step_writes_only_the_contact_fields_given(self):
        _, common = self.run_date_step_rights("", "", contact=("", "", "https://example.com"))
        self.assertIn("-XMP-iptcCore:CreatorWorkURL=https://example.com", common)
        self.assertNotIn("CreatorWorkEmail", common)
        self.assertNotIn("CreatorWorkTelephone", common)

    def test_date_step_writes_no_rights_without_owner_or_photographer(self):
        self.assertEqual(self.run_date_step_rights("", ""), ["", ""])

    def test_date_step_writes_keywords_without_owner_or_photographer(self):
        rights, common = self.run_date_step_rights("", "", keywords="wedding,Detroit")
        self.assertEqual(rights, "<dng>")
        self.assertIn("-MWG:Keywords+=wedding", common)
        self.assertIn("-MWG:Keywords+=Detroit", common)
        self.assertNotIn("photographer=", common)
        self.assertNotIn("Creator", common)

    def test_date_step_writes_keywords_with_photographer(self):
        _, common = self.run_date_step_rights("Studio", "Jane Doe", keywords="wedding")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", common)
        self.assertIn("-MWG:Keywords+=wedding", common)

    def assert_date_step_converts_to_dng(self, raw_type):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "20261017" / raw_type / ".incoming"
            incoming.mkdir(parents=True)
            raw = incoming / f"2026101710184512-Canon-EOS-5D.{raw_type}"
            raw.write_bytes(raw_type.lower().encode())
            (incoming / ".event").write_text("my-event\n")
            result = self.run_function(
                "Invoke-DateStep",
                r"""
function Get-IncomingFiles {
    param([string]$Dir, [string]$Ext)
    @(Get-ChildItem -LiteralPath $Dir -File | Where-Object {
        $_.Extension -ieq ".$Ext" -and -not $_.Name.StartsWith('.')
    } | ForEach-Object FullName)
}
function Assert-SafeRawPath { param([string]$Root, [string]$Path) }
function Restore-RawZip { param([string]$Day, [string]$RawType) $true }
function Remove-FileQuiet { param([string]$Path) }
function Remove-EmptyDir { param([string]$Path) }
function Write-Line { param([string]$Text) }
function Write-Err { param([string]$Text) }
function Invoke-Rename { param([string]$Inc, [int]$Total, [string]$Ext) $script:RenameExt = $Ext }
function Get-FolderNames { param([string]$Dir) New-Object 'System.Collections.Generic.List[string]' }
function Test-Duplicate { param($File, $Dir, $Names, $AdditionalFiles) $false }
function Get-ElapsedSec { 0 }
function Format-Hms { param($Seconds) '0s' }
function Get-IntDiv { param($A, $B) 0 }
function Show-Status { param($Percent, $Text) }
function Clear-Status {}
function Test-PathExists { param([string]$Path) [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }
function Test-DngOutput { param([string]$Path) [IO.File]::Exists($Path) }
function Get-NextSerial { param([string]$Dir, [string]$Prefix) 1 }
function Invoke-DngConvert {
    param([string[]]$Files, [string]$OutDir, [long]$Start)
    foreach ($file in $Files) {
        $stem = [IO.Path]::GetFileNameWithoutExtension($file)
        [IO.File]::WriteAllText((Join-Path $OutDir "$stem.dng"), 'converted')
    }
}
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $script:ExifExit = 0
    "$([IO.Path]::GetFileName($env:RAW_PATH))`t20261017"
}
function Move-ToFinal {
    param([string]$Src, [string]$FinalDir, $Names)
    $target = Join-Path $FinalDir ([IO.Path]::GetFileName($Src))
    [IO.File]::Move($Src, $target)
    [void]$Names.Add([IO.Path]::GetFileName($target))
    $script:LastFiledTarget = $target
    $true
}
function Remove-Tree { param([string]$Path) if ([IO.Directory]::Exists($Path)) { [IO.Directory]::Delete($Path, $true) } }
$script:DestRoot = $env:DEST_ROOT
$script:EventSlug = 'my-event'
$script:ExifExit = 0
$script:Converted = 0
$script:ConvFailed = 0
$script:Failed = 0
$script:Dupes = 0
$script:LastFiledTarget = $null
$SkipDng = $false
$CopyrightOwner = ''
Invoke-DateStep '20261017' $env:RAW_TYPE
@($script:Converted, $script:ConvFailed, $script:RenameExt,
  [IO.File]::Exists((Join-Path (Join-Path $env:DEST_ROOT "20261017/$($env:RAW_TYPE)") "2026101710184512-Canon-EOS-5D.$($env:RAW_TYPE)")),
  [IO.File]::Exists((Join-Path (Join-Path $env:DEST_ROOT '20261017/DNG') '20261017-my-event-00001.dng'))) |
  ConvertTo-Json -Compress
""",
                {"DEST_ROOT": str(root), "RAW_PATH": str(raw), "RAW_TYPE": raw_type},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [1, 0, raw_type.lower(), True, True])

    def test_date_step_converts_cr2_to_dng(self):
        self.assert_date_step_converts_to_dng("CR2")

    def test_date_step_converts_cr3_to_dng(self):
        self.assert_date_step_converts_to_dng("CR3")

    def test_date_step_converts_crw_to_dng(self):
        self.assert_date_step_converts_to_dng("CRW")

    def test_date_step_converts_raf_to_dng(self):
        self.assert_date_step_converts_to_dng("RAF")

    def test_date_step_converts_rw2_to_dng(self):
        self.assert_date_step_converts_to_dng("RW2")

    def test_date_step_converts_orf_to_dng(self):
        self.assert_date_step_converts_to_dng("ORF")

    def test_date_step_converts_nrw_to_dng(self):
        self.assert_date_step_converts_to_dng("NRW")

    def test_date_step_converts_sr2_to_dng(self):
        self.assert_date_step_converts_to_dng("SR2")

    def test_date_step_converts_srf_to_dng(self):
        self.assert_date_step_converts_to_dng("SRF")

    def test_date_step_converts_arw_to_dng(self):
        self.assert_date_step_converts_to_dng("ARW")

    def test_date_step_converts_additional_raw_formats_to_dng(self):
        for raw_type in CONVERTED_TYPES[11:]:
            with self.subTest(raw_type=raw_type):
                self.assert_date_step_converts_to_dng(raw_type)

    def run_dng_step(self, owner, photographer, skip_dng="$false", caption="", keywords="", contact=("", "", "")):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "20261017" / "DNG" / ".incoming"
            incoming.mkdir(parents=True)
            dng = incoming / "2026101710184512-Canon-EOS-5D.DNG"
            dng.write_bytes(b"dng")
            result = self.run_function(
                "Invoke-DngStep",
                r"""
function Get-IncomingFiles {
    param([string]$Dir, [string]$Ext)
    @(Get-ChildItem -LiteralPath $Dir -File | Where-Object {
        $_.Extension -ieq ".$Ext" -and -not $_.Name.StartsWith('.')
    } | ForEach-Object FullName)
}
function Assert-SafeRawPath { param([string]$Root, [string]$Path) }
function Remove-EmptyDir { param([string]$Path) }
function Write-Line { param([string]$Text) }
function Write-Err { param([string]$Text) }
function Invoke-Rename { param([string]$Inc, [int]$Total, [string]$Ext) $script:RenameExt = $Ext }
function Get-FolderNames { param([string]$Dir) New-Object 'System.Collections.Generic.List[string]' }
function Test-Duplicate { param($File, $Dir, $Names, $AdditionalFiles) $false }
function Get-IntDiv { param($A, $B) 0 }
function Show-Status { param($Percent, $Text) }
function Clear-Status {}
function Test-Ymd { param([string]$Text) $Text -match '^[0-9]{8}$' }
function Test-PathExists { param([string]$Path) [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $script:ExifExit = 0
    if ($CommonArgs -contains '-overwrite_original') {
        $script:Rights = ($ToolArgs | ForEach-Object { if ($_ -like '*.DNG') { '<dng>' } else { $_ } }) -join '|'
        $script:Common = $CommonArgs -join '|'
        return
    }
    "$([IO.Path]::GetFileName($env:RAW_PATH))`\t20261017"
}
function Move-ToFinal {
    param([string]$Src, [string]$FinalDir, $Names)
    [IO.File]::Move($Src, (Join-Path $FinalDir ([IO.Path]::GetFileName($Src))))
    $true
}
$script:DestRoot = $env:DEST_ROOT
$script:ExifExit = 0
$script:ConvFailed = 0
$script:Failed = 0
$script:Dupes = 0
$script:Rights = ''
$script:Common = ''
$copySign = [string][char]0xA9
$SkipDng = SKIP_DNG
$CopyrightOwner = $env:TEST_OWNER
$Photographer = $env:TEST_PHOTOGRAPHER
$KeywordList = @($env:TEST_KEYWORDS -split ',' | Where-Object { $_ })
$Caption = $env:TEST_CAPTION
$ContactEmail = $env:TEST_CONTACT_EMAIL
$ContactPhone = $env:TEST_CONTACT_PHONE
$ContactWebsite = $env:TEST_CONTACT_WEBSITE
Invoke-DngStep '20261017'
@($script:RenameExt, $script:Rights, $script:Common,
  [IO.File]::Exists((Join-Path $env:DEST_ROOT '20261017/DNG/2026101710184512-Canon-EOS-5D.DNG'))) |
  ConvertTo-Json -Compress
""".replace("SKIP_DNG", skip_dng),
                {"DEST_ROOT": str(root), "RAW_PATH": str(dng),
                 "TEST_OWNER": owner, "TEST_PHOTOGRAPHER": photographer,
                 "TEST_KEYWORDS": keywords, "TEST_CAPTION": caption,
                 "TEST_CONTACT_EMAIL": contact[0], "TEST_CONTACT_PHONE": contact[1],
                 "TEST_CONTACT_WEBSITE": contact[2]},
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_dng_step_renames_tags_and_files_imported_dng(self):
        ext, rights, common, filed = self.run_dng_step("Studio", "Jane Doe")
        self.assertEqual(ext, "dng")
        self.assertRegex(rights, "^-MWG:Copyright=. 2026 Studio\\|<dng>$")
        self.assertIn("-MWG:Keywords+=photographer=Jane Doe", common)
        self.assertIn("-MWG:Creator=Studio", common)
        self.assertTrue(filed)

    def test_dng_step_writes_keywords_to_imported_dng(self):
        ext, rights, common, filed = self.run_dng_step("", "", keywords="wedding,Detroit")
        self.assertEqual((ext, rights), ("dng", "<dng>"))
        self.assertIn("-MWG:Keywords+=wedding", common)
        self.assertIn("-MWG:Keywords+=Detroit", common)
        self.assertTrue(filed)

    def test_dng_step_writes_caption_to_imported_dng(self):
        _, rights, common, filed = self.run_dng_step("", "", caption="Opening ceremony")
        self.assertEqual(rights, "<dng>")
        self.assertIn("-MWG:Description=Opening ceremony", common)
        self.assertTrue(filed)

    def test_dng_step_writes_creator_contact_info_to_imported_dng(self):
        _, rights, common, filed = self.run_dng_step("", "", contact=("me@example.com", "", ""))
        self.assertEqual(rights, "<dng>")
        self.assertIn("-XMP-iptcCore:CreatorWorkEmail=me@example.com", common)
        self.assertTrue(filed)

    def test_dng_step_with_skip_dng_only_renames_and_files(self):
        ext, rights, common, filed = self.run_dng_step("Studio", "Jane Doe", "$true")
        self.assertEqual((ext, rights, common, filed), ("dng", "", "", True))

    def test_crw_and_raf_are_full_pipeline_and_still_generic_raw(self):
        script = (Path(__file__).resolve().parents[1] / "workflow/phototools_import_photos.ps1").read_text()
        self.assertIn("'CR3', 'CRW', 'CS1'", script)
        self.assertIn("$ConvertTypes = @('NEF', 'CR2', 'CR3', 'CRW', 'RAF'", script)
        self.assertIn("foreach ($rawType in $ConvertTypes) { Invoke-DateStep $day $rawType }", script)
        self.assertIn("Invoke-DngStep $day", script)


if __name__ == "__main__":
    unittest.main()
