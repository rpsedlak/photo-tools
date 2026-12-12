import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
PWSH = shutil.which("pwsh")


class AwsUploadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "photo folder"
        self.source.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.call_log = self.root / "aws-call.json"
        if os.name == "nt":
            aws = self.bin / "aws.cmd"
            aws.write_text(
                '@echo off\r\n'
                'python -c "import json,os,sys; open(os.environ[\'AWS_CALL_LOG\'],\'w\').write(json.dumps(sys.argv[1:]))" %*\r\n'
                'exit /b %AWS_FAKE_EXIT%\r\n'
            )
        else:
            aws = self.bin / "aws"
            aws.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "with open(os.environ['AWS_CALL_LOG'], 'w') as f:\n"
                "    json.dump(sys.argv[1:], f)\n"
                "sys.exit(int(os.environ.get('AWS_FAKE_EXIT', '0')))\n"
            )
            aws.chmod(0o755)
        self.env = os.environ.copy()
        self.env["PATH"] = str(self.bin) + os.pathsep + self.env.get("PATH", "")
        self.env["AWS_CALL_LOG"] = str(self.call_log)
        self.env["AWS_FAKE_EXIT"] = "0"
        self.env.pop("PHOTO_UPLOAD_IGNORE_EXTENSIONS", None)
        self.env.pop("AWS_BUCKET", None)

    def recorded_args(self):
        return json.loads(self.call_log.read_text())


@unittest.skipUnless(BASH, "Bash is not installed")
class AwsShellUploadTest(AwsUploadTest):
    def run_upload(self, *args):
        return subprocess.run(
            [BASH, str(ROOT / "cloud/phototools_upload_aws.sh"), *args],
            capture_output=True, text=True, env=self.env,
        )

    def test_dry_run_uses_safe_sync_and_default_filters(self):
        result = self.run_upload("-b", "photo-bucket", "-p", "/2026/", "-n", str(self.source))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.recorded_args()
        self.assertEqual(args[:6], [
            "s3", "sync", str(self.source), "s3://photo-bucket/2026",
            "--no-progress", "--only-show-errors",
        ])
        self.assertIn("--dryrun", args)
        self.assertIn("*.[nN][eE][fF]", args)
        self.assertIn("*.[zZ][iI][pP]", args)
        self.assertNotIn("--delete", args)

    def test_propagates_aws_cli_failures(self):
        self.env["AWS_FAKE_EXIT"] = "7"
        result = self.run_upload("-b", "photo-bucket", str(self.source))
        self.assertEqual(result.returncode, 7)

    def test_optional_prefix_uploads_to_bucket_root(self):
        result = self.run_upload("-b", "photo-bucket", str(self.source))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.recorded_args()[3], "s3://photo-bucket")

    def test_empty_extension_list_disables_default_filters(self):
        result = self.run_upload("-b", "photo-bucket", "-e", "", str(self.source))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("--exclude", self.recorded_args())


@unittest.skipUnless(PWSH, "PowerShell is not installed")
class AwsPowerShellUploadTest(AwsUploadTest):
    def run_upload(self, *args):
        return subprocess.run(
            [PWSH, "-NoLogo", "-NoProfile", "-File",
             str(ROOT / "cloud/phototools_upload_aws.ps1"), *args],
            capture_output=True, text=True, env=self.env,
        )

    def test_dry_run_uses_safe_sync_and_default_filters(self):
        result = self.run_upload(
            "-Bucket", "photo-bucket", "-Source", str(self.source),
            "-Prefix", "/2026/", "-DryRun",
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.recorded_args()
        self.assertEqual(args[:6], [
            "s3", "sync", str(self.source), "s3://photo-bucket/2026",
            "--no-progress", "--only-show-errors",
        ])
        self.assertIn("--dryrun", args)
        self.assertIn("*.[nN][eE][fF]", args)
        self.assertIn("*.[zZ][iI][pP]", args)
        self.assertNotIn("--delete", args)

    def test_propagates_aws_cli_failures(self):
        self.env["AWS_FAKE_EXIT"] = "7"
        result = self.run_upload("-Bucket", "photo-bucket", "-Source", str(self.source))
        self.assertEqual(result.returncode, 7)

    def test_optional_prefix_uploads_to_bucket_root(self):
        result = self.run_upload("-Bucket", "photo-bucket", "-Source", str(self.source))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.recorded_args()[3], "s3://photo-bucket")

    def test_empty_extension_list_disables_default_filters(self):
        result = self.run_upload(
            "-Bucket", "photo-bucket", "-Source", str(self.source), "-IgnoreExtensions", "",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("--exclude", self.recorded_args())


if __name__ == "__main__":
    unittest.main()
