#!/usr/bin/env python3
"""phototools_gui.py — a Mac graphical front end for the photo-tools workflow.

The window follows the procedure in README.md, one tab per step:

  1. Import        phototools_import_photos.sh  (copy, rename, convert to DNG)
  2. Rename DNGs   phototools_rename_dng.sh     (once per date's DNG folder)
  3. Process       open the event in Lightroom or a similar application
  4. Upload        phototools_upload_azure.sh   (with a retry mode for failures)

Every step has a Preview button (the script's dry run, -n) and a button that
does the work. The scripts' output is shown live in the window. The GUI only
builds the same command lines you would type in Terminal; it uses no Python
packages beyond the standard library (tkinter ships with Python; with Homebrew
Python install it with `brew install python-tk`).

Usage:
  phototools_gui.py
"""

import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
except ImportError:  # no Tk: the command builders below still work
    tk = None

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_SUBDIRS = ("workflow", "cloud")
CONFIG_PATH = Path.home() / ".phototools_gui.json"

# Apps started from Finder get a minimal PATH, without Homebrew's tools.
EXTRA_PATH = ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin")

DATE_RE = re.compile(r"^[12][0-9]{3}[01][0-9][0-3][0-9]$")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
TIERS = ("", "Hot", "Cool", "Cold", "Archive")
CREATE_CHOICES = ("no", "yes")


# ---------- locating the scripts and building commands -----------------------

def tool_env(base=None):
    """The environment for the scripts: `base` with Homebrew's folders on PATH."""
    env = dict(os.environ if base is None else base)
    parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    for extra in EXTRA_PATH:
        if extra not in parts:
            parts.append(extra)
    env["PATH"] = os.pathsep.join(parts)
    return env


def find_script(name, env=None):
    """Find a tool script next to this file, in the repository, or on PATH."""
    candidates = [SCRIPT_DIR / name]
    candidates += [SCRIPT_DIR.parent / sub / name for sub in REPO_SUBDIRS]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name, path=tool_env(env)["PATH"])
    if found:
        return found
    raise FileNotFoundError(
        f"{name} not found. Run install/install.sh, or start the GUI from the repository.")


def _require(value, what):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{what} is required.")
    return value


def build_import_command(dest, event, *, owner="", source="", date="", dry_run=False,
                         eject=False, skip_dng=False, no_zip=False, verify=False,
                         force=False, verbose=False, script=None):
    cmd = ["bash", script or find_script("phototools_import_photos.sh"),
           "-e", _require(event, "Event name"), "-d", _require(dest, "Destination")]
    if owner.strip():
        cmd += ["-c", owner.strip()]
    if source.strip():
        cmd += ["-s", source.strip()]
    if date.strip():
        if not DATE_RE.match(date.strip()):
            raise ValueError("Date folder must look like YYYYMMDD.")
        cmd += ["-D", date.strip()]
    for flag, enabled in (("-V", verify), ("-k", skip_dng), ("-z", no_zip), ("-F", force),
                          ("-x", eject and not dry_run), ("-n", dry_run), ("-v", verbose)):
        if enabled:
            cmd.append(flag)
    return cmd


def build_rename_dng_command(event, directory, *, dry_run=False, verbose=False, script=None):
    cmd = ["bash", script or find_script("phototools_rename_dng.sh"),
           "-e", _require(event, "Event name")]
    if dry_run:
        cmd.append("-n")
    if verbose:
        cmd.append("-v")
    cmd.append(_require(directory, "DNG folder"))
    return cmd


def build_upload_command(account, container, directory, *, prefix="", tier="", create="no",
                         retry=False, overwrite=False, dry_run=False, verbose=False,
                         script=None):
    container = _require(container, "Container")
    if "=" in container:
        raise ValueError("Container must not contain '='.")
    if tier not in TIERS:
        raise ValueError(f"Tier must be one of: {', '.join(t for t in TIERS if t)}.")
    if create not in CREATE_CHOICES:
        raise ValueError("Create missing container must be yes or no.")
    cmd = ["bash", script or find_script("phototools_upload_azure.sh"),
           "-a", _require(account, "Storage account"),
           "-u", f"{container}={_require(directory, 'Folder to upload')}"]
    if prefix.strip():
        cmd += ["-p", prefix.strip()]
    if tier:
        cmd += ["-T", tier]
    if retry:
        cmd.append("-R")
    else:
        cmd += ["-c", create]   # not used by retry mode
    for flag, enabled in (("-O", overwrite), ("-n", dry_run), ("-v", verbose)):
        if enabled:
            cmd.append(flag)
    return cmd


def find_date_folders(dest):
    """Names of the YYYYMMDD folders in `dest` that have a DNG/ folder."""
    root = Path(dest.strip()) if dest and dest.strip() else None
    if root is None or not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir()
                  if DATE_RE.match(p.name) and (p / "DNG").is_dir())


# ---------- settings ----------------------------------------------------------

def default_settings(env=None):
    env = os.environ if env is None else env
    return {
        "dest": env.get("PHOTO_IMPORT_DEST", ""),
        "event": "",
        "owner": env.get("PHOTO_COPYRIGHT_OWNER", ""),
        "account": env.get("PHOTO_AZ_ACCOUNT", ""),
        "container": "",
        "prefix": "",
        "tier": "",
    }


def load_settings(path=CONFIG_PATH, env=None):
    settings = default_settings(env)
    try:
        saved = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict):
        for key in settings:
            if isinstance(saved.get(key), str):
                settings[key] = saved[key]
    return settings


def save_settings(settings, path=CONFIG_PATH):
    try:
        Path(path).write_text(json.dumps(settings, indent=2))
    except OSError:
        pass   # settings are a convenience; never block a run


# ---------- running commands --------------------------------------------------

class Runner:
    """Runs commands one after another, passing their output to `emit` line by
    line. Stops at the first failure. `stop()` may be called from any thread."""

    def __init__(self, env=None):
        self.env = tool_env(env)
        self._lock = threading.Lock()
        self._proc = None
        self._stopped = False

    def run(self, commands, emit):
        """Returns 0 when every command succeeded, else the failing exit code
        (130 if stopped, 127 if a program could not be started)."""
        for cmd in commands:
            emit("$ " + " ".join(shlex.quote(c) for c in cmd))
            with self._lock:
                if self._stopped:
                    break
                try:
                    proc = self._proc = subprocess.Popen(
                        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, errors="replace",
                        env=self.env, start_new_session=True)
                except OSError as exc:
                    emit(f"Error: cannot run {cmd[0]}: {exc}")
                    return 127
            for line in proc.stdout:
                emit(ANSI_RE.sub("", line.rstrip("\r\n")))
            proc.stdout.close()
            code = proc.wait()
            with self._lock:
                self._proc = None
                if self._stopped:
                    break
            if code != 0:
                emit(f"Failed with exit code {code}.")
                return code
        if self._stopped:
            emit("Stopped.")
            return 130
        return 0

    def stop(self):
        with self._lock:
            self._stopped = True
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass


# ---------- the window --------------------------------------------------------

def open_in_file_manager(path):
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen([opener, path], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Photo Tools")
        root.minsize(760, 640)
        self.settings = load_settings()
        self.runner = None
        self.output_queue = queue.Queue()
        self.action_buttons = []

        s = self.settings
        self.dest = tk.StringVar(value=s["dest"])
        self.event = tk.StringVar(value=s["event"])
        self.owner = tk.StringVar(value=s["owner"])
        self.account = tk.StringVar(value=s["account"])
        self.container = tk.StringVar(value=s["container"])
        self.prefix = tk.StringVar(value=s["prefix"])
        self.tier = tk.StringVar(value=s["tier"])
        self.source = tk.StringVar()
        self.date = tk.StringVar()
        self.upload_dir = tk.StringVar()
        self.create = tk.StringVar(value="no")
        self.verbose = tk.BooleanVar(value=False)
        self.flags = {name: tk.BooleanVar(value=False)
                      for name in ("skip_dng", "no_zip", "verify", "force", "eject",
                                   "overwrite", "retry")}
        self.status = tk.StringVar(value="Ready.")

        self._build_shared()
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="x", padx=10, pady=4)
        self._build_import_tab()
        self._build_rename_tab()
        self._build_process_tab()
        self._build_upload_tab()
        self._build_output()
        self.refresh_dates()
        self.root.after(100, self._drain_output)

    # -- layout helpers
    def _entry_row(self, parent, row, label, var, browse=False, hint=""):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(parent, textvariable=var, width=48).grid(row=row, column=1, sticky="we", pady=3)
        if browse:
            ttk.Button(parent, text="Browse…", command=lambda: self._browse(var)
                       ).grid(row=row, column=2, padx=4)
        if hint:
            ttk.Label(parent, text=hint, foreground="gray").grid(row=row, column=3, sticky="w")
        parent.columnconfigure(1, weight=1)

    def _check(self, parent, row, text, var):
        ttk.Checkbutton(parent, text=text, variable=var).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=4)

    def _buttons(self, parent, row, preview, action, action_text):
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=0, columnspan=4, sticky="w", pady=8)
        for text, command in (("Preview (dry run)", preview), (action_text, action)):
            button = ttk.Button(frame, text=text, command=command)
            button.pack(side="left", padx=4)
            self.action_buttons.append(button)

    def _browse(self, var):
        start = var.get() or self.dest.get() or str(Path.home())
        start = start if Path(start).is_dir() else str(Path.home())
        chosen = filedialog.askdirectory(initialdir=start, title="Choose a folder")
        if chosen:
            var.set(chosen)

    def _build_shared(self):
        frame = ttk.LabelFrame(self.root, text="This event")
        frame.pack(fill="x", padx=10, pady=(10, 4))
        self._entry_row(frame, 0, "Destination folder", self.dest, browse=True,
                        hint="the photo archive disk")
        self._entry_row(frame, 1, "Event name", self.event, hint='e.g. "My Event"')

    def _build_import_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="1. Import")
        ttk.Label(tab, text="Import one SD card. Repeat for every card of the event.",
                  foreground="gray").grid(row=0, column=0, columnspan=4, sticky="w")
        self._entry_row(tab, 1, "Card (optional)", self.source, browse=True,
                        hint="blank: the volume with a DCIM folder")
        self._entry_row(tab, 2, "Copyright owner", self.owner, hint="written into each DNG")
        self._entry_row(tab, 3, "Date folder", self.date, hint="YYYYMMDD; blank: by capture date")
        self._check(tab, 4, "Skip DNG conversion (-k)", self.flags["skip_dng"])
        self._check(tab, 5, "Do not zip the NEF folders (-z)", self.flags["no_zip"])
        self._check(tab, 6, "Verify copies byte-for-byte (-V)", self.flags["verify"])
        self._check(tab, 7, "Import again, ignoring the manifest (-F)", self.flags["force"])
        self._check(tab, 8, "Eject the card when finished (-x)", self.flags["eject"])
        self._buttons(tab, 9, lambda: self.import_photos(True),
                      lambda: self.import_photos(False), "Import")

    def _build_rename_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="2. Rename DNGs")
        ttk.Label(tab, text="After ALL cards are imported, rename the DNGs of each date "
                  "to YYYYMMDD-event-NNNNN.dng.", foreground="gray"
                  ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(tab, text="Date folders").grid(row=1, column=0, sticky="nw", padx=4, pady=3)
        self.dates = tk.Listbox(tab, selectmode="extended", height=5, exportselection=False)
        self.dates.grid(row=1, column=1, sticky="we", pady=3)
        ttk.Button(tab, text="Refresh", command=self.refresh_dates).grid(
            row=1, column=2, sticky="n", padx=4)
        tab.columnconfigure(1, weight=1)
        self._buttons(tab, 2, lambda: self.rename_dngs(True),
                      lambda: self.rename_dngs(False), "Rename DNGs")

    def _build_process_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="3. Process")
        ttk.Label(tab, justify="left", text=(
            "Open the complete event/date folder in Lightroom or another photo\n"
            "application and do your selection, editing and other post-processing.\n"
            "Keep the folder structure together so the NEF, JPG, DNG and generated\n"
            "files stay part of the same event/date archive. Then go to step 4."
        )).grid(row=0, column=0, sticky="w", pady=4)
        ttk.Button(tab, text="Open destination folder", command=self.open_destination
                   ).grid(row=1, column=0, sticky="w", pady=4)

    def _build_upload_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="4. Upload")
        self._entry_row(tab, 0, "Storage account", self.account, hint="e.g. storageaccount")
        self._entry_row(tab, 1, "Container", self.container, hint="the category, e.g. my-event")
        self._entry_row(tab, 2, "Folder to upload", self.upload_dir, browse=True,
                        hint="the whole event/date folder")
        self._entry_row(tab, 3, "Folder prefix (optional)", self.prefix, hint="e.g. 2026")
        ttk.Label(tab, text="Blob tier").grid(row=4, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(tab, textvariable=self.tier, values=TIERS, width=10, state="readonly"
                     ).grid(row=4, column=1, sticky="w", pady=3)
        ttk.Label(tab, text="Create missing container").grid(row=5, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(tab, textvariable=self.create, values=CREATE_CHOICES, width=10,
                     state="readonly").grid(row=5, column=1, sticky="w", pady=3)
        self._check(tab, 6, "Replace blobs when the local file is newer (-O)", self.flags["overwrite"])
        self._check(tab, 7, "Retry failed files only (-R)", self.flags["retry"])
        ttk.Label(tab, text="Sign in first with `az login` in Terminal.", foreground="gray"
                  ).grid(row=8, column=0, columnspan=4, sticky="w", padx=4)
        self._buttons(tab, 9, lambda: self.upload(True), lambda: self.upload(False), "Upload")

    def _build_output(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Checkbutton(bar, text="Verbose (-v)", variable=self.verbose).pack(side="left")
        ttk.Button(bar, text="Exit", command=self.root.destroy).pack(side="right")
        ttk.Button(bar, text="Clear", command=self.clear_output).pack(side="right")
        self.stop_button = ttk.Button(bar, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="right", padx=4)
        self.output = ScrolledText(frame, height=14, state="disabled", wrap="word")
        self.output.pack(fill="both", expand=True, pady=4)
        ttk.Label(frame, textvariable=self.status).pack(anchor="w")

    # -- actions
    def _save(self):
        self.settings.update(dest=self.dest.get(), event=self.event.get(),
                             owner=self.owner.get(), account=self.account.get(),
                             container=self.container.get(), prefix=self.prefix.get(),
                             tier=self.tier.get())
        save_settings(self.settings)

    def refresh_dates(self):
        self.dates.delete(0, "end")
        for name in find_date_folders(self.dest.get()):
            self.dates.insert("end", name)
        self.dates.selection_set(0, "end")

    def open_destination(self):
        dest = self.dest.get().strip()
        if not Path(dest).is_dir():
            messagebox.showerror("Photo Tools", "Choose an existing destination folder first.")
            return
        open_in_file_manager(dest)

    def import_photos(self, dry_run):
        f = {k: var.get() for k, var in self.flags.items()}
        self._start(lambda: [build_import_command(
            self.dest.get(), self.event.get(), owner=self.owner.get(),
            source=self.source.get(), date=self.date.get(), dry_run=dry_run,
            eject=f["eject"], skip_dng=f["skip_dng"], no_zip=f["no_zip"],
            verify=f["verify"], force=f["force"], verbose=self.verbose.get())],
            "Import preview" if dry_run else "Import", refresh=not dry_run)

    def rename_dngs(self, dry_run):
        def build():
            names = [self.dates.get(i) for i in self.dates.curselection()]
            if not names:
                raise ValueError("Select at least one date folder (Refresh if the list is empty).")
            root = Path(self.dest.get().strip())
            return [build_rename_dng_command(self.event.get(), str(root / n / "DNG"),
                                             dry_run=dry_run, verbose=self.verbose.get())
                    for n in names]
        self._start(build, "Rename preview" if dry_run else "Rename DNGs")

    def upload(self, dry_run):
        f = {k: var.get() for k, var in self.flags.items()}
        self._start(lambda: [build_upload_command(
            self.account.get(), self.container.get(), self.upload_dir.get(),
            prefix=self.prefix.get(), tier=self.tier.get(), create=self.create.get(),
            retry=f["retry"], overwrite=f["overwrite"], dry_run=dry_run,
            verbose=self.verbose.get())],
            "Upload preview" if dry_run else ("Retry" if f["retry"] else "Upload"))

    # -- running in the background
    def _start(self, build, title, refresh=False):
        if self.runner is not None:
            return
        try:
            commands = build()
        except (ValueError, FileNotFoundError) as exc:
            messagebox.showerror("Photo Tools", str(exc))
            return
        self._save()
        self.runner = runner = Runner()
        self._set_busy(True)
        self.status.set(f"{title} running…")
        self._append(f"=== {title} ===")

        def work():
            code = runner.run(commands, self.output_queue.put)
            self.output_queue.put((code, title, refresh))

        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        if self.runner is not None:
            self.runner.stop()

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for button in self.action_buttons:
            button.configure(state=state)
        self.stop_button.configure(state="normal" if busy else "disabled")

    def _append(self, line):
        self.output.configure(state="normal")
        self.output.insert("end", line + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    def _drain_output(self):
        try:
            while True:
                item = self.output_queue.get_nowait()
                if isinstance(item, tuple):
                    self._finished(*item)
                else:
                    self._append(item)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_output)

    def _finished(self, code, title, refresh):
        self.runner = None
        self._set_busy(False)
        self.status.set(f"{title} finished." if code == 0
                        else f"{title} did not finish (exit code {code}).")
        self._append(self.status.get())
        if refresh:
            self.refresh_dates()


def main():
    if tk is None:
        sys.exit("Error: Python's tkinter is not available. "
                 "With Homebrew Python, install it with: brew install python-tk")
    if sys.platform == "darwin" and tk.TkVersion < 8.6:
        sys.exit("Error: this Python uses an outdated Tk that can render a blank window "
                 "on macOS. Install a newer Python with tkinter (brew install python-tk), "
                 "then run phototools_gui.command.")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
