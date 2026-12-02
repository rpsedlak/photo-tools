#!/usr/bin/env bash
#
# phototools_rename_cr3.sh — rename Canon CR3 files using capture time in EXIF.
#
# Usage:
#   phototools_rename_cr3.sh [-n] [-r] [-m] [-v] [-e EXT] DIRECTORY
#
# Uses the naming rules and sidecar handling of phototools_rename_nef.sh.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)" || exit 1
exec bash "$SCRIPT_DIR/phototools_rename_nef.sh" -e cr3 "$@"
