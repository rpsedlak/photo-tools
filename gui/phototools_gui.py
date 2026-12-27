#!/usr/bin/env python3
"""phototools_gui.py — a graphical front end for the photo-tools workflow.

The window follows the procedure in README.md, one tab per step:

  1. Import        phototools_import_photos     (copy, rename, convert to DNG)
  2. Rename DNGs   phototools_rename_dng       (once per date's DNG folder)
  3. Process       open the event in Lightroom or a similar application
  4. Upload        phototools_upload_azure or phototools_upload_aws
  Other            photo and Azure utilities

Supported operations have a Preview button (the script's dry run, -n).
Scripts run in the window show their output live. The GUI uses no Python
packages beyond the standard library (with Homebrew Python install tkinter
with `brew install python-tk`).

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
from datetime import datetime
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
CARD_PROMPT = "Insert another card and press Enter to check, or enter q to finish"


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
    if sys.platform == "win32":
        name = name[:-3] + ".ps1" if name.endswith(".sh") else name
    candidates = [SCRIPT_DIR / name]
    candidates += [SCRIPT_DIR.parent / sub / name for sub in REPO_SUBDIRS]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name, path=tool_env(env)["PATH"])
    if found:
        return found
    raise FileNotFoundError(
        f"{name} not found. Install photo-tools, or start the GUI from the repository.")


def _script_command(name, script):
    """Return the shell and script arguments for the current platform."""
    if sys.platform == "win32":
        script = script or find_script(name)
        powershell = shutil.which("pwsh") or shutil.which("powershell.exe") or "powershell.exe"
        return [powershell, "-NoProfile", "-File", script]
    return ["bash", script or find_script(name)]


def _require(value, what):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{what} is required.")
    return value


def build_import_command(dest, event, *, owner="", photographer=None, keywords=None, caption="", contact_email="", contact_phone="",
                         contact_website="", source="", date="",
                         dry_run=False, eject=False, wait_for_card=False, today=False, skip_dng=False, no_zip=False, verify=False,
                         force=False, verbose=False, script=None):
    cmd = _script_command("phototools_import_photos.sh", script)
    if wait_for_card and not eject:
        raise ValueError("Wait for another card requires eject.")
    if sys.platform == "win32":
        cmd += ["-EventName", _require(event, "Event name"),
                "-Destination", _require(dest, "Destination")]
        if owner.strip():
            cmd += ["-CopyrightOwner", owner.strip()]
        if photographer is not None:
            cmd += ["-Photographer", photographer.strip()]
        if keywords is not None:
            cmd += ["-Keywords", keywords.strip()]
        if caption.strip():
            cmd += ["-Caption", caption.strip()]
        if contact_email.strip():
            cmd += ["-ContactEmail", contact_email.strip()]
        if contact_phone.strip():
            cmd += ["-ContactPhone", contact_phone.strip()]
        if contact_website.strip():
            cmd += ["-ContactWebsite", contact_website.strip()]
        if source.strip():
            cmd += ["-Source", source.strip()]
        if date.strip():
            if not DATE_RE.match(date.strip()):
                raise ValueError("Date folder must look like YYYYMMDD.")
            cmd += ["-Date", date.strip()]
        for flag, enabled in (("-VerifyBytes", verify), ("-SkipDng", skip_dng),
                              ("-NoCompress", no_zip), ("-Force", force),
                              ("-Eject", eject and not dry_run),
                              ("-WaitForCard", wait_for_card and eject and not dry_run),
                              ("-DryRun", dry_run), ("-Verbose", verbose)):
            if enabled:
                cmd.append(flag)
        return cmd
    cmd += ["-e", _require(event, "Event name"), "-d", _require(dest, "Destination")]
    if owner.strip():
        cmd += ["-c", owner.strip()]
    if photographer is not None:
        cmd += ["-p", photographer.strip()]
    if keywords is not None:
        cmd += ["-K", keywords.strip()]
    if caption.strip():
        cmd += ["-C", caption.strip()]
    if contact_email.strip():
        cmd += ["-E", contact_email.strip()]
    if contact_phone.strip():
        cmd += ["-T", contact_phone.strip()]
    if contact_website.strip():
        cmd += ["-W", contact_website.strip()]
    if source.strip():
        cmd += ["-s", source.strip()]
    if date.strip():
        if not DATE_RE.match(date.strip()):
            raise ValueError("Date folder must look like YYYYMMDD.")
        cmd += ["-D", date.strip()]
    for flag, enabled in (("-today", today), ("-V", verify), ("-k", skip_dng),
                          ("-z", no_zip), ("-F", force),
                          ("-x", eject and not dry_run),
                          ("-w", wait_for_card and eject and not dry_run),
                          ("-n", dry_run), ("-v", verbose)):
        if enabled:
            cmd.append(flag)
    return cmd


def build_rename_dng_command(event, directory, *, dry_run=False, verbose=False, script=None):
    cmd = _script_command("phototools_rename_dng.sh", script)
    if sys.platform == "win32":
        cmd += ["-EventName", _require(event, "Event name")]
        if dry_run:
            cmd.append("-DryRun")
        if verbose:
            cmd.append("-VerboseLog")
        cmd += ["-Directory", _require(directory, "DNG folder")]
        return cmd
    cmd += ["-e", _require(event, "Event name")]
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
    cmd = _script_command("phototools_upload_azure.sh", script)
    if sys.platform == "win32":
        cmd += ["-Account", _require(account, "Storage account"),
                "-Upload", f"{container}={_require(directory, 'Folder to upload')}"]
        if prefix.strip():
            cmd += ["-Prefix", prefix.strip()]
        if tier:
            cmd += ["-Tier", tier]
        if retry:
            cmd.append("-RetryMode")
        else:
            cmd += ["-CreateContainers", create]
        for flag, enabled in (("-Overwrite", overwrite), ("-DryRun", dry_run),
                              ("-VerboseLog", verbose)):
            if enabled:
                cmd.append(flag)
        return cmd
    cmd += ["-a", _require(account, "Storage account"),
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


def build_aws_upload_command(bucket, directory, *, prefix="", dry_run=False, verbose=False,
                             script=None):
    bucket = _require(bucket, "S3 bucket")
    directory = _require(directory, "Folder to upload")
    cmd = _script_command("phototools_upload_aws.sh", script)
    if sys.platform == "win32":
        cmd += ["-Bucket", bucket, "-Source", directory]
        if prefix.strip():
            cmd += ["-Prefix", prefix.strip()]
        if dry_run:
            cmd.append("-DryRun")
        if verbose:
            cmd.append("-VerboseLog")
    else:
        cmd += ["-b", bucket]
        if prefix.strip():
            cmd += ["-p", prefix.strip()]
        if dry_run:
            cmd.append("-n")
        if verbose:
            cmd.append("-v")
        cmd.append(directory)
    return cmd


def build_set_location_command(directory, *, city="", state="", country="", recurse=False,
                               force=False, dry_run=False, verbose=False, script=None):
    cmd = _script_command("phototools_set_location.sh", script)
    location_values = (city.strip(), state.strip(), country.strip())
    if not any(location_values):
        raise ValueError("a location is required (give at least one of City, State and Country).")
    directory = _require(directory, "Folder to update")
    if sys.platform == "win32":
        if city.strip():
            cmd += ["-City", city.strip()]
        if state.strip():
            cmd += ["-State", state.strip()]
        if country.strip():
            cmd += ["-Country", country.strip()]
        for flag, enabled in (("-Recurse", recurse), ("-Force", force),
                              ("-DryRun", dry_run), ("-VerboseLog", verbose)):
            if enabled:
                cmd.append(flag)
        cmd += ["-Directory", directory]
        return cmd
    if city.strip():
        cmd += ["-c", city.strip()]
    if state.strip():
        cmd += ["-s", state.strip()]
    if country.strip():
        cmd += ["-C", country.strip()]
    for flag, enabled in (("-r", recurse), ("-f", force),
                          ("-n", dry_run), ("-v", verbose)):
        if enabled:
            cmd.append(flag)
    cmd.append(directory)
    return cmd


def build_other_command(tool, *, account="", container="", prefix="", directory="",
                        extension="nef", recurse=False, report_file="", delete=False,
                        list_blobs=False, tier="Hot", dry_run=False, verbose=False,
                        city="", state="", country="", force=False, script=None):
    scripts = {
        "Rename RAW/JPG/CR2": "phototools_rename_raw.sh",
        "Azure report": "phototools_report_azure.sh",
        "Prune RAWs": "phototools_prune_raw.sh",
        "Archive container": "phototools_archive_container.sh",
        "Unarchive container": "phototools_unarchive_container.sh",
        "Set location": "phototools_set_location.sh",
    }
    if tool not in scripts:
        raise ValueError("Select an available utility.")
    if dry_run and tool == "Azure report":
        raise ValueError(f"{tool} does not support preview.")
    if tool == "Set location":
        return build_set_location_command(
            directory, city=city, state=state, country=country, recurse=recurse,
            force=force, dry_run=dry_run, verbose=verbose, script=script)
    if tool == "Rename RAW/JPG/CR2" and extension not in (
            "nef", "jpg", "crw", "cr2", "cr3", "raf", "rw2", "orf", "nrw", "sr2", "srf",
            "arw", "3fr", "dcr", "dcs", "drf", "erf", "fff", "iiq", "kdc", "mef", "mos",
            "mrw", "pef", "raw", "rwl", "srw", "cs1", "dc2", "gpr", "j6i", "kc2", "mdc",
            "mfw", "ori", "ptx", "pxn", "sti", "bay", "cap", "eip", "k25", "rwz", "x3f"):
        raise ValueError("File type must be NEF, JPG, CRW, CR2, CR3, RAF, RW2, ORF, NRW, SR2, "
                         "SRF, ARW, 3FR, DCR, DCS, DRF, ERF, FFF, IIQ, KDC, MEF, MOS, MRW, "
                         "PEF, RAW, RWL, SRW, CS1, DC2, GPR, J6I, KC2, MDC, MFW, ORI, PTX, "
                         "PXN, STI, BAY, CAP, EIP, K25, RWZ or X3F.")
    cmd = _script_command(scripts[tool], script)
    if sys.platform == "win32":
        if tool == "Rename RAW/JPG/CR2":
            if recurse:
                cmd.append("-Recurse")
            cmd += ["-Extension", extension]
            if dry_run:
                cmd.append("-DryRun")
            cmd.append(_require(directory, "Folder to rename"))
            return cmd
        cmd += ["-Account", _require(account, "Storage account")]
        if tool == "Azure report":
            if report_file.strip():
                cmd += ["-Detail", report_file.strip()]
        elif tool == "Prune RAWs":
            if container.strip():
                cmd += ["-Container", container.strip()]
            if prefix.strip():
                cmd += ["-Prefix", prefix.strip()]
            if delete:
                cmd.append("-Delete")
            if dry_run:
                cmd.append("-DryRun")
            else:
                cmd.append("-Yes")
            if list_blobs:
                cmd.append("-List")
        elif tool == "Archive container":
            cmd += ["-Container", _require(container, "Container")]
            if dry_run:
                cmd.append("-DryRun")
            else:
                cmd.append("-Yes")
            if list_blobs:
                cmd.append("-List")
        elif tool == "Unarchive container":
            cmd += ["-Container", _require(container, "Container")]
            if prefix.strip():
                cmd += ["-Path", prefix.strip()]
            if tier not in ("Hot", "Cool", "Cold"):
                raise ValueError("Unarchive tier must be Hot, Cool or Cold.")
            cmd += ["-Tier", tier]
            if dry_run:
                cmd.append("-DryRun")
            else:
                cmd.append("-Yes")
            if list_blobs:
                cmd.append("-List")
        if verbose:
            cmd.append("-VerboseLog")
        return cmd
    if tool == "Rename RAW/JPG/CR2":
        if recurse:
            cmd.append("-r")
        cmd += ["-e", extension]
    elif tool in ("Azure report", "Prune RAWs", "Archive container", "Unarchive container"):
        cmd += ["-a", _require(account, "Storage account")]
        if tool in ("Archive container", "Unarchive container"):
            cmd += ["-c", _require(container, "Container")]
        elif tool == "Prune RAWs" and container.strip():
            cmd += ["-c", container.strip()]
        if prefix.strip() and tool in ("Prune RAWs", "Unarchive container"):
            cmd += ["-p", prefix.strip()]
        if tool == "Azure report" and report_file.strip():
            cmd += ["-d", report_file.strip()]
        if tool == "Prune RAWs" and delete:
            cmd.append("-D")
        if tool == "Unarchive container":
            if tier not in ("Hot", "Cool", "Cold"):
                raise ValueError("Unarchive tier must be Hot, Cool or Cold.")
            cmd += ["-t", tier]
        if tool != "Azure report":
            cmd.append("-n" if dry_run else "-y")
            if list_blobs:
                cmd.append("-l")
    if dry_run and tool == "Rename RAW/JPG/CR2":
        cmd.append("-n")
    if verbose:
        cmd.append("-v")
    if tool == "Rename RAW/JPG/CR2":
        cmd.append(_require(directory, "Folder to rename"))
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
        "photographer": env.get("PHOTO_PHOTOGRAPHER", ""),
        "keywords": env.get("PHOTO_KEYWORDS", ""),
        "contact_email": env.get("PHOTO_CONTACT_EMAIL", ""),
        "contact_phone": env.get("PHOTO_CONTACT_PHONE", ""),
        "contact_website": env.get("PHOTO_CONTACT_WEBSITE", ""),
        "import_city": "",
        "import_state": "",
        "import_country": "",
        "account": env.get("PHOTO_AZ_ACCOUNT", ""),
        "container": "",
        "prefix": "",
        "tier": "",
        "aws_bucket": env.get("AWS_BUCKET", ""),
        "aws_prefix": "",
        "location_directory": "",
        "location_city": "",
        "location_state": "",
        "location_country": "",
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


# ---------- timestamps --------------------------------------------------------

def stamp_line(line, now=None):
    """`line` prefixed with the date and time, e.g. "[2026-10-17 20:18:45] ...";
    blank lines are left alone."""
    if not line:
        return line
    now = now or datetime.now()
    return f"[{now:%Y-%m-%d %H:%M:%S}] {line}"


# ---------- running commands --------------------------------------------------

class Runner:
    """Runs commands one after another, passing their output to `emit` line by
    line. Stops at the first failure. `stop()` may be called from any thread."""

    def __init__(self, env=None):
        self.env = tool_env(env)
        self._lock = threading.Lock()
        self._proc = None
        self._stopped = False

    def run(self, commands, emit, *, interactive=False):
        """Returns 0 when every command succeeded, else the failing exit code
        (130 if stopped, 127 if a program could not be started)."""
        for cmd in commands:
            emit("$ " + " ".join(shlex.quote(c) for c in cmd))
            with self._lock:
                if self._stopped:
                    break
                try:
                    options = {}
                    if os.name == "nt":
                        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                    else:
                        options["start_new_session"] = True
                    proc = self._proc = subprocess.Popen(
                        cmd, stdin=subprocess.PIPE if interactive else subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, errors="replace",
                        env=self.env, **options)
                except OSError as exc:
                    emit(f"Error: cannot run {cmd[0]}: {exc}")
                    return 127
            for line in proc.stdout:
                emit(ANSI_RE.sub("", line.rstrip("\r\n")))
            proc.stdout.close()
            code = proc.wait()
            with self._lock:
                if proc.stdin is not None:
                    try:
                        proc.stdin.close()
                    except BrokenPipeError as exc:
                        emit(f"Error closing process input: {exc}")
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

    def send_input(self, text):
        with self._lock:
            proc = self._proc
            if self._stopped or proc is None or proc.stdin is None or proc.poll() is not None:
                raise RuntimeError("The import is no longer waiting for input.")
            proc.stdin.write(text + "\n")
            proc.stdin.flush()

    def stop(self):
        with self._lock:
            self._stopped = True
            proc = self._proc
        if proc is not None and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False)
            else:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass


# ---------- the window --------------------------------------------------------

def open_in_file_manager(path):
    opener = (["explorer"] if sys.platform == "win32" else
              ["open"] if sys.platform == "darwin" else ["xdg-open"])
    subprocess.Popen(opener + [path], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Photo Tools")
        root.minsize(760, 640)
        self.settings = load_settings()
        self.runner = None
        self.card_input_active = False
        self.output_queue = queue.Queue()
        self.action_buttons = []

        s = self.settings
        self.dest = tk.StringVar(value=s["dest"])
        self.event = tk.StringVar(value=s["event"])
        self.owner = tk.StringVar(value=s["owner"])
        self.photographer = tk.StringVar(value=s["photographer"])
        self.keywords = tk.StringVar(value=s["keywords"])
        self.contact_email = tk.StringVar(value=s["contact_email"])
        self.contact_phone = tk.StringVar(value=s["contact_phone"])
        self.contact_website = tk.StringVar(value=s["contact_website"])
        self.import_city = tk.StringVar(value=s["import_city"])
        self.import_state = tk.StringVar(value=s["import_state"])
        self.import_country = tk.StringVar(value=s["import_country"])
        self.account = tk.StringVar(value=s["account"])
        self.container = tk.StringVar(value=s["container"])
        self.prefix = tk.StringVar(value=s["prefix"])
        self.tier = tk.StringVar(value=s["tier"])
        self.aws_bucket = tk.StringVar(value=s["aws_bucket"])
        self.aws_prefix = tk.StringVar(value=s["aws_prefix"])
        self.aws_upload_dir = tk.StringVar()
        self.upload_method = tk.StringVar(value="Azure")
        self.source = tk.StringVar()
        self.date = tk.StringVar()
        self.caption = tk.StringVar()
        self.upload_dir = tk.StringVar()
        self.create = tk.StringVar(value="no")
        self.verbose = tk.BooleanVar(value=False)
        self.timestamps = tk.BooleanVar(value=True)
        self.flags = {name: tk.BooleanVar(value=False)
                      for name in ("skip_dng", "no_zip", "verify", "force", "eject",
                                   "wait_for_card", "today", "overwrite", "retry")}
        self.status = tk.StringVar(value="Ready.")
        self.other_tool = tk.StringVar(value="Rename RAW/JPG/CR2")
        self.other_directory = tk.StringVar()
        self.other_extension = tk.StringVar(value="nef")
        self.other_recurse = tk.BooleanVar(value=False)
        self.other_report_file = tk.StringVar()
        self.other_prune_prefix = tk.StringVar()
        self.other_unarchive_path = tk.StringVar()
        self.other_tier = tk.StringVar(value="Hot")
        self.other_delete = tk.BooleanVar(value=False)
        self.other_list = tk.BooleanVar(value=False)
        self.location_directory = tk.StringVar(value=s["location_directory"])
        self.location_city = tk.StringVar(value=s["location_city"])
        self.location_state = tk.StringVar(value=s["location_state"])
        self.location_country = tk.StringVar(value=s["location_country"])
        self.location_recurse = tk.BooleanVar(value=False)
        self.location_force = tk.BooleanVar(value=False)

        self._build_shared()
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="x", padx=10, pady=4)
        self._build_import_tab()
        self._build_rename_tab()
        self._build_process_tab()
        self._build_upload_tab()
        self._build_other_tab()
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
        self._entry_row(tab, 3, "Photographer", self.photographer, hint="written into each DNG as a keyword")
        self._entry_row(tab, 4, "Keywords", self.keywords, hint="comma-separated; written into each DNG")
        self._entry_row(tab, 5, "Caption", self.caption, hint="written into every DNG as its description")
        self._entry_row(tab, 6, "Contact email", self.contact_email, hint="written into each DNG as creator contact info")
        self._entry_row(tab, 7, "Contact phone", self.contact_phone, hint="written into each DNG as creator contact info")
        self._entry_row(tab, 8, "Contact website", self.contact_website, hint="written into each DNG as creator contact info")
        self._entry_row(tab, 9, "Date folder", self.date, hint="YYYYMMDD; blank: by capture date")
        self._entry_row(tab, 10, "City", self.import_city)
        self._entry_row(tab, 11, "State / Province", self.import_state)
        self._entry_row(tab, 12, "Country", self.import_country)
        self._check(tab, 13, "Skip DNG conversion (-k)", self.flags["skip_dng"])
        self._check(tab, 14, "Do not zip the raw folders (-z)", self.flags["no_zip"])
        self._check(tab, 15, "Verify copies byte-for-byte (-V)", self.flags["verify"])
        self._check(tab, 16, "Import again, ignoring the manifest (-F)", self.flags["force"])
        self._check(tab, 17, "Eject the card when finished (-x)", self.flags["eject"])
        row = 18
        if sys.platform == "darwin":
            self._check(tab, row, "Import only photos captured today (--today)", self.flags["today"])
            row += 1
        self._check(tab, row, "Wait for another card (-w)", self.flags["wait_for_card"])
        row += 1
        self._buttons(tab, row, lambda: self.import_photos(True),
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
        ttk.Label(tab, text="Upload method").grid(row=0, column=0, sticky="w", padx=4)
        chooser = ttk.Combobox(tab, textvariable=self.upload_method, values=("Azure", "AWS S3"),
                               state="readonly", width=15)
        chooser.grid(row=0, column=1, sticky="w")
        forms = ttk.Frame(tab)
        forms.grid(row=1, column=0, columnspan=4, sticky="nsew")
        tab.columnconfigure(1, weight=1)
        azure = ttk.Frame(forms, padding=(0, 6))
        aws = ttk.Frame(forms, padding=(0, 6))
        self.upload_forms = {"Azure": azure, "AWS S3": aws}
        for form in self.upload_forms.values():
            form.grid(row=0, column=0, sticky="nsew")

        self._entry_row(azure, 0, "Storage account", self.account, hint="e.g. storageaccount")
        self._entry_row(azure, 1, "Container", self.container, hint="the category, e.g. my-event")
        self._entry_row(azure, 2, "Folder to upload", self.upload_dir, browse=True,
                        hint="the whole event/date folder")
        self._entry_row(azure, 3, "Folder prefix (optional)", self.prefix, hint="e.g. 2026")
        ttk.Label(azure, text="Blob tier").grid(row=4, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(azure, textvariable=self.tier, values=TIERS, width=10, state="readonly"
                     ).grid(row=4, column=1, sticky="w", pady=3)
        ttk.Label(azure, text="Create missing container").grid(row=5, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(azure, textvariable=self.create, values=CREATE_CHOICES, width=10,
                     state="readonly").grid(row=5, column=1, sticky="w", pady=3)
        self._check(azure, 6, "Replace blobs when the local file is newer (-O)", self.flags["overwrite"])
        self._check(azure, 7, "Retry failed files only (-R)", self.flags["retry"])
        ttk.Label(azure, text="Sign in first with `az login` in Terminal.", foreground="gray"
                  ).grid(row=8, column=0, columnspan=4, sticky="w", padx=4)
        self._buttons(azure, 9, lambda: self.upload(True), lambda: self.upload(False), "Upload")

        self._entry_row(aws, 0, "S3 bucket", self.aws_bucket, hint="existing bucket name")
        self._entry_row(aws, 1, "Folder to upload", self.aws_upload_dir, browse=True,
                        hint="the whole event/date folder")
        self._entry_row(aws, 2, "Folder prefix (optional)", self.aws_prefix, hint="e.g. 2026")
        ttk.Label(aws, text="Configure AWS CLI credentials first; RAW and ZIP files are "
                  "excluded by default.", foreground="gray"
                  ).grid(row=3, column=0, columnspan=4, sticky="w", padx=4)
        self._buttons(aws, 4, lambda: self.upload_aws(True),
                      lambda: self.upload_aws(False), "Upload")
        chooser.bind("<<ComboboxSelected>>", self._show_upload_form)
        self._show_upload_form()

    def _show_upload_form(self, event=None):
        for name, form in self.upload_forms.items():
            if name == self.upload_method.get():
                form.grid()
            else:
                form.grid_remove()

    def _build_other_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text="Other")
        names = ("Rename RAW/JPG/CR2", "Set location", "Azure report", "Prune RAWs",
                 "Archive container", "Unarchive container")
        ttk.Label(tab, text="Utility").grid(row=0, column=0, sticky="w", padx=4)
        chooser = ttk.Combobox(tab, textvariable=self.other_tool, values=names,
                               state="readonly", width=27)
        chooser.grid(row=0, column=1, sticky="w")
        forms = ttk.Frame(tab)
        forms.grid(row=1, column=0, columnspan=2, sticky="nsew")
        tab.columnconfigure(1, weight=1)
        self.other_forms = {}
        for name in names:
            form = ttk.Frame(forms, padding=(0, 6))
            self.other_forms[name] = form
            form.grid(row=0, column=0, sticky="nsew")
            if name == "Rename RAW/JPG/CR2":
                self._entry_row(form, 0, "Folder", self.other_directory, browse=True)
                ttk.Label(form, text="File type").grid(row=1, column=0, sticky="w", padx=4)
                ttk.Combobox(form, textvariable=self.other_extension, values=("nef", "jpg", "crw", "cr2", "cr3", "raf", "rw2", "orf", "nrw", "sr2", "srf", "arw", "3fr", "dcr", "dcs", "drf", "erf", "fff", "iiq", "kdc", "mef", "mos", "mrw", "pef", "raw", "rwl", "srw", "cs1", "dc2", "gpr", "j6i", "kc2", "mdc", "mfw", "ori", "ptx", "pxn", "sti", "bay", "cap", "eip", "k25", "rwz", "x3f"),
                             state="readonly", width=10).grid(row=1, column=1, sticky="w")
                self._check(form, 2, "Include subfolders (-r)", self.other_recurse)
                self._buttons(form, 3, lambda: self.run_other(True),
                              lambda: self.run_other(False), "Rename")
            elif name == "Set location":
                self._entry_row(form, 0, "Folder", self.location_directory, browse=True,
                                hint="DNG or JPEG folder")
                self._entry_row(form, 1, "City", self.location_city)
                self._entry_row(form, 2, "State / Province", self.location_state)
                self._entry_row(form, 3, "Country", self.location_country)
                self._check(form, 4, "Include subfolders (-r)", self.location_recurse)
                self._check(form, 5, "Write over photos with GPS (-f)", self.location_force)
                self._buttons(form, 6, lambda: self.run_other(True),
                              lambda: self.run_other(False), "Set location")
            elif name == "Azure report":
                self._entry_row(form, 0, "Storage account", self.account)
                self._entry_row(form, 1, "Excel file (optional)", self.other_report_file,
                                hint="blank: summary only")
                ttk.Button(form, text="Save as…", command=self._browse_report).grid(
                    row=1, column=2, padx=4)
                button = ttk.Button(form, text="Run report", command=lambda: self.run_other(False))
                button.grid(row=2, column=0, sticky="w", padx=4, pady=8)
                self.action_buttons.append(button)
            elif name in ("Prune RAWs", "Archive container", "Unarchive container"):
                self._entry_row(form, 0, "Storage account", self.account)
                self._entry_row(form, 1, "Container", self.container,
                                hint="blank: all containers" if name == "Prune RAWs" else "")
                if name in ("Prune RAWs", "Unarchive container"):
                    self._entry_row(form, 2, "Prefix" if name == "Prune RAWs" else "Folder or blob",
                                    self.other_prune_prefix if name == "Prune RAWs"
                                    else self.other_unarchive_path, hint="optional")
                if name == "Prune RAWs":
                    self._check(form, 3, "Permanently delete instead of archive (-D)",
                                self.other_delete)
                if name == "Unarchive container":
                    ttk.Label(form, text="Destination tier").grid(row=3, column=0, sticky="w", padx=4)
                    ttk.Combobox(form, textvariable=self.other_tier, values=("Hot", "Cool", "Cold"),
                                 state="readonly", width=10).grid(row=3, column=1, sticky="w")
                self._check(form, 4, "List blob names (-l)", self.other_list)
                self._buttons(form, 5, lambda: self.run_other(True),
                              lambda: self.run_other(False), name)
        chooser.bind("<<ComboboxSelected>>", self._show_other_form)
        self._show_other_form()

    def _show_other_form(self, event=None):
        for name, form in self.other_forms.items():
            if name == self.other_tool.get():
                form.grid()
            else:
                form.grid_remove()

    def _browse_report(self):
        chosen = filedialog.asksaveasfilename(title="Save Azure report",
                                              defaultextension=".xlsx",
                                              filetypes=[("Excel workbook", "*.xlsx")])
        if chosen:
            self.other_report_file.set(chosen)

    def _build_output(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Checkbutton(bar, text="Verbose (-v)", variable=self.verbose).pack(side="left")
        ttk.Checkbutton(bar, text="Timestamps", variable=self.timestamps).pack(side="left", padx=8)
        ttk.Button(bar, text="Exit", command=self.root.destroy).pack(side="right")
        ttk.Button(bar, text="Clear", command=self.clear_output).pack(side="right")
        self.stop_button = ttk.Button(bar, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="right", padx=4)
        self.output = ScrolledText(frame, height=14, state="disabled", wrap="word")
        self.output.pack(fill="both", expand=True, pady=4)
        card_bar = ttk.Frame(frame)
        card_bar.pack(fill="x")
        self.card_check_button = ttk.Button(
            card_bar, text="Check another card", state="disabled",
            command=lambda: self._respond_to_card_prompt(""))
        self.card_check_button.pack(side="left")
        self.card_finish_button = ttk.Button(
            card_bar, text="Finish importing cards", state="disabled",
            command=lambda: self._respond_to_card_prompt("q"))
        self.card_finish_button.pack(side="left", padx=4)
        ttk.Label(frame, textvariable=self.status).pack(anchor="w")

    # -- actions
    def _save(self):
        self.settings.update(dest=self.dest.get(), event=self.event.get(),
                             owner=self.owner.get(), photographer=self.photographer.get(),
                             keywords=self.keywords.get(),
                             contact_email=self.contact_email.get(),
                             contact_phone=self.contact_phone.get(),
                             contact_website=self.contact_website.get(),
                             import_city=self.import_city.get(),
                             import_state=self.import_state.get(),
                             import_country=self.import_country.get(),
                             account=self.account.get(),
                             container=self.container.get(), prefix=self.prefix.get(),
                             tier=self.tier.get(), aws_bucket=self.aws_bucket.get(),
                             aws_prefix=self.aws_prefix.get(),
                             location_directory=self.location_directory.get(),
                             location_city=self.location_city.get(),
                             location_state=self.location_state.get(),
                             location_country=self.location_country.get())
        save_settings(self.settings)

    def refresh_dates(self):
        self.dates.delete(0, "end")
        for name in find_date_folders(self.dest.get()):
            self.dates.insert("end", name)
        self.dates.selection_clear(0, "end")

    def open_destination(self):
        dest = self.dest.get().strip()
        if not Path(dest).is_dir():
            messagebox.showerror("Photo Tools", "Choose an existing destination folder first.")
            return
        open_in_file_manager(dest)

    def import_photos(self, dry_run):
        f = {k: var.get() for k, var in self.flags.items()}
        def build():
            commands = [build_import_command(
                self.dest.get(), self.event.get(), owner=self.owner.get(),
                photographer=self.photographer.get(), keywords=self.keywords.get(), caption=self.caption.get(),
                contact_email=self.contact_email.get(), contact_phone=self.contact_phone.get(),
                contact_website=self.contact_website.get(),
                source=self.source.get(), date=self.date.get(), dry_run=dry_run,
                eject=f["eject"], wait_for_card=f["wait_for_card"], today=f["today"],
                skip_dng=f["skip_dng"], no_zip=f["no_zip"],
                verify=f["verify"], force=f["force"], verbose=self.verbose.get())]
            if any((self.import_city.get().strip(), self.import_state.get().strip(),
                    self.import_country.get().strip())):
                date = self.date.get().strip()
                directory = (str(Path(self.dest.get().strip()) / date / "DNG")
                             if date else self.dest.get().strip())
                commands.append(build_set_location_command(
                    directory, city=self.import_city.get(), state=self.import_state.get(),
                    country=self.import_country.get(), recurse=not bool(date),
                    dry_run=dry_run, verbose=self.verbose.get()))
            return commands
        self._start(build,
            "Import preview" if dry_run else "Import", refresh=not dry_run,
            card_input=f["wait_for_card"] and f["eject"] and not dry_run)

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

    def upload_aws(self, dry_run):
        self._start(lambda: [build_aws_upload_command(
            self.aws_bucket.get(), self.aws_upload_dir.get(), prefix=self.aws_prefix.get(),
            dry_run=dry_run, verbose=self.verbose.get())],
            "S3 upload preview" if dry_run else "S3 upload")

    def run_other(self, dry_run):
        tool = self.other_tool.get()
        prefix = (self.other_prune_prefix.get() if tool == "Prune RAWs"
                  else self.other_unarchive_path.get() if tool == "Unarchive container" else "")
        directory = (self.location_directory.get() if tool == "Set location"
                     else self.other_directory.get())
        recurse = (self.location_recurse.get() if tool == "Set location"
                   else self.other_recurse.get())
        force = self.location_force.get() if tool == "Set location" else False

        def build():
            return [build_other_command(
                tool, account=self.account.get(), container=self.container.get(),
                prefix=prefix, directory=directory,
                extension=self.other_extension.get(), recurse=recurse,
                report_file=self.other_report_file.get(), delete=self.other_delete.get(),
                list_blobs=self.other_list.get(), tier=self.other_tier.get(),
                city=self.location_city.get() if tool == "Set location" else "",
                state=self.location_state.get() if tool == "Set location" else "",
                country=self.location_country.get() if tool == "Set location" else "",
                force=force,
                dry_run=dry_run, verbose=self.verbose.get())]

        confirm = None
        if not dry_run and tool in ("Prune RAWs", "Archive container", "Unarchive container"):
            def confirm():
                scope = self.container.get().strip() or "ALL containers"
                detail = f"\nPath/prefix: {prefix.strip()}" if prefix.strip() else ""
                effect = ("PERMANENTLY DELETE matching blobs" if tool == "Prune RAWs"
                          and self.other_delete.get() else tool)
                if tool == "Unarchive container":
                    effect += f" to {self.other_tier.get()}"
                return messagebox.askyesno(
                    "Confirm Azure operation",
                    f"{effect} in account {self.account.get().strip()}, {scope}?{detail}\n\n"
                    "Preview first to review the affected blobs. Archive and rehydration "
                    "may take hours and incur charges.")
        self._start(build, f"{tool} preview" if dry_run else tool, confirm=confirm)

    # -- running in the background
    def _start(self, build, title, refresh=False, confirm=None, card_input=False):
        if self.runner is not None:
            return
        try:
            commands = build()
        except (ValueError, FileNotFoundError) as exc:
            messagebox.showerror("Photo Tools", str(exc))
            return
        if confirm is not None and not confirm():
            return
        self._save()
        self.runner = runner = Runner()
        self.card_input_active = card_input
        self._set_busy(True)
        self.status.set(f"{title} running…")
        self._append(f"=== {title} ===")
        stamp = self.timestamps.get()

        def emit(line):   # stamped when the line arrives, not when it is drawn
            self.output_queue.put(stamp_line(line) if stamp else line)
            if card_input and line.rstrip(":") == CARD_PROMPT:
                self.output_queue.put(("card_prompt",))

        def work():
            code = runner.run(commands, emit, interactive=card_input)
            self.output_queue.put((code, title, refresh))

        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        if self.runner is not None:
            self.card_input_active = False
            self._set_card_input(False)
            self.runner.stop()

    def _set_card_input(self, enabled):
        state = "normal" if enabled else "disabled"
        self.card_check_button.configure(state=state)
        self.card_finish_button.configure(state=state)

    def _respond_to_card_prompt(self, response):
        self._set_card_input(False)
        try:
            if self.runner is None:
                raise RuntimeError("The import is no longer waiting for input.")
            self.runner.send_input(response)
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Photo Tools", f"Could not respond to the import: {exc}")
            return
        self._append("Checking for another card." if not response else "Finishing card import.")

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for button in self.action_buttons:
            button.configure(state=state)
        self.stop_button.configure(state="normal" if busy else "disabled")

    def _append(self, line, stamp=True):
        if stamp and self.timestamps.get():
            line = stamp_line(line)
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
                if item == ("card_prompt",):
                    if self.card_input_active:
                        self._set_card_input(True)
                elif isinstance(item, tuple):
                    self._finished(*item)
                else:
                    self._append(item, stamp=False)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_output)

    def _finished(self, code, title, refresh):
        self.runner = None
        self.card_input_active = False
        self._set_card_input(False)
        self._set_busy(False)
        self.status.set(f"{title} finished." if code == 0
                        else f"{title} did not finish (exit code {code}).")
        self._append(self.status.get())
        if refresh:
            self.refresh_dates()


def main():
    if tk is None:
        sys.exit("Error: Python's tkinter is not available. Install Python 3 with tkinter.")
    if sys.platform == "darwin" and tk.TkVersion < 8.6:
        sys.exit("Error: this Python uses an outdated Tk that can render a blank window "
                 "on macOS. Install a newer Python with tkinter (brew install python-tk), "
                 "then run phototools_gui.command.")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
