#!/usr/bin/env bash
#
# phototools_prereqs.sh — make sure the tools photo-tools needs are installed (macOS).
#
#   exiftool             Homebrew formula  (import_photos.sh, rename_raw.sh)
#   Adobe DNG Converter  Homebrew cask     (import_photos.sh)
#
# Azure CLI, azcopy, AWS CLI, jq, Python 3 and tkinter   Homebrew formulas
#                                                        (installed if missing)
#
# Anything missing is installed with Homebrew. Homebrew itself is not
# installed automatically; if it's missing you're told how to get it.
# The DNG Converter cask runs Adobe's installer, which asks for your password.
#
# Usage:
#   tools/phototools_prereqs.sh [-n] [-v] [-S]
#     -n   check only: report what's missing, install nothing
#     -S   prefix every output line with the date and time (default: off)
#     -v   verbose: show how each tool is looked for and the install commands
#          run (default: off)
#
# Exit status: 0 when everything is ready, 1 otherwise.
# Works with the stock macOS bash 3.2.

set -u

CHECK_ONLY=0
VERBOSE=0
DNG_CONVERTER="${DNG_CONVERTER:-/Applications/Adobe DNG Converter.app/Contents/MacOS/Adobe DNG Converter}"

vlog() { [ "$VERBOSE" -eq 1 ] && echo "verbose: $*" >&2; return 0; }

usage() { sed -n '/^# Usage:/,/^# Exit status/p' "$0" | sed -e 's/^# \{0,1\}//' -e '$d' >&2; exit 1; }

TIMESTAMP=0
ORIG_ARGS=("$@")
while getopts ":Snvh" opt; do
    case "$opt" in
        n) CHECK_ONLY=1 ;;
        v) VERBOSE=1 ;;
        S) TIMESTAMP=1 ;;
        *) usage ;;
    esac
done
shift $((OPTIND - 1))

# -S: prefix every output line with the date and time. Run this script again
# with its stdout and stderr (merged, so the lines stay in order) piped
# through a filter that stamps each line; the second run does the real work.
if [ "$TIMESTAMP" -eq 1 ] && [ -z "${PHOTOTOOLS_TIMESTAMPING:-}" ]; then
    export PHOTOTOOLS_TIMESTAMPING=1 PYTHONUNBUFFERED=1
    "$BASH" "$0" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"} 2>&1 | while IFS= read -r line || [ -n "$line" ]; do
        if [ -n "$line" ]; then printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$line"; else echo; fi
    done
    exit "${PIPESTATUS[0]}"
fi
[ $# -eq 0 ] || usage

[ "$(uname -s)" = "Darwin" ] || { echo "Error: photo-tools requires macOS." >&2; exit 1; }

# Homebrew may be installed but not on PATH (e.g. a shell without brew shellenv).
BREW=$(command -v brew 2>/dev/null || true)
if [ -z "$BREW" ]; then
    for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
        [ -x "$b" ] && { BREW="$b"; break; }
    done
fi

vlog "check only: $CHECK_ONLY; Homebrew: ${BREW:-<not found>}; DNG converter path: $DNG_CONVERTER"

problems=0
need_brew=""

ok()      { printf 'OK       %s\n' "$*"; }
missing() { printf 'MISSING  %s\n' "$*"; }

# $1 = label, $2 = brew install arguments
brew_install() {
    if [ "$CHECK_ONLY" -eq 1 ]; then
        echo "         install with: brew install $2"
        return 1
    fi
    if [ -z "$BREW" ]; then
        need_brew="$need_brew $1,"
        return 1
    fi
    echo "Installing $1 with Homebrew..."
    vlog "running: $BREW install $2"
    # shellcheck disable=SC2086
    "$BREW" install $2
}

# ---------- Homebrew ---------------------------------------------------------
if [ -n "$BREW" ]; then
    ok "Homebrew $("$BREW" --version 2>/dev/null | head -n 1 | sed 's/^Homebrew //')  ($BREW)"
else
    missing "Homebrew (needed only to install anything missing below)"
fi

# ---------- exiftool ---------------------------------------------------------
check_exiftool() {
    local p
    vlog "looking for exiftool on PATH"
    p=$(command -v exiftool 2>/dev/null) || return 1
    ok "exiftool $(exiftool -ver 2>/dev/null)  ($p)"
}

if ! check_exiftool; then
    if [ -n "$BREW" ] && [ -x "$("$BREW" --prefix)/bin/exiftool" ]; then
        # Installed, but the scripts won't find it.
        missing "exiftool is installed at $("$BREW" --prefix)/bin/exiftool but is not on your PATH."
        echo "         Add Homebrew to your PATH, e.g. in ~/.zprofile:"
        printf "             eval \"\$(%s shellenv)\"\n" "$BREW"
        problems=$((problems + 1))
    else
        missing "exiftool"
        if brew_install "exiftool" "exiftool" && check_exiftool; then :; else
            problems=$((problems + 1))
        fi
    fi
fi

# ---------- Adobe DNG Converter ----------------------------------------------
check_dng() {
    vlog "looking for an executable at $DNG_CONVERTER"
    [ -x "$DNG_CONVERTER" ] || return 1
    ok "Adobe DNG Converter  ($DNG_CONVERTER)"
}

if ! check_dng; then
    missing "Adobe DNG Converter (not found at $DNG_CONVERTER)"
    [ "$CHECK_ONLY" -eq 1 ] || [ -z "$BREW" ] || \
        echo "Adobe's installer will ask for your password."
    if brew_install "Adobe DNG Converter" "--cask adobe-dng-converter" && check_dng; then :; else
        [ "$CHECK_ONLY" -eq 1 ] || [ -z "$BREW" ] || \
            echo "         Still not found at $DNG_CONVERTER. If you installed it elsewhere, set DNG_CONVERTER to its path."
        problems=$((problems + 1))
    fi
fi

# ---------- Azure and AWS tools ----------------------------------------------
for t in "az:azure-cli:Azure CLI" "azcopy:azcopy:azcopy" "aws:awscli:AWS CLI" "jq:jq:jq" "python3:python:Python 3"; do
    cmd="${t%%:*}"; rest="${t#*:}"; formula="${rest%%:*}"; label="${rest#*:}"
    vlog "looking for $cmd on PATH (Homebrew formula $formula)"
    if p=$(command -v "$cmd" 2>/dev/null); then
        ok "$label  ($p)"
    else
        missing "$label"
        if brew_install "$label" "$formula" && p=$(command -v "$cmd" 2>/dev/null); then
            ok "$label  ($p)"
        else
            problems=$((problems + 1))
        fi
    fi
done

# ---------- tkinter (macOS GUI) ----------------------------------------------
check_tkinter() {
    local p folder
    local -a folders
    IFS=: read -r -a folders <<< "/opt/homebrew/bin:/usr/local/bin:$PATH"
    vlog "checking tkinter with available Python interpreters"
    for folder in "${folders[@]}"; do
        for p in "${folder:-.}/python3" "${folder:-.}"/python3.[0-9]*; do
            [ -x "$p" ] || continue
            "$p" -c 'import tkinter, sys; sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)' >/dev/null 2>&1 || continue
            ok "Python 3 with tkinter  ($p)"
            return 0
        done
    done
    return 1
}

if ! check_tkinter; then
    missing "Python 3 with tkinter (needed by the graphical interface)"
    if brew_install "tkinter" "python-tk" && check_tkinter; then :; else
        problems=$((problems + 1))
    fi
fi

# ---------- summary ----------------------------------------------------------
echo ""
if [ -n "$need_brew" ]; then
    echo "Homebrew is needed to install:${need_brew%,}"
    echo "Install Homebrew from https://brew.sh, then re-run this script."
    echo ""
fi
if [ "$problems" -eq 0 ]; then
    echo "All prerequisites are installed."
    exit 0
fi
echo "$problems prerequisite(s) not ready."
exit 1