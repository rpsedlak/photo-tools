#!/usr/bin/env bash
#
# phototools_rename_crw.sh — rename Canon CRW files using capture time in EXIF.
#
# Usage:
#   phototools_rename_crw.sh [-n] [-r] [-m] [-v] [-e EXT] DIRECTORY
#
# Uses the same capture-time naming rules and sidecar handling as
# phototools_rename_nef.sh.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)" || exit 1
exec bash "$SCRIPT_DIR/phototools_rename_nef.sh" -e crw "$@"
