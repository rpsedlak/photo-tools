import importlib.util
import json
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

    def test_import_preview_never_ejects(self):
        cmd = gui.build_import_command("/d", "E", dry_run=True, eject=True, script=IMPORT)
        self.assertIn("-n", cmd)
        self.assertNotIn("-x", cmd)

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
        env = {"PHOTO_IMPORT_DEST": "/Volumes/photos", "PHOTO_AZ_ACCOUNT": "acct"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gui.json"
            self.assertEqual(gui.load_settings(path, env)["dest"], "/Volumes/photos")
            path.write_text("not json")
            self.assertEqual(gui.load_settings(path, env)["account"], "acct")
            settings = gui.default_settings(env)
            settings.update(event="My Event", dest="/other")
            gui.save_settings(settings, path)
            loaded = gui.load_settings(path, env)
            self.assertEqual((loaded["event"], loaded["dest"]), ("My Event", "/other"))
            path.write_text(json.dumps({"dest": 5, "unknown": "x"}))
            loaded = gui.load_settings(path, env)
            self.assertEqual(loaded["dest"], "/Volumes/photos")
            self.assertNotIn("unknown", loaded)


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
