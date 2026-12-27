import datetime
import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("phototools_gui", ROOT / "gui" / "phototools_gui.py")
gui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gui)

IMPORT = "/x/phototools_import_photos.sh"
RENAME = "/x/phototools_rename_dng.sh"
UPLOAD = "/x/phototools_upload_azure.sh"


class CommandBuilderTest(unittest.TestCase):
    def test_import_command(self):
        self.assertEqual(
            gui.build_import_command("/Volumes/photos", "My Event", script=IMPORT),
            ["bash", IMPORT, "-e", "My Event", "-d", "/Volumes/photos"])
        self.assertEqual(
            gui.build_import_command(
                "/d", "E", owner="Me", source="/Volumes/BACKUP", date="20261017",
                eject=True, skip_dng=True, no_zip=True, verify=True, force=True,
                verbose=True, script=IMPORT),
            ["bash", IMPORT, "-e", "E", "-d", "/d", "-c", "Me", "-s", "/Volumes/BACKUP",
             "-D", "20261017", "-V", "-k", "-z", "-F", "-x", "-v"])

    def test_import_command_photographer(self):
        self.assertEqual(
            gui.build_import_command("/d", "E", owner="Me", photographer=" Jane ", script=IMPORT),
            ["bash", IMPORT, "-e", "E", "-d", "/d", "-c", "Me", "-p", "Jane"])

    def test_import_command_keywords(self):
        self.assertEqual(
            gui.build_import_command("/d", "E", keywords=" wedding, Detroit ", script=IMPORT),
            ["bash", IMPORT, "-e", "E", "-d", "/d", "-K", "wedding, Detroit"])
    def test_import_command_caption(self):
        self.assertEqual(
            gui.build_import_command("/d", "E", caption=" Opening ceremony ", script=IMPORT),
            ["bash", IMPORT, "-e", "E", "-d", "/d", "-C", "Opening ceremony"])
        self.assertNotIn("-C", gui.build_import_command("/d", "E", caption="  ", script=IMPORT))

    def test_windows_import_command_caption(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            cmd = gui.build_import_command("D:\\P", "E", caption=" Opening ceremony ", script="x.ps1")
        self.assertEqual(cmd[-2:], ["-Caption", "Opening ceremony"])

    def test_import_command_contact(self):
        self.assertEqual(
            gui.build_import_command("/d", "E", contact_email=" me@example.com ", contact_phone=" 555 ",
                                     contact_website=" example.com ", script=IMPORT),
            ["bash", IMPORT, "-e", "E", "-d", "/d", "-E", "me@example.com", "-T", "555", "-W", "example.com"])
        cmd = gui.build_import_command("/d", "E", contact_email="  ", script=IMPORT)
        for flag in ("-E", "-T", "-W"):
            self.assertNotIn(flag, cmd)

    def test_windows_import_command_contact(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            cmd = gui.build_import_command("D:\\P", "E", contact_email=" me@example.com ", contact_phone="555",
                                           contact_website="example.com", script="x.ps1")
        self.assertEqual(cmd[-6:], ["-ContactEmail", "me@example.com", "-ContactPhone", "555",
                                    "-ContactWebsite", "example.com"])

    def test_import_preview_never_ejects(self):
        cmd = gui.build_import_command("/d", "E", dry_run=True, eject=True, script=IMPORT)
        self.assertIn("-n", cmd)
        self.assertNotIn("-x", cmd)
        self.assertIn("-today", gui.build_import_command(
            "/d", "E", today=True, script=IMPORT))

    def test_import_wait_for_card_requires_eject(self):
        with self.assertRaises(ValueError):
            gui.build_import_command("/d", "E", wait_for_card=True, script=IMPORT)
        self.assertIn("-w", gui.build_import_command(
            "/d", "E", eject=True, wait_for_card=True, script=IMPORT))
        preview = gui.build_import_command(
            "/d", "E", eject=True, wait_for_card=True, dry_run=True, script=IMPORT)
        self.assertNotIn("-x", preview)
        self.assertNotIn("-w", preview)

    def test_import_validation(self):
        with self.assertRaises(ValueError):
            gui.build_import_command("/d", "  ", script=IMPORT)
        with self.assertRaises(ValueError):
            gui.build_import_command("", "E", script=IMPORT)
        with self.assertRaises(ValueError):
            gui.build_import_command("/d", "E", date="2026-10-17", script=IMPORT)

    def test_rename_dng_command(self):
        self.assertEqual(
            gui.build_rename_dng_command("My Event", "/d/20261017/DNG", script=RENAME),
            ["bash", RENAME, "-e", "My Event", "/d/20261017/DNG"])
        self.assertEqual(
            gui.build_rename_dng_command("E", "/d", dry_run=True, verbose=True, script=RENAME),
            ["bash", RENAME, "-e", "E", "-n", "-v", "/d"])
        with self.assertRaises(ValueError):
            gui.build_rename_dng_command("", "/d", script=RENAME)

    def test_set_location_command(self):
        script = "/x/phototools_set_location.sh"
        self.assertEqual(
            gui.build_set_location_command(
                "/d", city=" Detroit ", state=" Michigan ", country=" United States ",
                recurse=True, force=True, dry_run=True, verbose=True, script=script),
            ["bash", script, "-c", "Detroit", "-s", "Michigan", "-C", "United States",
             "-r", "-f", "-n", "-v", "/d"])
        self.assertEqual(
            gui.build_other_command(
                "Set location", directory="/d", city="Detroit", force=True,
                dry_run=True, script=script),
            ["bash", script, "-c", "Detroit", "-f", "-n", "/d"])
        with self.assertRaises(ValueError):
            gui.build_set_location_command("/d", script=script)
        with self.assertRaises(ValueError):
            gui.build_set_location_command("", city="Detroit", script=script)

    def test_upload_command(self):
        self.assertEqual(
            gui.build_upload_command("acct", "my-event", "/d/20261017", script=UPLOAD),
            ["bash", UPLOAD, "-a", "acct", "-u", "my-event=/d/20261017", "-c", "no"])
        self.assertEqual(
            gui.build_upload_command(
                "acct", "c", "/d", prefix="2026", tier="Cool", create="yes",
                overwrite=True, dry_run=True, verbose=True, script=UPLOAD),
            ["bash", UPLOAD, "-a", "acct", "-u", "c=/d", "-p", "2026", "-T", "Cool",
             "-c", "yes", "-O", "-n", "-v"])

    def test_upload_retry_mode(self):
        cmd = gui.build_upload_command("acct", "c", "/d", retry=True, create="yes", script=UPLOAD)
        self.assertEqual(cmd, ["bash", UPLOAD, "-a", "acct", "-u", "c=/d", "-R"])

    def test_upload_validation(self):
        for kwargs in ({"account": ""}, {"container": ""}, {"container": "a=b"},
                       {"directory": ""}, {"tier": "Frozen"}, {"create": "ask"}):
            args = {"account": "a", "container": "c", "directory": "/d", "script": UPLOAD}
            args.update(kwargs)
            with self.assertRaises(ValueError, msg=kwargs):
                gui.build_upload_command(**args)

    def test_aws_upload_command_and_validation(self):
        script = "/x/phototools_upload_aws.sh"
        self.assertEqual(
            gui.build_aws_upload_command(" photos ", "/photo folder", script=script),
            ["bash", script, "-b", "photos", "/photo folder"])
        self.assertEqual(
            gui.build_aws_upload_command("photos", "/photo folder", prefix=" 2026 ",
                                         dry_run=True, verbose=True, script=script),
            ["bash", script, "-b", "photos", "-p", "2026", "-n", "-v", "/photo folder"])
        for bucket, directory in (("", "/photos"), ("photos", "  ")):
            with self.subTest(bucket=bucket, directory=directory), self.assertRaises(ValueError):
                gui.build_aws_upload_command(bucket, directory, script=script)

    def test_aws_upload_windows_command(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            self.assertEqual(
                gui.build_aws_upload_command(
                    "photos", r"D:\Photo Folder", prefix="2026", dry_run=True, verbose=True),
                ["powershell.exe", "-NoProfile", "-File",
                 str(ROOT / "cloud" / "phototools_upload_aws.ps1"),
                 "-Bucket", "photos", "-Source", r"D:\Photo Folder", "-Prefix", "2026",
                 "-DryRun", "-VerboseLog"])

    def test_find_script_in_repository(self):
        for name in ("phototools_import_photos.sh", "phototools_rename_dng.sh",
                     "phototools_upload_azure.sh"):
            self.assertTrue(Path(gui.find_script(name)).is_file())
        with self.assertRaises(FileNotFoundError):
            gui.find_script("phototools_no_such_tool.sh")

    def test_tool_env_adds_homebrew(self):
        env = gui.tool_env({"PATH": "/usr/bin"})
        self.assertEqual(env["PATH"].split(":")[0], "/usr/bin")
        self.assertIn("/opt/homebrew/bin", env["PATH"].split(":"))

    def test_other_command_builders(self):
        script = "/x/tool.sh"
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="jpg", recurse=True,
            dry_run=True, verbose=True, script=script),
            ["bash", script, "-r", "-e", "jpg", "-n", "-v", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="cr2", script=script),
            ["bash", script, "-e", "cr2", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="cr3", script=script),
            ["bash", script, "-e", "cr3", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="crw", script=script),
            ["bash", script, "-e", "crw", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="raf", script=script),
            ["bash", script, "-e", "raf", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="rw2", script=script),
            ["bash", script, "-e", "rw2", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="orf", script=script),
            ["bash", script, "-e", "orf", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="nrw", script=script),
            ["bash", script, "-e", "nrw", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="sr2", script=script),
            ["bash", script, "-e", "sr2", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="srf", script=script),
            ["bash", script, "-e", "srf", "/photos"])
        self.assertEqual(gui.build_other_command(
            "Rename RAW/JPG/CR2", directory="/photos", extension="arw", script=script),
            ["bash", script, "-e", "arw", "/photos"])
        for extension in ("3fr", "iiq", "pef", "x3f", "gpr"):
            self.assertEqual(gui.build_other_command(
                "Rename RAW/JPG/CR2", directory="/photos", extension=extension, script=script),
                ["bash", script, "-e", extension, "/photos"])
        self.assertEqual(gui.build_other_command(
            "Azure report", account="acct", report_file="/tmp/report.xlsx", script=script),
            ["bash", script, "-a", "acct", "-d", "/tmp/report.xlsx"])
        self.assertEqual(gui.build_other_command(
            "Prune RAWs", account="acct", prefix="photos/", delete=True, list_blobs=True,
            dry_run=True, script=script),
            ["bash", script, "-a", "acct", "-p", "photos/", "-D", "-n", "-l"])
        self.assertEqual(gui.build_other_command(
            "Archive container", account="acct", container="photos", script=script),
            ["bash", script, "-a", "acct", "-c", "photos", "-y"])
        self.assertEqual(gui.build_other_command(
            "Unarchive container", account="acct", container="photos", prefix="a/b",
            tier="Cool", dry_run=True, script=script),
            ["bash", script, "-a", "acct", "-c", "photos", "-p", "a/b", "-t", "Cool", "-n"])
    def test_other_command_rejects_invalid_inputs(self):
        for name, options in (("Rename RAW/JPG/CR2", {"extension": "tif"}),
                              ("Azure report", {"account": ""}),
                              ("Archive container", {"account": "acct"}),
                              ("Unarchive container", {"account": "acct", "container": "c",
                                                       "tier": "Archive"}),
                              ("Azure report", {"dry_run": True}),
                              ("Check prerequisites", {}),
                              ("Install prerequisites", {}),
                              ("Update dependencies", {}),
                              ("unknown", {})):
            with self.subTest(name=name), self.assertRaises(ValueError):
                gui.build_other_command(name, script="/x/tool.sh", **options)

    def setUp(self):
        platform = mock.patch.object(gui.sys, "platform", "darwin")
        platform.start()
        self.addCleanup(platform.stop)

    def test_windows_commands_use_powershell_scripts_and_parameters(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            self.assertEqual(
                gui.build_import_command(
                    r"D:\Photos", "Event", owner="Me", photographer="Jane",
                    source="E:\\", date="20261017", eject=True, wait_for_card=True,
                    dry_run=True, skip_dng=True, script=None),
                ["powershell.exe", "-NoProfile", "-File",
                 str(ROOT / "workflow" / "phototools_import_photos.ps1"),
                 "-EventName", "Event", "-Destination", r"D:\Photos",
                 "-CopyrightOwner", "Me", "-Photographer", "Jane", "-Source", "E:\\",
                 "-Date", "20261017", "-SkipDng", "-DryRun"])
            self.assertEqual(
                gui.build_import_command(r"D:\Photos", "Event", keywords=" wedding,Detroit ", script=None)[-2:],
                ["-Keywords", "wedding,Detroit"])
            self.assertEqual(
                gui.build_rename_dng_command("Event", r"D:\Photos\DNG", dry_run=True,
                                              verbose=True, script=r"C:\tools\rename.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\tools\rename.ps1",
                 "-EventName", "Event", "-DryRun", "-VerboseLog",
                 "-Directory", r"D:\Photos\DNG"])
            self.assertEqual(
                gui.build_upload_command("acct", "container", r"D:\Photos", prefix="2026",
                                         tier="Cool", create="yes", overwrite=True,
                                         dry_run=True, verbose=True, script=r"C:\upload.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\upload.ps1",
                 "-Account", "acct", "-Upload", r"container=D:\Photos", "-Prefix", "2026",
                 "-Tier", "Cool", "-CreateContainers", "yes", "-Overwrite", "-DryRun",
                 "-VerboseLog"])
            self.assertEqual(
                gui.build_upload_command("acct", "container", r"D:\Photos", retry=True,
                                         script=r"C:\upload.ps1")[-1], "-RetryMode")
            self.assertIn("-WaitForCard", gui.build_import_command(
                r"D:\Photos", "Event", eject=True, wait_for_card=True,
                script=r"C:\import.ps1"))
            self.assertTrue(gui.find_script("phototools_import_photos.sh").endswith(
                "phototools_import_photos.ps1"))

    def test_windows_set_location_command(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            self.assertEqual(
                gui.build_set_location_command(
                    r"D:\Photos\20261017\DNG", city="Detroit", state="Michigan",
                    country="United States", recurse=True, force=True,
                    dry_run=True, verbose=True, script=r"C:\set-location.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\set-location.ps1",
                 "-City", "Detroit", "-State", "Michigan", "-Country", "United States",
                 "-Recurse", "-Force", "-DryRun", "-VerboseLog",
                 "-Directory", r"D:\Photos\20261017\DNG"])

    def test_windows_cloud_utility_parameters(self):
        with mock.patch.object(gui.sys, "platform", "win32"), \
             mock.patch.object(gui.shutil, "which", return_value=None):
            self.assertEqual(
                gui.build_other_command(
                    "Rename RAW/JPG/CR2", directory=r"D:\Photos", extension="cr2",
                    recurse=True, dry_run=True, script=r"C:\rename.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\rename.ps1",
                 "-Recurse", "-Extension", "cr2", "-DryRun", r"D:\Photos"])
            self.assertEqual(
                gui.build_other_command(
                    "Azure report", account="acct", report_file=r"D:\report.xlsx",
                    verbose=True, script=r"C:\report.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\report.ps1",
                 "-Account", "acct", "-Detail", r"D:\report.xlsx", "-VerboseLog"])
            self.assertEqual(
                gui.build_other_command(
                    "Prune RAWs", account="acct", container="photos", prefix="2026",
                    delete=True, list_blobs=True, script=r"C:\prune.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\prune.ps1",
                 "-Account", "acct", "-Container", "photos", "-Prefix", "2026",
                 "-Delete", "-Yes", "-List"])
            self.assertEqual(
                gui.build_other_command(
                    "Archive container", account="acct", container="photos", dry_run=True,
                    script=r"C:\archive.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\archive.ps1",
                 "-Account", "acct", "-Container", "photos", "-DryRun"])
            self.assertEqual(
                gui.build_other_command(
                    "Unarchive container", account="acct", container="photos", prefix="a/b",
                    tier="Cool", script=r"C:\unarchive.ps1"),
                ["powershell.exe", "-NoProfile", "-File", r"C:\unarchive.ps1",
                 "-Account", "acct", "-Container", "photos", "-Path", "a/b", "-Tier", "Cool",
                 "-Yes"])


class DateFolderTest(unittest.TestCase):
    def test_find_date_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "20261018" / "DNG").mkdir(parents=True)
            (root / "20261017" / "DNG").mkdir(parents=True)
            (root / "20261019" / "NEF").mkdir(parents=True)
            (root / "notes" / "DNG").mkdir(parents=True)
            self.assertEqual(gui.find_date_folders(tmp), ["20261017", "20261018"])
            self.assertEqual(gui.find_date_folders(str(root / "missing")), [])
            self.assertEqual(gui.find_date_folders(""), [])


class SettingsTest(unittest.TestCase):
    def test_defaults_from_environment_and_saved_file(self):
        env = {"PHOTO_IMPORT_DEST": "/Volumes/photos", "PHOTO_AZ_ACCOUNT": "acct",
               "AWS_BUCKET": "bucket-from-env"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gui.json"
            self.assertEqual(gui.load_settings(path, env)["dest"], "/Volumes/photos")
            self.assertEqual(gui.load_settings(path, env)["photographer"], "")
            self.assertEqual(
                gui.load_settings(path, {"PHOTO_PHOTOGRAPHER": "Jane"})["photographer"], "Jane")
            self.assertEqual(gui.load_settings(path, env)["keywords"], "")
            self.assertEqual(
                gui.load_settings(path, {"PHOTO_KEYWORDS": "a,b"})["keywords"], "a,b")
            self.assertEqual(gui.load_settings(path, env)["contact_email"], "")
            self.assertEqual(
                gui.load_settings(path, {"PHOTO_CONTACT_EMAIL": "a@b.c", "PHOTO_CONTACT_PHONE": "555",
                                         "PHOTO_CONTACT_WEBSITE": "b.c"})["contact_website"], "b.c")
            self.assertEqual(gui.load_settings(path, env)["import_city"], "")
            self.assertEqual(gui.load_settings(path, env)["import_state"], "")
            self.assertEqual(gui.load_settings(path, env)["import_country"], "")
            path.write_text("not json")
            self.assertEqual(gui.load_settings(path, env)["account"], "acct")
            self.assertEqual(gui.load_settings(path, env)["aws_bucket"], "bucket-from-env")
            settings = gui.default_settings(env)
            settings.update(event="My Event", dest="/other", aws_bucket="saved-bucket",
                            aws_prefix="2026")
            gui.save_settings(settings, path)
            loaded = gui.load_settings(path, env)
            self.assertEqual((loaded["event"], loaded["dest"]), ("My Event", "/other"))
            self.assertEqual((loaded["aws_bucket"], loaded["aws_prefix"]), ("saved-bucket", "2026"))
            path.write_text(json.dumps({"dest": 5, "unknown": "x"}))
            loaded = gui.load_settings(path, env)
            self.assertEqual(loaded["dest"], "/Volumes/photos")
            self.assertNotIn("unknown", loaded)


class StampLineTest(unittest.TestCase):
    def test_prefixes_the_date_and_time(self):
        now = datetime.datetime(2026, 10, 17, 20, 18, 45)
        self.assertEqual(gui.stamp_line("Copied 3 files", now), "[2026-10-17 20:18:45] Copied 3 files")

    def test_leaves_blank_lines_alone(self):
        self.assertEqual(gui.stamp_line(""), "")

    def test_defaults_to_the_current_time(self):
        self.assertRegex(gui.stamp_line("x"), r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] x$")


class RunnerTest(unittest.TestCase):
    def run_commands(self, commands):
        lines = []
        runner = gui.Runner()
        return runner.run(commands, lines.append), lines

    def test_runs_commands_in_order_and_captures_output(self):
        code, lines = self.run_commands([
            [sys.executable, "-u", "-c", "print('one'); import sys; print('two', file=sys.stderr)"],
            [sys.executable, "-c", "print('three')"]])
        self.assertEqual(code, 0)
        self.assertEqual([l for l in lines if not l.startswith("$ ")], ["one", "two", "three"])

    def test_stops_at_first_failure(self):
        code, lines = self.run_commands([
            [sys.executable, "-c", "raise SystemExit(3)"],
            [sys.executable, "-c", "print('never')"]])
        self.assertEqual(code, 3)
        self.assertNotIn("never", lines)
        self.assertIn("Failed with exit code 3.", lines)

    def test_missing_program(self):
        code, lines = self.run_commands([["/no/such/program"]])
        self.assertEqual(code, 127)

    def test_interactive_card_responses_reach_the_process(self):
        runner = gui.Runner()
        prompts = queue.Queue()
        lines = []
        result = []

        def emit(line):
            lines.append(line)
            if line == "Insert another card and press Enter to check, or enter q to finish:":
                prompts.put(line)

        script = ("import sys\n"
                  "for _ in range(2):\n"
                  " print('Insert another card and press Enter to check, or enter q to finish:', flush=True)\n"
                  " print('received=' + repr(sys.stdin.readline()), flush=True)\n")
        worker = threading.Thread(target=lambda: result.append(
            runner.run([[sys.executable, "-u", "-c", script]], emit, interactive=True)))
        worker.start()
        try:
            prompts.get(timeout=10)
            runner.send_input("")
            prompts.get(timeout=10)
            runner.send_input("q")
            worker.join(10)
            self.assertFalse(worker.is_alive())
            self.assertEqual(result, [0])
            self.assertIn("received='\\n'", lines)
            self.assertIn("received='q\\n'", lines)
        finally:
            if worker.is_alive():
                runner.stop()
                worker.join(10)

    def test_sending_input_without_interactive_process_fails(self):
        with self.assertRaises(RuntimeError):
            gui.Runner().send_input("")

    @unittest.skipIf(os.name == "nt", "uses executable shell stubs")
    def test_real_importers_wait_for_card_responses(self):
        interpreters = [("shell", shutil.which("bash"))]
        if shutil.which("pwsh"):
            interpreters.append(("powershell", shutil.which("pwsh")))
        for platform, executable in interpreters:
            for response in ("", "q"):
                with self.subTest(platform=platform, response=response), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    for directory in ("card/DCIM", "photos", "bin"):
                        (root / directory).mkdir(parents=True)
                    for name in ("exiftool", "diskutil"):
                        stub = root / "bin" / name
                        stub.write_text("#!/bin/sh\nexit 0\n")
                        stub.chmod(0o755)
                    if platform == "shell":
                        (root / "bin" / "exiftool").write_text(
                            "#!/usr/bin/env python3\n"
                            "import pathlib, sys\n"
                            "args = sys.argv[1:]\n"
                            "if '-@' in args:\n"
                            " for path in pathlib.Path(args[args.index('-@') + 1]).read_text().splitlines():\n"
                            "  print(path + '\\t20261017101845\\t12')\n")
                    env = dict(os.environ, PATH=str(root / "bin") + os.pathsep + os.environ.get("PATH", ""))
                    if platform == "shell":
                        command = [executable, str(ROOT / "workflow" / "phototools_import_photos.sh"),
                                   "-e", "Event", "-s", str(root / "card"), "-d", str(root / "photos"),
                                   "-D", "20261017", "-x", "-w", "-k"]
                    else:
                        command = [executable, "-NoProfile", "-File",
                                   str(ROOT / "workflow" / "phototools_import_photos.ps1"),
                                   "-EventName", "Event", "-Source", str(root / "card"),
                                   "-Destination", str(root / "photos"), "-Date", "20261017",
                                   "-Eject", "-WaitForCard", "-SkipDng"]
                    runner = gui.Runner(env)
                    prompts = queue.Queue()
                    lines = []
                    result = []

                    def emit(line):
                        lines.append(line)
                        if line.rstrip(":") == gui.CARD_PROMPT:
                            prompts.put(line)

                    worker = threading.Thread(target=lambda: result.append(
                        runner.run([command], emit, interactive=True)))
                    worker.start()
                    try:
                        try:
                            prompts.get(timeout=30)
                        except queue.Empty:
                            self.fail("Import did not prompt:\n" + "\n".join(lines))
                        if not response:
                            (root / "card" / "DCIM" / "next.X3F").write_bytes(b"replacement card")
                        runner.send_input(response)
                        if not response:
                            try:
                                prompts.get(timeout=30)
                            except queue.Empty:
                                self.fail("Import did not prompt again:\n" + "\n".join(lines))
                            runner.send_input("q")
                        worker.join(30)
                        self.assertFalse(worker.is_alive())
                        self.assertEqual(result, [0], "\n".join(lines))
                        self.assertEqual(any("Checking replacement card" in line for line in lines),
                                         not response)
                        if not response:
                            self.assertEqual((root / "photos" / "20261017" / "X3F" /
                                              "next.X3F").read_bytes(), b"replacement card")
                    finally:
                        if worker.is_alive():
                            runner.stop()
                            worker.join(10)

    @unittest.skipIf(sys.platform == "win32", "Shell uploader runs on macOS")
    def test_s3_preview_runs_uploader_with_aws_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "photo folder"
            source.mkdir()
            aws = root / "aws"
            aws.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            aws.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ.get("PATH", ""))
            command = gui.build_aws_upload_command(
                "photos", str(source), prefix="2026", dry_run=True)
            lines = []
            code = gui.Runner(env).run([command], lines.append)
            self.assertEqual(code, 0, "\n".join(lines))
            self.assertIn("s3://photos/2026", lines)
            self.assertIn("--dryrun", lines)
            self.assertNotIn("--delete", lines)

    def test_stop(self):
        runner = gui.Runner()
        lines = []
        started = threading.Event()

        def emit(line):
            lines.append(line)
            if line == "started":
                started.set()

        result = []
        worker = threading.Thread(target=lambda: result.append(runner.run(
            [[sys.executable, "-u", "-c", "print('started'); import time; time.sleep(60)"],
             [sys.executable, "-c", "print('never')"]], emit)))
        worker.start()
        self.assertTrue(started.wait(30))
        begin = time.time()
        runner.stop()
        worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertLess(time.time() - begin, 20)
        self.assertEqual(result, [130])
        self.assertIn("Stopped.", lines)
        self.assertNotIn("never", lines)


class InstallGuiTest(unittest.TestCase):
    def test_install_and_uninstall_gui(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            for directory in ("install", "tools", "cloud", "gui"):
                (repo / directory).mkdir(parents=True)
            for script in ("install.sh", "uninstall.sh"):
                shutil.copy2(ROOT / "install" / script, repo / "install" / script)
            (repo / "tools" / "phototools_prereqs.sh").write_text("#!/bin/bash\nexit 0\n")
            (repo / "cloud" / "phototools_upload_azure.sh").write_text("#!/bin/bash\n")
            for name in ("phototools_gui.command", "phototools_gui.py", "other.py"):
                (repo / "gui" / name).write_text("x\n")
            dest = root / "bin"

            def run(script):
                subprocess.run(["bash", str(repo / "install" / script), "-d", str(dest)],
                               capture_output=True, text=True, check=True)

            run("install.sh")
            for name in ("phototools_gui.command", "phototools_gui.py"):
                self.assertEqual((dest / name).stat().st_mode & 0o777, 0o755)
            self.assertFalse((dest / "other.py").exists())
            run("uninstall.sh")
            for name in ("phototools_gui.command", "phototools_gui.py"):
                self.assertFalse((dest / name).exists())


class GuiStartupTest(unittest.TestCase):
    def test_import_location_fields_append_set_location_command(self):
        app = gui.App.__new__(gui.App)
        app.flags = {name: mock.Mock(**{"get.return_value": False})
                     for name in ("skip_dng", "no_zip", "verify", "force", "eject",
                                  "wait_for_card", "today", "overwrite", "retry")}
        app.dest = mock.Mock(get=lambda: "/photos")
        app.event = mock.Mock(get=lambda: "Event")
        app.owner = mock.Mock(get=lambda: "")
        app.photographer = mock.Mock(get=lambda: "")
        app.keywords = mock.Mock(get=lambda: "")
        app.caption = mock.Mock(get=lambda: "")
        app.contact_email = mock.Mock(get=lambda: "")
        app.contact_phone = mock.Mock(get=lambda: "")
        app.contact_website = mock.Mock(get=lambda: "")
        app.source = mock.Mock(get=lambda: "")
        app.date = mock.Mock(get=lambda: "20261017")
        app.import_city = mock.Mock(get=lambda: "Detroit")
        app.import_state = mock.Mock(get=lambda: "Michigan")
        app.import_country = mock.Mock(get=lambda: "United States")
        app.verbose = mock.Mock(get=lambda: False)
        app._start = mock.Mock()

        app.import_photos(False)
        build = app._start.call_args.args[0]
        commands = build()
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[1][-7:-1],
                         ["-c", "Detroit", "-s", "Michigan", "-C", "United States"])
        self.assertEqual(commands[1][-1], "/photos/20261017/DNG")

    def test_import_enables_card_input_only_for_waiting_real_runs(self):
        app = gui.App.__new__(gui.App)
        app.flags = {name: mock.Mock(**{"get.return_value": False})
                     for name in ("skip_dng", "no_zip", "verify", "force", "eject",
                                  "wait_for_card", "today", "overwrite", "retry")}
        app.flags["eject"].get.return_value = True
        app.flags["wait_for_card"].get.return_value = True
        app._start = mock.Mock()
        app.import_photos(False)
        self.assertTrue(app._start.call_args.kwargs["card_input"])
        app.import_photos(True)
        self.assertFalse(app._start.call_args.kwargs["card_input"])
        app.flags["wait_for_card"].get.return_value = False
        app.import_photos(False)
        self.assertFalse(app._start.call_args.kwargs["card_input"])

    def test_card_prompt_controls_follow_output_and_send_responses(self):
        app = gui.App.__new__(gui.App)
        app.output_queue = queue.Queue()
        app.root = mock.Mock()
        app.runner = mock.Mock()
        app.card_input_active = True
        app.card_check_button = mock.Mock()
        app.card_finish_button = mock.Mock()
        app._append = mock.Mock()

        for response in ("", "q"):
            app.output_queue.put(("card_prompt",))
            app._drain_output()
            app.card_check_button.configure.assert_called_with(state="normal")
            app.card_finish_button.configure.assert_called_with(state="normal")
            app._respond_to_card_prompt(response)
            app.runner.send_input.assert_called_with(response)
            app.card_check_button.configure.assert_called_with(state="disabled")
            app.card_finish_button.configure.assert_called_with(state="disabled")

        app.card_input_active = False
        app.output_queue.put(("card_prompt",))
        app._drain_output()
        app.card_check_button.configure.assert_called_with(state="disabled")

    def test_card_response_failure_is_reported(self):
        app = gui.App.__new__(gui.App)
        app.runner = mock.Mock()
        app.runner.send_input.side_effect = BrokenPipeError("closed")
        app._set_card_input = mock.Mock()
        app._append = mock.Mock()
        fake_messagebox = mock.Mock()
        with mock.patch.object(gui, "messagebox", fake_messagebox, create=True):
            app._respond_to_card_prompt("q")
        self.assertIn("closed", fake_messagebox.showerror.call_args.args[1])
        app._append.assert_not_called()

    def test_start_connects_card_prompt_to_response_controls(self):
        app = gui.App.__new__(gui.App)
        app.runner = None
        app.output_queue = queue.Queue()
        app.root = mock.Mock()
        app.status = mock.Mock()
        app.timestamps = mock.Mock(get=lambda: False)
        app._save = mock.Mock()
        app._append = mock.Mock()
        app._set_busy = mock.Mock()
        app._set_card_input = mock.Mock()
        script = ("import sys\n"
                  "print('Insert another card and press Enter to check, or enter q to finish:', flush=True)\n"
                  "print('received=' + repr(sys.stdin.readline()), flush=True)\n")
        app._start(lambda: [[sys.executable, "-u", "-c", script]], "Import", card_input=True)
        try:
            deadline = time.monotonic() + 10
            while mock.call(True) not in app._set_card_input.call_args_list and time.monotonic() < deadline:
                app._drain_output()
                time.sleep(0.01)
            app._set_card_input.assert_called_with(True)
            app._respond_to_card_prompt("q")
            while app.runner is not None and time.monotonic() < deadline:
                app._drain_output()
                time.sleep(0.01)
            self.assertIsNone(app.runner)
            app._append.assert_any_call("received='q\\n'", stamp=False)
            app._set_card_input.assert_called_with(False)
        finally:
            if app.runner is not None:
                app.stop()

    def test_upload_provider_selector_switches_forms_and_actions(self):
        app = gui.App.__new__(gui.App)
        app.notebook = mock.Mock()
        app.upload_method = mock.Mock()
        app.upload_method.get.return_value = "Azure"
        for name in ("account", "container", "upload_dir", "prefix", "tier", "create",
                     "aws_bucket", "aws_upload_dir", "aws_prefix"):
            setattr(app, name, mock.Mock())
        app.flags = {"overwrite": mock.Mock(), "retry": mock.Mock()}
        app._entry_row = mock.Mock()
        app._check = mock.Mock()
        app._buttons = mock.Mock()
        app.upload = mock.Mock()
        app.upload_aws = mock.Mock()
        tab, forms, azure, aws = (mock.Mock() for _ in range(4))
        chooser = mock.Mock()
        fake_ttk = types.SimpleNamespace(
            Frame=mock.Mock(side_effect=[tab, forms, azure, aws]),
            Label=mock.Mock(), Combobox=mock.Mock(side_effect=[chooser, mock.Mock(), mock.Mock()]))
        with mock.patch.object(gui, "ttk", fake_ttk, create=True):
            app._build_upload_tab()

        app.notebook.add.assert_called_once_with(tab, text="4. Upload")
        self.assertEqual(fake_ttk.Combobox.call_args_list[0].kwargs["values"], ("Azure", "AWS S3"))
        azure.grid_remove.assert_not_called()
        aws.grid_remove.assert_called_once()
        app.upload_method.get.return_value = "AWS S3"
        chooser.bind.call_args.args[1](None)
        azure.grid_remove.assert_called_once()
        self.assertEqual(aws.grid.call_count, 2)

        azure_buttons, aws_buttons = app._buttons.call_args_list
        azure_buttons.args[2]()
        aws_buttons.args[3]()
        app.upload.assert_called_once_with(True)
        app.upload_aws.assert_called_once_with(False)

    def test_s3_upload_action_builds_preview_and_upload(self):
        app = gui.App.__new__(gui.App)
        app.aws_bucket = mock.Mock(get=lambda: "photos")
        app.aws_upload_dir = mock.Mock(get=lambda: "/my photos")
        app.aws_prefix = mock.Mock(get=lambda: "2026")
        app.verbose = mock.Mock(get=lambda: True)
        app._start = mock.Mock()
        with mock.patch.object(gui.sys, "platform", "darwin"):
            for dry_run in (True, False):
                app.upload_aws(dry_run)
                build, title = app._start.call_args.args
                command = build()[0]
                self.assertEqual(command[2:6], ["-b", "photos", "-p", "2026"])
                self.assertEqual(command[-1], "/my photos")
                self.assertEqual("-n" in command, dry_run)
                self.assertIn("-v", command)
                self.assertEqual(title, "S3 upload preview" if dry_run else "S3 upload")

    @unittest.skipIf(gui.tk is None, "tkinter is not installed")
    def test_other_selector_excludes_maintenance_tools(self):
        app = mock.Mock()
        app.action_buttons = []
        with mock.patch.object(gui.ttk, "Frame"), \
             mock.patch.object(gui.ttk, "Label"), \
             mock.patch.object(gui.ttk, "Button"), \
             mock.patch.object(gui.ttk, "Combobox") as combobox:
            gui.App._build_other_tab(app)
        choices = combobox.call_args_list[0].kwargs["values"]
        self.assertEqual(choices, ("Rename RAW/JPG/CR2", "Set location", "Azure report",
                                   "Prune RAWs", "Archive container", "Unarchive container"))

    @unittest.skipIf(gui.tk is None, "tkinter is not installed")
    def test_exit_button_closes_window(self):
        app = gui.App.__new__(gui.App)
        app.root = mock.Mock()
        app.verbose = mock.Mock()
        app.status = mock.Mock()
        with mock.patch.object(gui.ttk, "Frame"), \
             mock.patch.object(gui.ttk, "Checkbutton"), \
             mock.patch.object(gui.ttk, "Button") as button, \
             mock.patch.object(gui.ttk, "Label"), \
             mock.patch.object(gui, "ScrolledText"):
            app._build_output()

        exit_call = next(call for call in button.call_args_list
                         if call.kwargs.get("text") == "Exit")
        exit_call.kwargs["command"]()
        app.root.destroy.assert_called_once_with()

    @unittest.skipIf(gui.tk is None, "tkinter is not installed")
    def test_cloud_action_requires_confirmation(self):
        app = gui.App.__new__(gui.App)
        app.runner = None
        app._save = mock.Mock()
        with mock.patch.object(gui.messagebox, "askyesno", return_value=False) as confirm:
            app.other_tool = mock.Mock(get=lambda: "Prune RAWs")
            app.account = mock.Mock(get=lambda: "acct")
            app.container = mock.Mock(get=lambda: "")
            app.other_prune_prefix = mock.Mock(get=lambda: "photos/")
            app.other_unarchive_path = mock.Mock(get=lambda: "")
            app.other_delete = mock.Mock(get=lambda: True)
            app.other_directory = mock.Mock(get=lambda: "")
            app.other_extension = mock.Mock(get=lambda: "nef")
            app.other_recurse = mock.Mock(get=lambda: False)
            app.other_report_file = mock.Mock(get=lambda: "")
            app.other_list = mock.Mock(get=lambda: False)
            app.other_tier = mock.Mock(get=lambda: "Hot")
            app.verbose = mock.Mock(get=lambda: False)
            app.run_other(False)
        self.assertIn("PERMANENTLY DELETE", confirm.call_args.args[1])
        self.assertIn("ALL containers", confirm.call_args.args[1])
        app._save.assert_not_called()
        self.assertIsNone(app.runner)

    def test_old_macos_tk_reports_an_error_before_opening_window(self):
        with mock.patch.object(gui.sys, "platform", "darwin"), \
             mock.patch.object(gui, "tk", types.SimpleNamespace(TkVersion=8.5)):
            with self.assertRaisesRegex(SystemExit, "outdated Tk"):
                gui.main()

    @unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
    def test_launcher_selects_versioned_python_with_compatible_tk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launcher = root / "phototools_gui.command"
            source = (ROOT / "gui" / "phototools_gui.command").read_text()
            source = source.replace("/opt/homebrew/bin:/usr/local/bin:", "")
            launcher.write_text(source)
            for name, result in (("python3", 1), ("python3.14", 0)):
                python = root / name
                python.write_text(
                    "#!/bin/sh\n"
                    f'if [ "$1" = "-c" ]; then exit {result}; fi\n'
                    'printf "%s\\n" "$0" "$@"\n')
                python.chmod(0o755)
            result = subprocess.run(
                [shutil.which("zsh"), str(launcher), "example"], env={"PATH": str(root)},
                capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(),
                             [str(root / "python3.14"),
                              str(root.resolve() / "phototools_gui.py"), "example"])


if __name__ == "__main__":
    unittest.main()
