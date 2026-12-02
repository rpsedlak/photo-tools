"""Cloud raw-format parity through the existing shell and PowerShell entry points."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
FORMATS = ("nef", "crw", "cr2", "cr3")
PWSH = shutil.which("pwsh")

FAKE_AZ = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
root = Path(os.environ["FAKE_AZ_DIR"])
def option(name):
    for arg in args:
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return args[args.index(name) + 1] if name in args else None
if args[:2] == ["account", "show"]:
    print("test-user")
elif args[:3] == ["storage", "container", "exists"]:
    print("true")
elif args[:3] == ["storage", "container", "list"]:
    print(json.dumps([{"name": "alpha"}, {"name": "beta"}]))
elif args[:3] == ["storage", "blob", "list"]:
    if "--query" not in args:
        blobs = json.loads((root / "blobs.json").read_text())[option("--container-name")]
        print(json.dumps([b for b in blobs if b["name"].startswith(option("--prefix") or "")]))
elif args[:3] in (["storage", "blob", "delete"], ["storage", "blob", "set-tier"]):
    with (root / "calls.jsonl").open("a") as handle:
        handle.write(json.dumps([args[2], option("--container-name"), option("--name"), option("--tier")]) + "\\n")
else:
    sys.exit(3)
"""

FAKE_AZCOPY = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("azcopy version 10.1.0")
else:
    with (Path(os.environ["FAKE_AZ_DIR"]) / "copy.jsonl").open("a") as handle:
        handle.write(json.dumps(sys.argv[1:]) + "\\n")
"""

# The shell utility targets macOS stat; emulate its name/size output on Linux.
FAKE_STAT = """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
for name in args[args.index("-f") + 2:]:
    print(name + "\\t" + str(os.stat(name).st_size))
"""


def blob(name, size=1000, tier="Hot", kind="BlockBlob", pending=False):
    properties = {"contentLength": size, "blobTier": tier, "blobType": kind}
    if pending:
        properties["rehydrationStatus"] = "rehydrate-pending-to-hot"
    return {"name": name, "properties": properties}


@unittest.skipIf(os.name == "nt", "Unix fake executables are required")
class CloudRawFormatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="raw-cloud-test-", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("PHOTO_AZ_", "PHOTO_UPLOAD_"))}
        self.env.update({
            "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
            "FAKE_AZ_DIR": str(self.root),
            "TMPDIR": str(self.root),
            "PHOTO_UPLOAD_LOGS": str(self.root / "logs"),
        })
        for name, content in (("az", FAKE_AZ), ("azcopy", FAKE_AZCOPY), ("stat", FAKE_STAT)):
            path = self.root / name
            path.write_text(content)
            path.chmod(0o755)

    def languages(self):
        yield "sh"
        if PWSH:
            yield "ps1"

    def run_cloud(self, utility, language, shell_args, ps_args):
        script = str(ROOT / "cloud" / ("phototools_" + utility + "." + language))
        command = (["bash", script, "-a", "account", *shell_args] if language == "sh" else
                   [PWSH, "-NoLogo", "-NoProfile", "-File", script, "-Account", "account", *ps_args])
        return subprocess.run(command, env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)

    def write_blobs(self, alpha, beta=()):
        (self.root / "blobs.json").write_text(json.dumps({"alpha": alpha, "beta": list(beta)}))

    def read_calls(self, name="calls.jsonl"):
        path = self.root / name
        if not path.exists():
            return []
        calls = [json.loads(line) for line in path.read_text().splitlines()]
        path.unlink()
        return calls

    def test_pruning_all_formats_safely_through_legacy_entry_point(self):
        blobs, expected, archived = [], [], []
        for fmt in FORMATS:
            upper = fmt.upper()
            matched = [
                f"{upper}/root.{upper}",
                f"event/{upper}/sibling.{upper}",
                f"flat/{fmt}.{upper}",
                f"event/{upper}.ZiP",
                f"event/old.{upper}.zip",
            ]
            expected.extend(matched)
            archived.append(f"event/{upper}/done.{fmt}")
            blobs.extend(blob(name) for name in matched)
            blobs.extend([
                blob("dNg/ROOT.dng"),
                blob("EVENT/DnG/SIBLING.DNG"),
                blob(f"FLAT/{upper}.DNG"),
                blob(archived[-1], tier="Archive"),
                blob("event/DNG/done.dng"),
                blob(f"event/{upper}/zero.{fmt}"),
                blob("event/DNG/zero.dng", size=0),
                blob(f"event/{upper}/missing.{fmt}"),
                {"name": "event/DNG/missing.dng", "properties": {}},
                blob(f"event/{upper}/lonely.{fmt}"),
                blob(f"event/{upper}/cross.{fmt}"),
                blob(f"elsewhere/{upper}/scoped.{fmt}"),
                blob("event/DNG/scoped.dng"),
                blob(f"event/not{upper}/wrong.{fmt}"),
                blob("event/DNG/wrong.dng"),
                blob(f"event/{'CRW' if fmt == 'nef' else 'NEF'}/mismatch.{fmt}"),
                blob("event/DNG/mismatch.dng"),
                blob(f"event/not{upper}.zip"),
                blob(f"event/{upper}.zip.bak"),
            ])
        self.write_blobs(blobs, [blob("event/DNG/cross.dng")])
        for language in self.languages():
            with self.subTest(language=language, mode="dry-run"):
                result = self.run_cloud("prune_nef", language, ["-n", "-l"], ["-DryRun", "-List"])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Total: 20 blob(s)", result.stdout)
                self.assertIn("RAW files kept (no matching non-empty DNG): 28", result.stdout)
                for fmt in FORMATS:
                    self.assertIn(f"({fmt.upper()}.zip,", result.stdout)
                    self.assertIn(f"({fmt.upper()},", result.stdout)
                self.assertEqual(self.read_calls(), [])
            for delete in (False, True):
                with self.subTest(language=language, delete=delete):
                    result = self.run_cloud(
                        "prune_nef", language, ["-y"] + (["-D"] if delete else []),
                        ["-Yes"] + (["-Delete"] if delete else []))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    names = expected + archived if delete else expected
                    action, tier = ("delete", None) if delete else ("set-tier", "Archive")
                    self.assertEqual(sorted(self.read_calls()),
                                     sorted([action, "alpha", name, tier] for name in names))
            with self.subTest(language=language, mode="narrow-prefix"):
                result = self.run_cloud("prune_nef", language, ["-y", "-p", "event/CR3/"],
                                        ["-Yes", "-Prefix", "event/CR3/"])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.read_calls(), [])

    def test_archive_and_unarchive_are_format_agnostic(self):
        names = [name for fmt in FORMATS for name in (f"event/{fmt}/photo.{fmt}", f"event/{fmt.upper()}.zip")]
        for language in self.languages():
            for restore in (False, True):
                with self.subTest(language=language, restore=restore):
                    tier = "Archive" if restore else "Hot"
                    self.write_blobs([blob(name, tier=tier) for name in names] + [
                        blob("already.CR3", tier="Hot" if restore else "Archive"),
                        blob("unsupported.CRW", tier=tier, kind="PageBlob"),
                    ] + ([blob("pending.CR2.zip", tier=tier, pending=True)] if restore else []))
                    utility = "unarchive_container" if restore else "archive_container"
                    result = self.run_cloud(utility, language, ["-c", "alpha", "-n"],
                                            ["-Container", "alpha", "-DryRun"])
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("Total: 8 blob(s)", result.stdout)
                    self.assertEqual(self.read_calls(), [])
                    result = self.run_cloud(utility, language, ["-c", "alpha", "-y"],
                                            ["-Container", "alpha", "-Yes"])
                    self.assertEqual(result.returncode, 0, result.stderr)
                    target = "Hot" if restore else "Archive"
                    self.assertEqual(sorted(self.read_calls()),
                                     sorted(["set-tier", "alpha", name, target] for name in names))

    def test_upload_default_overrides_and_retry_filtering(self):
        source = self.root / "photos"
        retry = self.root / "retry"
        for language in self.languages():
            for retry_mode in (False, True):
                for base in (source, retry / "photos"):
                    (base / "sub").mkdir(parents=True, exist_ok=True)
                    for folder in (base, base / "sub"):
                        for name in ("raw.NEF", "raw.cRw", "raw.CR2", "raw.cr3", "archive.ZIP", "image.dng", "photo.jpg"):
                            (folder / name).write_text("data")
                shell = ["-u", f"photos={source}"]
                ps = ["-Upload", f"photos={source}"]
                if retry_mode:
                    shell += ["-R", "-r", str(retry)]
                    ps += ["-RetryMode", "-RetryFolder", str(retry)]
                for env_value, override, count in ((None, None, 4), (" jpg ", None, 12),
                                                   ("jpg", "", 14), ("jpg", " cR2 , Cr3 ", 10)):
                    with self.subTest(language=language, retry=retry_mode, env=env_value, override=override):
                        self.env.pop("PHOTO_UPLOAD_IGNORE_EXTENSIONS", None)
                        if env_value is not None:
                            self.env["PHOTO_UPLOAD_IGNORE_EXTENSIONS"] = env_value
                        result = self.run_cloud("upload_azure", language,
                                                shell + ["-n"] + (["-e", override] if override is not None else []),
                                                ps + ["-DryRun"] + (["-IgnoreExtensions", override] if override is not None else []))
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn(f"WOULD upload {count} file(s)", result.stdout)
                self.env.pop("PHOTO_UPLOAD_IGNORE_EXTENSIONS", None)
                result = self.run_cloud("upload_azure", language, shell + ["-A", "oauth"],
                                        ps + ["-Transfer", "oauth"])
                # The fake azcopy has no completed job records, so uploads are failures.
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                passes = [call for call in self.read_calls("copy.jsonl") if call[0] == "copy"]
                self.assertEqual(len(passes), 2)
                for call in passes:
                    self.assertIn(r"(?i)\.(nef|crw|cr2|cr3|zip)$", call[call.index("--exclude-regex") + 1])

    def test_reports_include_every_raw_and_archive_format(self):
        names = [name for fmt in FORMATS for name in (f"event/photo.{fmt}", f"event/{fmt.upper()}.zip")]
        self.write_blobs([blob(name, tier="Archive") for name in names])
        for language in self.languages():
            with self.subTest(language=language):
                result = self.run_cloud("report_azure", language, [], [])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Containers: 2 | Blobs: 8", result.stdout)
                report = self.root / f"report-{language}.xlsx"
                result = self.run_cloud("report_azure", language, ["-d", str(report)],
                                        ["-Detail", str(report)])
                self.assertEqual(result.returncode, 0, result.stderr)
                with zipfile.ZipFile(report) as workbook:
                    self.assertIsNone(workbook.testzip())
                    detail = workbook.read("xl/worksheets/sheet2.xml").decode()
                    for name in names:
                        self.assertIn(name, detail)


if __name__ == "__main__":
    unittest.main()
