#!/usr/bin/env bash
#
# phototools_set_location.sh — store or update the location (city, state and
# country) in the metadata of DNG and JPEG photos.
#
# The location is written with exiftool as the MWG city, state and country
# tags (XMP, and IPTC where a file already has it), which Lightroom shows as City, State/Province and
# Country. Running the tool again replaces whatever location is stored. Fields
# that are not given are left as they are.
#
# A photo that already has GPS coordinates is not changed: the tool warns and
# skips it, because the coordinates are the more precise location and a typed
# city could contradict them. Use -f to store the location anyway.
#
# Usage:
#   ./phototools_set_location.sh [-n] [-r] [-f] [-v] [-S] [-c CITY] [-s STATE] [-C COUNTRY] DIRECTORY
#     -c CITY     city, e.g. "Detroit"
#     -s STATE    state or province, e.g. "Michigan"
#     -C COUNTRY  country, e.g. "United States"
#                 (give at least one of -c, -s and -C)
#     -n          dry run: show what would be written, change nothing
#     -r          recurse into subdirectories
#     -f          also write the location to photos that have GPS coordinates
#     -S          prefix every output line with the date and time (default: off)
#     -v          verbose: show the settings and each file examined (default: off)
#
# Requires exiftool:  brew install exiftool   (macOS)
#                     sudo apt install libimage-exiftool-perl   (Debian/Ubuntu)
# Works with the stock macOS bash 3.2.

set -u

DRY_RUN=0
RECURSE=""
FORCE=0
VERBOSE=0
CITY=""
STATE=""
COUNTRY=""
TIMESTAMP=0

vlog() { [ "$VERBOSE" -eq 1 ] && echo "verbose: $*" >&2; return 0; }

usage() {
    echo "Usage: $(basename "$0") [-n] [-r] [-f] [-v] [-S] [-c CITY] [-s STATE] [-C COUNTRY] DIRECTORY" >&2
    echo "  -c CITY     city, e.g. \"Detroit\"" >&2
    echo "  -s STATE    state or province, e.g. \"Michigan\"" >&2
    echo "  -C COUNTRY  country, e.g. \"United States\"" >&2
    echo "              (give at least one of -c, -s and -C)" >&2
    echo "  -n          dry run (show changes only)" >&2
    echo "  -r          recurse into subdirectories" >&2
    echo "  -f          also write the location to photos that have GPS coordinates" >&2
    echo "  -S          prefix every output line with the date and time (default: off)" >&2
    echo "  -v          verbose: show what is happening (default: off)" >&2
    exit 1
}

die() { echo "Error: $*" >&2; exit 1; }

# Trim leading and trailing whitespace.
trim() { printf '%s' "$1" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//'; }

ORIG_ARGS=("$@")
while getopts ":Snrfvhc:s:C:" opt; do
    case "$opt" in
        c) CITY=$(trim "$OPTARG") ;;
        s) STATE=$(trim "$OPTARG") ;;
        C) COUNTRY=$(trim "$OPTARG") ;;
        n) DRY_RUN=1 ;;
        r) RECURSE="-r" ;;
        f) FORCE=1 ;;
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

[ $# -eq 1 ] || usage
[ -n "$CITY$STATE$COUNTRY" ] || die "a location is required (give at least one of -c CITY, -s STATE and -C COUNTRY)."

DIR="$1"
[ -d "$DIR" ] || die "'$DIR' is not a directory."
command -v exiftool >/dev/null 2>&1 || die "exiftool not found. Install it with 'brew install exiftool'."

LOCATION=""
for part in "$CITY" "$STATE" "$COUNTRY"; do
    [ -z "$part" ] || LOCATION="${LOCATION:+$LOCATION, }$part"
done

write_args=( -q -q -m -overwrite_original )
[ -z "$CITY" ]    || write_args+=( "-MWG:City=$CITY" )
[ -z "$STATE" ]   || write_args+=( "-MWG:State=$STATE" )
[ -z "$COUNTRY" ] || write_args+=( "-MWG:Country=$COUNTRY" )

vlog "directory: $DIR; location: $LOCATION; recurse: $([ -n "$RECURSE" ] && echo yes || echo no); dry run: $([ "$DRY_RUN" -eq 1 ] && echo yes || echo no); write over GPS: $([ "$FORCE" -eq 1 ] && echo yes || echo no)"
vlog "reading GPS coordinates with exiftool..."

updated=0; skipped=0; failed=0; found=0

# ExifTool reports '-' for a missing tag (-f).
# shellcheck disable=SC2016  # ExifTool expands the metadata placeholders.
while IFS=$'\t' read -r src lat lon; do
    [ -n "$src" ] || continue
    found=$((found + 1))
    vlog "found $src (GPSLatitude=$lat GPSLongitude=$lon)"
    if [ "$lat" != "-" ] || [ "$lon" != "-" ]; then
        echo "WARN  $src has GPS coordinates ($lat, $lon)" >&2
        if [ "$FORCE" -eq 0 ]; then
            echo "SKIP  $src (use -f to store the location anyway)" >&2
            skipped=$((skipped + 1))
            continue
        fi
    fi
    if [ "$DRY_RUN" -eq 1 ]; then
        echo "WOULD $src -> $LOCATION"
    elif exiftool "${write_args[@]}" "$src" >/dev/null 2>&1; then
        echo "OK    $src -> $LOCATION"
        updated=$((updated + 1))
    else
        echo "FAIL  $src" >&2
        failed=$((failed + 1))
    fi
done < <(exiftool -q -q -m -f $RECURSE -ext dng -ext jpg -ext jpeg \
            -p '$Directory/$FileName	$GPSLatitude	$GPSLongitude' "$DIR" 2>/dev/null | sort)

vlog "examined $found file(s)"
echo
if [ "$DRY_RUN" -eq 1 ]; then
    echo "Dry run complete — nothing was changed."
else
    echo "Updated: $updated   Skipped: $skipped   Failed: $failed"
    [ "$failed" -eq 0 ] || exit 2
fi
exit 0
