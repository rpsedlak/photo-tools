#!/usr/bin/env bash
#
# phototools_import_photos.sh — import photos from one SD card onto a destination disk.
#
#   1. COPY    Every file in the card's DCIM folder is copied (never moved —
#              the card is left untouched) into a folder for its capture date,
#              then a subfolder for its extension, and each copy is verified:
#                  <destination>/20261017/NEF/
#                                             /CR2/
#                                             /CR3/
#                                             /CRW/
#                                             /RAF/
#                                             /RW2/
#                                             /ORF/
#                                             /NRW/
#                                             /SR2/
#                                             /SRF/
#                                             /ARW/    (and likewise for every
#                                                       other camera raw type)
#                                             /JPG/
#                                             /MOV/
#                  <destination>/20261018/NEF/ ...
#              The date comes from the photo's EXIF capture time
#              (DateTimeOriginal), or the file's timestamp when there is none.
#              Each of those date folders also gets an empty prod/ folder
#              (left as-is if it already exists).
#              RAW+JPEG shots (DSC_0001.NEF + DSC_0001.JPG) are both copied,
#              each to its own extension folder.
#   2. RENAME  The newly imported camera raw files (NEF, CR2, CR3, CRW, RAF, RW2, ORF, NRW, SR2, SRF, ARW, 3FR, DCR, DCS, DRF,
#              ERF, FFF, IIQ, KDC, MEF, MOS, MRW, PEF, RAW, RWL and SRW), DNGs and JPGs are renamed to their capture
#              time by phototools_rename_raw.sh (same folder as this script), so they sort
#              by time and RAW+JPEG pairs share a name. The camera's Make and
#              Model are included by default:
#                  20261017/NEF/2026101720184537_Nikon-Z-8.NEF
#                  20261017/DNG/2026101720184537_Nikon-Z-8.DNG   (imported DNGs)
#                  20261017/JPG/2026101720184537_Nikon-Z-8.JPG
#              Timestamp names always include at least two subsecond digits;
#              missing values use 00.
#              Other types (MOV, ...) keep their camera names.
#   3. DNG     Those camera raw files (NEF, CR2, ..., SRW) are converted with Adobe DNG Converter into
#              the date folder's DNG/, using each raw file's timestamp and camera name.
#              JPG files are not converted. DNG files imported from the card
#              need no conversion: they are renamed, tagged and filed in DNG/.
#   4. COPYRIGHT, PHOTOGRAPHER, KEYWORDS, CAPTION AND CONTACT
#              With an owner set (-c, or PHOTO_COPYRIGHT_OWNER), each new DNG
#              (converted or imported) gets "© <year> <owner>" as its
#              copyright, with <year> taken from that photo's capture date.
#              With a photographer set (-p, or PHOTO_PHOTOGRAPHER), each new
#              DNG gets the keyword "photographer=<photographer>" (XMP
#              subject, and IPTC keywords if present); existing keywords are
#              kept. With keywords set (-K, or PHOTO_KEYWORDS), each new DNG
#              also gets every one of those keywords, written the same way.
#              With a caption set (-C), the same caption is written to
#              every new DNG as its description (EXIF ImageDescription, XMP
#              dc:description and IPTC Caption-Abstract).
#              With a contact email (-E), phone (-T) or website (-W) set, each
#              new DNG gets it in the creator contact info (XMP
#              Iptc4xmpCore:CreatorContactInfo). NEFs and the other camera
#              RAWs are never modified.
#   5. COMPRESS
#              Recognized camera RAW folders except DNG are zipped separately
#              (e.g. NEF.zip, CR2.zip, MEF.zip, PEF.zip and X3F.zip), tested, then removed. Convertible raw
#              types (step 3) are not zipped while a conversion is pending. Other recognized RAW
#              types (BAY, CAP, CS1, DC2, EIP, GPR, J6I, K25, KC2, MDC, MFW, ORI, PTX, PXN, RWZ, STI and X3F, which Adobe DNG
#              Converter does not read) are copied under their camera names without renaming or conversion. Existing archives are
#              restored and merged before importing, even with -z or -k.
#              Turn compression off with -z or PHOTO_COMPRESS_RAW=0; -k also
#              disables it. PHOTO_COMPRESS_NEF remains a fallback.
#
# Several cards for the same date and event
#   Import them one after another. <nnnnn> continues from the highest number
#   already in that date's DNG/ for that event, so the second card's DNGs
#   carry on (…-00143, …-00144, …) and a DNG name is never reused or
#   overwritten. Two events on the same day each have their own sequence.
#
# No duplicates
#   * A manifest (.photo-import-manifest.tsv on the destination) remembers every file
#     imported (name + size + EXIF capture time), so re-inserting a card — or
#     importing the backup card from the camera's second slot — copies nothing.
#   * Before converting, each new raw file is compared byte-for-byte with files
#     of the same type already in that date folder; duplicates are dropped.
#     New JPGs are checked the same way.
#
# Usage:
#   ./phototools_import_photos.sh -e EVENT [options]
#
#   -e EVENT     event name (required). "Detroit Riverwalk" -> detroit-riverwalk
#   -c OWNER     copyright owner written into each new DNG, e.g. "Photographer or Studio Name"
#                (default: $PHOTO_COPYRIGHT_OWNER; no copyright if neither is set)
#   -p NAME      photographer written into each new DNG as the keyword "photographer=NAME"
#                (default: $PHOTO_PHOTOGRAPHER; no photographer keyword if neither is set)
#   -K KEYWORDS  keywords written into each new DNG: a comma-separated list such as
#                "wedding,Detroit,2026", or -K repeated (default: $PHOTO_KEYWORDS;
#                no extra keywords if neither is set)
#   -C CAPTION   caption (description) written into every new DNG, e.g. "Opening ceremony"
#                (default: none; applies to all photos imported in this run)
#   -E EMAIL     creator contact email written into each new DNG
#                (XMP Iptc4xmpCore:CreatorContactInfo; default: $PHOTO_CONTACT_EMAIL)
#   -T PHONE     creator contact phone written into each new DNG (default: $PHOTO_CONTACT_PHONE)
#   -W URL       creator contact website written into each new DNG (default: $PHOTO_CONTACT_WEBSITE)
#   -s SOURCE    card mount point (default: the volume in /Volumes that has a
#                DCIM folder)
#   -d DEST      destination root (required unless PHOTO_IMPORT_DEST is set)
#   -m           explicitly include the camera Make and Model in NEF, JPG and
#                DNG filenames (default: on)
#   -today       import only files captured today (use file timestamp if EXIF
#                date is missing)
#   -D YYYYMMDD  put everything in this one date folder instead of sorting
#                by each file's capture date
#   -V           verify copies byte-for-byte (default: size check)
#   -k           copy and rename only; skip DNG conversion (and RAW compression)
#   -z           do not zip RAW folders afterwards
#                (default: zip them; PHOTO_COMPRESS_RAW=0 turns it off too)
#   -F           force: ignore the manifest and copy everything again
#                (identical photos are still never converted twice)
#   -x           eject after copying; check for another card after processing
#   -w           with -x, wait for confirmation before checking for another card
#   -n           dry run: show what would happen, change nothing
#                (over 500 files: warns it can take several minutes and asks to continue)
#   -S           prefix every output line with the date and time (default: off)
#   -v           verbose: show the settings and what is done with each file
#                (default: off; not the same as -V)
#
# Environment overrides:
#   PHOTO_IMPORT_DEST  destination root (same as -d; -d overrides it)
#   PHOTO_COPYRIGHT_OWNER  default for -c; set it once in ~/.zshrc, e.g.
#                  export PHOTO_COPYRIGHT_OWNER="Photographer or Studio Name"
#   PHOTO_PHOTOGRAPHER  default for -p; set it once in ~/.zshrc, e.g.
#                  export PHOTO_PHOTOGRAPHER="Photographer Name"
#   PHOTO_KEYWORDS  default for -K (comma-separated); set it once in ~/.zshrc, e.g.
#                  export PHOTO_KEYWORDS="wedding,Detroit"
#   PHOTO_CONTACT_EMAIL  default for -E; set it once in ~/.zshrc, e.g.
#                  export PHOTO_CONTACT_EMAIL="you@example.com"
#   PHOTO_CONTACT_PHONE  default for -T; set it once in ~/.zshrc, e.g.
#                  export PHOTO_CONTACT_PHONE="+1 555 0100"
#   PHOTO_CONTACT_WEBSITE  default for -W; set it once in ~/.zshrc, e.g.
#                  export PHOTO_CONTACT_WEBSITE="https://example.com"
#   PHOTO_COMPRESS_RAW  set to 0 (or no/false/off) to stop compressing RAW
#                  folders after import (same as -z); default is to compress.
#   PHOTO_COMPRESS_NEF  legacy fallback when PHOTO_COMPRESS_RAW is unset or
#                  empty; a nonempty PHOTO_COMPRESS_RAW takes precedence.
#   DNG_CONVERTER  path to the converter binary
#                  (default: /Applications/Adobe DNG Converter.app/Contents/MacOS/Adobe DNG Converter)
#   DNG_OPTS       converter options (default: "-c -p1" = lossless compressed,
#                  medium preview). See Adobe's DNG Converter command-line notes.
#
# Requires: exiftool (brew install exiftool), Adobe DNG Converter (free,
# from Adobe), phototools_rename_raw.sh next to this script, and zip + unzip (stock on
# macOS) for compression; unzip is also needed to restore existing archives.
# Works with the stock macOS bash 3.2.

set -u

# ---------- settings ----------------------------------------------------------
DEST_ROOT="${PHOTO_IMPORT_DEST:-}"
VOLUMES_DIR="${VOLUMES_DIR:-/Volumes}"
DNG_CONVERTER="${DNG_CONVERTER:-/Applications/Adobe DNG Converter.app/Contents/MacOS/Adobe DNG Converter}"
DNG_OPTS="${DNG_OPTS:--c -p1}"
DNG_BATCH=100                   # raw files per converter launch
COPYRIGHT_OWNER="${PHOTO_COPYRIGHT_OWNER:-}"
PHOTOGRAPHER="${PHOTO_PHOTOGRAPHER:-}"
KEYWORDS="${PHOTO_KEYWORDS:-}"
CAPTION=""
CONTACT_EMAIL="${PHOTO_CONTACT_EMAIL:-}"
CONTACT_PHONE="${PHOTO_CONTACT_PHONE:-}"
CONTACT_URL="${PHOTO_CONTACT_WEBSITE:-}"
COMPRESS_NEF=1
case "$(printf '%s' "${PHOTO_COMPRESS_RAW:-${PHOTO_COMPRESS_NEF:-1}}" | tr '[:upper:]' '[:lower:]')" in
    0|no|false|off|n) COMPRESS_NEF=0 ;;
esac

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
RENAME_RAW="$SCRIPT_DIR/phototools_rename_raw.sh"

EVENT_RAW=""; SOURCE=""; FORCE_DATE=""; VERIFY_BYTES=0; SKIP_DNG=0; CAMERA_NAME=1
KEYWORDS_OPT=0
TODAY_ONLY=0; FORCE=0; EJECT=0; WAIT_CARD=0; DRY_RUN=0; VERBOSE=0

usage() { sed -n '/^# Usage:/,/^# Environment/p' "$0" | sed -e 's/^# \{0,1\}//' -e '$d' >&2; exit 1; }
die()   { echo "Error: $*" >&2; exit 1; }
log()   { echo "$*"; }
vlog()  {   # -v only: to stderr, keeping any status line on the screen tidy
    [ "$VERBOSE" -eq 1 ] || return 0
    if [ "${PROG_TTY:-0}" -eq 1 ]; then printf '\r\033[K' >&2; fi
    printf 'verbose: %s\n' "$*" >&2
}

TIMESTAMP=0
ORIG_ARGS=("$@")
# Extract the long option without interpreting option values as options.
args=()
while [ $# -gt 0 ]; do
    case "$1" in
        -e|-c|-p|-K|-C|-E|-T|-W|-s|-d|-D)
            args+=("$1"); shift
            [ $# -gt 0 ] && { args+=("$1"); shift; }
            ;;
        -today) TODAY_ONLY=1; shift ;;
        --) args+=("$@"); break ;;
        *) args+=("$1"); shift ;;
    esac
done
set -- ${args[@]+"${args[@]}"}

while getopts ":Se:c:p:K:C:E:T:W:s:d:D:VkzFmxwnvh" opt; do
    case "$opt" in
        e) EVENT_RAW="$OPTARG" ;;
        c) COPYRIGHT_OWNER="$OPTARG" ;;
        p) PHOTOGRAPHER="$OPTARG" ;;
        K) if [ "$KEYWORDS_OPT" -eq 0 ]; then KEYWORDS="$OPTARG"; KEYWORDS_OPT=1; else KEYWORDS="$KEYWORDS,$OPTARG"; fi ;;
        C) CAPTION="$OPTARG" ;;
        E) CONTACT_EMAIL="$OPTARG" ;;
        T) CONTACT_PHONE="$OPTARG" ;;
        W) CONTACT_URL="$OPTARG" ;;
        s) SOURCE="${OPTARG%/}" ;;
        d) DEST_ROOT="${OPTARG%/}" ;;
        D) FORCE_DATE="$OPTARG" ;;
        m) CAMERA_NAME=1 ;;
        V) VERIFY_BYTES=1 ;;
        k) SKIP_DNG=1 ;;
        z) COMPRESS_NEF=0 ;;
        F) FORCE=1 ;;
        x) EJECT=1 ;;
        w) WAIT_CARD=1 ;;
        n) DRY_RUN=1 ;;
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

# ---------- portable helpers (macOS/BSD and GNU) ------------------------------
if stat --version >/dev/null 2>&1; then
    file_size()  { stat -c %s "$1"; }
    file_epoch() { stat -c %Y "$1"; }
else
    file_size()  { stat -f %z "$1"; }
    file_epoch() { stat -f %m "$1"; }
fi
epoch_ymd() { date -r "$1" +%Y%m%d 2>/dev/null || date -d "@$1" +%Y%m%d; }
upper()     { printf '%s' "$1" | tr '[:lower:]' '[:upper:]'; }
is_ymd()    { case "$1" in [12][0-9][0-9][0-9][01][0-9][0-3][0-9]) return 0 ;; esac; return 1; }
ext_of()    { local n; n=$(basename "$1"); if [ "$n" = "${n##*.}" ]; then echo OTHER; else upper "${n##*.}"; fi; }
is_raw() { # Uppercase camera RAW extensions; DNG is deliberately excluded.
    case "$1" in
        3FR|ARW|BAY|CAP|CR2|CR3|CRW|CS1|DC2|DCR|DCS|DRF|EIP|ERF|FFF|GPR|IIQ|J6I|K25|KC2|KDC|MDC|MEF|MFW|MOS|MRW|NEF|NRW|ORF|ORI|PEF|PTX|PXN|RAF|RAW|RWL|RW2|RWZ|SR2|SRF|SRW|STI|X3F) return 0 ;;
    esac
    return 1
}
# RAW types that are renamed to capture time and converted to DNG (the formats Adobe DNG Converter reads).
# Other recognized RAW types are copied under their camera names and archived without conversion.
CONVERT_TYPES="NEF CR2 CR3 CRW RAF RW2 ORF NRW SR2 SRF ARW 3FR DCR DCS DRF ERF FFF IIQ KDC MEF MOS MRW PEF RAW RWL SRW"
is_convert_raw() { case " $CONVERT_TYPES " in *" $1 "*) return 0 ;; esac; return 1; }
CONVERT_NAMES=$(printf '%s' "$CONVERT_TYPES" | sed 's/ /s, /g; s/$/s/')   # NEFs, CR2s, ...
add_date()  { case "$dates_seen" in *"|$1|"*) ;; *) dates_seen="$dates_seen$1|" ;; esac; }

# A dry run still reads every file's metadata, so warn before a big one.
# Asks first when run from a terminal; otherwise warns and carries on.
DRY_RUN_WARN_FILES=500
confirm_large_dry_run() {   # $1 = number of files
    [ "$DRY_RUN" -eq 1 ] && [ "$1" -gt "$DRY_RUN_WARN_FILES" ] || return 0
    echo "Warning: $1 files found. A dry run can take several minutes to complete." >&2
    if [ -t 0 ]; then
        printf 'Continue? [y/N] ' >&2
        [ "$TIMESTAMP" -eq 0 ] || echo >&2   # end the line so the timestamp filter shows the prompt
        read -r reply
        case "$reply" in
            [yY]|[yY][eE][sS]) ;;
            *) echo "Cancelled — nothing was changed." >&2; exit 0 ;;
        esac
    fi
}

# ---------- progress display --------------------------------------------------
# On a terminal one status line is rewritten in place; when the output goes to
# a file or pipe, a line is printed at every 10% instead.
PROG_TTY=0; [ -t 1 ] && PROG_TTY=1
PROG_STEP=-1
progress() {      # $1 = percent done, $2 = status text
    if [ "$PROG_TTY" -eq 1 ]; then
        printf '\r\033[K%s' "$2"
    elif [ $(( $1 / 10 )) -ne "$PROG_STEP" ]; then
        PROG_STEP=$(( $1 / 10 )); printf '%s\n' "$2"
    fi
}
progress_end() {  # clear the status line before normal output resumes
    if [ "$PROG_TTY" -eq 1 ]; then printf '\r\033[K'; fi
    PROG_STEP=-1
}
hms()    { if [ "$1" -ge 3600 ]; then printf '%dh%02dm' $(($1 / 3600)) $(($1 % 3600 / 60)); else printf '%dm%02ds' $(($1 / 60)) $(($1 % 60)); fi; }
size_h() { if [ "$1" -ge 1073741824 ]; then printf '%d.%d GB' $(($1 / 1073741824)) $(($1 % 1073741824 * 10 / 1073741824)); else printf '%d MB' $(($1 / 1048576)); fi; }
timing() {        # $1 = start ($SECONDS), $2 = amount done, $3 = total -> "1m02s, ~3m10s left"
    local el=$((SECONDS - $1))
    printf '%s' "$(hms "$el")"
    if [ "$2" -gt 0 ] && [ "$2" -lt "$3" ] && [ "$el" -ge 2 ]; then
        printf ', ~%s left' "$(hms $(( el * ($3 - $2) / $2 )))"
    fi
}

# ---------- validate ----------------------------------------------------------
[ -n "$EVENT_RAW" ] || { echo "Error: an event name is required (-e)." >&2; usage; }
EVENT=$(printf '%s' "$EVENT_RAW" | tr '[:upper:]' '[:lower:]' \
        | sed -e 's/[^a-z0-9]\{1,\}/-/g' -e 's/^-//' -e 's/-$//')
[ -n "$EVENT" ] || die "event name '$EVENT_RAW' has no usable letters or digits."
[ -z "$FORCE_DATE" ] || is_ymd "$FORCE_DATE" || die "-D must be YYYYMMDD, got '$FORCE_DATE'."
[ "$WAIT_CARD" -eq 0 ] || [ "$EJECT" -eq 1 ] || die "-w requires -x."

# -K / PHOTO_KEYWORDS: split on commas, trim, drop blanks and repeats.
KEYWORD_LIST=(); KEYWORD_COUNT=0; KEYWORD_TEXT=""
IFS=',' read -r -d '' -a _kws < <(printf '%s\0' "$KEYWORDS")
for kw in ${_kws[@]+"${_kws[@]}"}; do
    kw="${kw#"${kw%%[![:space:]]*}"}"; kw="${kw%"${kw##*[![:space:]]}"}"
    [ -n "$kw" ] || continue
    case ",$KEYWORD_TEXT," in *",$kw,"*) continue ;; esac
    KEYWORD_LIST+=("$kw"); KEYWORD_COUNT=$((KEYWORD_COUNT + 1))
    KEYWORD_TEXT="${KEYWORD_TEXT:+$KEYWORD_TEXT,}$kw"
done
# -E / -T / -W: creator contact info (Iptc4xmpCore:CreatorContactInfo).
CONTACT_ARGS=()
[ -z "$CONTACT_EMAIL" ] || CONTACT_ARGS+=( "-XMP-iptcCore:CreatorWorkEmail=$CONTACT_EMAIL" )
[ -z "$CONTACT_PHONE" ] || CONTACT_ARGS+=( "-XMP-iptcCore:CreatorWorkTelephone=$CONTACT_PHONE" )
[ -z "$CONTACT_URL" ] || CONTACT_ARGS+=( "-XMP-iptcCore:CreatorWorkURL=$CONTACT_URL" )
TODAY_DATE=$(date +%Y%m%d)

[ -n "$DEST_ROOT" ] || die "a destination root is required (-d DEST or PHOTO_IMPORT_DEST)."
[ -d "$DEST_ROOT" ] || die "destination '$DEST_ROOT' not found."
DEST_ROOT=$(cd "$DEST_ROOT" && pwd)     # the DNG converter needs absolute paths
[ -w "$DEST_ROOT" ] || [ "$DRY_RUN" -eq 1 ] || die "destination '$DEST_ROOT' is not writable."

command -v exiftool >/dev/null 2>&1 || die "exiftool not found. Install it with: brew install exiftool"
if [ "$COMPRESS_NEF" -eq 1 ] && [ "$SKIP_DNG" -eq 0 ] && [ "$DRY_RUN" -eq 0 ]; then
    command -v zip >/dev/null 2>&1 && command -v unzip >/dev/null 2>&1 || \
        die "zip/unzip not found. Install them, or use -z (or PHOTO_COMPRESS_RAW=0) to skip RAW compression."
fi
[ -f "$RENAME_RAW" ] || die "phototools_rename_raw.sh not found next to this script ($SCRIPT_DIR)."
if [ "$SKIP_DNG" -eq 0 ] && [ "$DRY_RUN" -eq 0 ] && [ ! -x "$DNG_CONVERTER" ]; then
    die "Adobe DNG Converter not found at:
  $DNG_CONVERTER
Install it from Adobe, set DNG_CONVERTER to its path, or use -k to skip DNG conversion."
fi

# The card: the mounted volume with a DCIM folder (other than the destination).
AUTO_SOURCE=0
if [ -z "$SOURCE" ]; then
    AUTO_SOURCE=1
    found=0
    for v in "$VOLUMES_DIR"/*; do
        [ -d "$v/DCIM" ] || continue
        [ "$(cd "$v" && pwd)" = "$DEST_ROOT" ] && continue
        SOURCE="$v"; found=$((found + 1))
    done
    [ $found -gt 0 ] || die "no SD card found (no volume in $VOLUMES_DIR has a DCIM folder). Use -s to name one."
    [ $found -eq 1 ] || die "more than one volume has a DCIM folder — name the card with -s."
fi
[ -d "$SOURCE" ] || die "source '$SOURCE' not found."
SOURCE=$(cd "$SOURCE" && pwd)

# Remember other cards already mounted, so selecting one explicitly never
# causes an unrelated existing card to be imported on a later pass.
SCAN_VOLUMES="$AUTO_SOURCE"
other_cards=()
if [ -d "$VOLUMES_DIR" ]; then
    volumes_path=$(cd "$VOLUMES_DIR" && pwd)
    if [ "$(dirname "$SOURCE")" = "$volumes_path" ]; then SCAN_VOLUMES=1; fi
    if [ "$SCAN_VOLUMES" -eq 1 ]; then
        for v in "$VOLUMES_DIR"/*; do
            [ -d "$v/DCIM" ] || continue
            card_path=$(cd "$v" && pwd)
            [ "$card_path" = "$SOURCE" ] || other_cards+=("$card_path")
        done
    fi
fi

MANIFEST="$DEST_ROOT/.photo-import-manifest.tsv"
[ -e "$MANIFEST" ] || [ "$DRY_RUN" -eq 1 ] || : > "$MANIFEST"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/photo-import.XXXXXX") || die "cannot create a temp folder"
trap 'rm -rf "$WORK"' EXIT
CONV_PID=""       # DNG converter running in the background (it ignores Ctrl-C itself)
trap 'echo ""; [ -n "$CONV_PID" ] && kill "$CONV_PID" 2>/dev/null
      echo "Interrupted — re-run the same command to finish." >&2; exit 130' INT TERM

log "Event:   $EVENT"
log "Card:    $SOURCE"
log "Dest:    $DEST_ROOT"
[ "$TODAY_ONLY" -eq 0 ] || log "Date:    today ($TODAY_DATE)"
if [ "$SKIP_DNG" -eq 0 ]; then
    if [ -n "$COPYRIGHT_OWNER" ]; then
        log "Rights:  © <capture year> $COPYRIGHT_OWNER"
    else
        log "Rights:  none (set -c OWNER or PHOTO_COPYRIGHT_OWNER to add a copyright)"
    fi
    if [ -n "$PHOTOGRAPHER" ]; then
        log "Keyword: photographer=$PHOTOGRAPHER"
    fi
    if [ "$KEYWORD_COUNT" -gt 0 ]; then
        log "Keywords: ${KEYWORD_TEXT//,/, }"
    fi
    if [ -n "$CAPTION" ]; then
        log "Caption: $CAPTION"
    fi
    [ -z "$CONTACT_EMAIL" ] || log "Contact: email $CONTACT_EMAIL"
    [ -z "$CONTACT_PHONE" ] || log "Contact: phone $CONTACT_PHONE"
    [ -z "$CONTACT_URL" ] || log "Contact: website $CONTACT_URL"
fi
log ""
vlog "settings: verify = $([ "$VERIFY_BYTES" -eq 1 ] && echo byte-for-byte || echo size); camera name = $([ "$CAMERA_NAME" -eq 1 ] && echo yes || echo no); skip DNG = $SKIP_DNG; compress RAW = $COMPRESS_NEF; force = $FORCE; today only = $TODAY_ONLY; forced date = ${FORCE_DATE:-<none>}; eject = $EJECT; dry run = $DRY_RUN"
vlog "paths: rename_raw = $RENAME_RAW; DNG converter = $DNG_CONVERTER ($DNG_OPTS); manifest = $MANIFEST; temp folder = $WORK"

followup=0
while :; do
# ---------- 1. plan: what is new on the card, and which date is it? -----------
scan="$SOURCE"; [ -d "$SOURCE/DCIM" ] && scan="$SOURCE/DCIM"
find "$scan" -type f ! -name '.*' ! -path '*/.*' > "$WORK/files"
vlog "scanning $scan: $(wc -l < "$WORK/files" | tr -d ' ') file(s) found"
confirm_large_dry_run "$(wc -l < "$WORK/files" | tr -d ' ')"

# Capture time for every file in one exiftool pass: path, YYYYMMDDHHMMSS, subsec.
# -progress reports "[n/total]" on stderr, which drives the status line.
: > "$WORK/exif"
if [ -s "$WORK/files" ]; then
    log "Reading capture dates from $(wc -l < "$WORK/files" | tr -d ' ') file(s)..."
    exiftool -q -q -m -f -fast2 -progress -d '%Y%m%d%H%M%S' \
             -p '$Directory/$FileName	$DateTimeOriginal	$SubSecTimeOriginal' \
             -@ "$WORK/files" 2>&1 > "$WORK/exif" |
    while IFS= read -r line; do
        case "$line" in
            "======== "*"/"*"]")
                c="${line##* \[}"; c="${c%]}"
                progress $(( ${c%/*} * 100 / ${c#*/} )) "Reading capture dates... $c" ;;
        esac
    done
    progress_end
fi
awk -F'\t' 'NR == FNR { t[$1] = $2 "\t" $3; next }
            { print $0 "\t" (($0 in t) ? t[$0] : "-\t-") }' \
    "$WORK/exif" "$WORK/files" > "$WORK/plan"

TODO=(); TODO_KEY=(); TODO_DATE=(); TODO_SIZE=()
total_bytes=0; archive_bytes=0; raw_bytes=0; already=0
dates_seen="|"
plan_n=$(wc -l < "$WORK/plan" | tr -d ' '); k=0

while IFS=$'\t' read -r f dto sub; do
    [ -n "$f" ] || continue
    k=$((k + 1))
    progress $(( k * 100 / plan_n )) "Checking against the manifest... $k/$plan_n"
    name=$(basename "$f")
    size=$(file_size "$f"); mtime=$(file_epoch "$f")
    sub=$(printf '%s' "$sub" | tr -cd '0-9')
    # Identity of a file: name + size + EXIF capture time. (Card timestamps
    # can shift an hour with daylight saving, so they're only a fallback.)
    case "$dto" in
        [12][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9])
            key="$name	$size	$dto$sub" ;;
        *)  key="$name	$size	$mtime" ;;
    esac
    capture_date="${dto:0:8}"; is_ymd "$capture_date" || capture_date=$(epoch_ymd "$mtime")
    if [ "$TODAY_ONLY" -eq 1 ] && [ "$capture_date" != "$TODAY_DATE" ]; then
        vlog "skip $f: captured $capture_date, not today"
        continue
    fi
    if { [ "$FORCE" -eq 0 ] || [ "$followup" -eq 1 ]; } && grep -qxF "$key" "$MANIFEST" 2>/dev/null; then
        vlog "skip $f: already in the manifest"
        already=$((already + 1)); continue
    fi

    if [ -n "$FORCE_DATE" ]; then d="$FORCE_DATE"
    else d="$capture_date"
    fi
    vlog "new $f: capture date $capture_date, filed under $d/$(ext_of "$f")/"
    TODO+=("$f"); TODO_KEY+=("$key"); TODO_DATE+=("$d"); TODO_SIZE+=("$size")
    total_bytes=$((total_bytes + size))
    ext=$(ext_of "$name")
    is_raw "$ext" && archive_bytes=$((archive_bytes + size))
    is_convert_raw "$ext" && raw_bytes=$((raw_bytes + size))
done < "$WORK/plan"
progress_end

# Camera raw files (NEFs, CR2s, ...), DNGs, and JPGs left in .incoming by an interrupted run are finished too.
leftover=0; unsafe_paths=0
for inc in "$DEST_ROOT"/[12][0-9][0-9][0-9][01][0-9][0-3][0-9]/*/.incoming; do
    t=$(basename "$(dirname "$inc")")
    is_convert_raw "$t" || [ "$t" = DNG ] || [ "$t" = JPG ] || continue
    type_dir=$(dirname "$inc"); date_dir=$(dirname "$type_dir")
    if [ -L "$date_dir" ] || [ -L "$type_dir" ] || [ -L "$inc" ]; then
        echo "FAIL  refusing symlink in incoming path: $inc" >&2
        unsafe_paths=$((unsafe_paths + 1))
        continue
    fi
    [ -d "$inc" ] || continue
    n=$(find "$inc" -maxdepth 1 -type f -iname "*.$t" | wc -l | tr -d ' ')
    [ "$n" -gt 0 ] || continue
    d=$(basename "$(dirname "$(dirname "$inc")")")
    leftover=$((leftover + n))
    log "Resume:  $n $t(s) in $d/$t/.incoming from an earlier run"
    add_date "$d"
done

log "New:     ${#TODO[@]} file(s), $((total_bytes / 1048576)) MB   (already imported: $already)"
i=0; while [ $i -lt ${#TODO[@]} ]; do add_date "${TODO_DATE[$i]}"; i=$((i + 1)); done
DATES=$(printf '%s' "$dates_seen" | tr '|' '\n' | sed '/^$/d' | sort)
[ -n "$DATES" ] && log "Dates:   $(echo $DATES)"
log ""

for day in $DATES; do
    date_dir="$DEST_ROOT/$day"
    if [ -L "$date_dir" ]; then
        echo "FAIL  refusing symlink date directory: $date_dir" >&2
        unsafe_paths=$((unsafe_paths + 1))
        continue
    fi
    for type in $CONVERT_TYPES JPG DNG; do
        type_dir="$date_dir/$type"
        if [ -L "$type_dir" ] || [ -L "$type_dir/.incoming" ]; then
            echo "FAIL  refusing symlink in import path: $type_dir" >&2
            unsafe_paths=$((unsafe_paths + 1))
        fi
    done
done
[ "$unsafe_paths" -eq 0 ] || exit 2

if [ ${#TODO[@]} -eq 0 ] && [ "$leftover" -eq 0 ]; then
    log "Nothing new to import."
    if [ "$EJECT" -eq 0 ] || [ "$DRY_RUN" -eq 1 ]; then exit 0; fi
    if [ "$followup" -eq 1 ]; then
        diskutil eject "$SOURCE" >/dev/null 2>&1 && log "Ejected $SOURCE" || log "Could not eject $SOURCE — eject it in Finder."
        exit 0
    fi
fi

# Free-space check: the copies, plus about as much again for the DNGs, plus 1%.
avail_kb=$(df -Pk "$DEST_ROOT" | awk 'NR==2 {print $4}')
need_bytes=$(( total_bytes + (SKIP_DNG ? 0 : raw_bytes) + (SKIP_DNG || ! COMPRESS_NEF ? 0 : archive_bytes) ))
need_kb=$(( need_bytes / 1024 + need_bytes / 102400 ))
vlog "free space on $DEST_ROOT: need about $((need_kb / 1024)) MB, have $((avail_kb / 1024)) MB"
[ "$need_kb" -le "$avail_kb" ] || \
    die "not enough space on $DEST_ROOT: need $((need_kb / 1024)) MB, have $((avail_kb / 1024)) MB."

if [ "$DRY_RUN" -eq 1 ]; then
    i=0
    while [ $i -lt ${#TODO[@]} ]; do
        log "WOULD COPY  ${TODO[$i]} -> ${TODO_DATE[$i]}/$(ext_of "${TODO[$i]}")/"
        i=$((i + 1))
    done
    for day in $DATES; do
        [ -d "$DEST_ROOT/$day/prod" ] || log "WOULD CREATE  $day/prod/"
    done
    log ""
    log "Dry run complete — nothing was changed. $CONVERT_NAMES, DNGs, and JPGs would then be renamed to capture time"
    [ "$SKIP_DNG" -eq 0 ] && log "and the $CONVERT_NAMES converted to <date>/DNG/<YYYYMMDD>-$EVENT-<nnnnn>.dng"
    [ "$SKIP_DNG" -eq 0 ] && [ "$COMPRESS_NEF" -eq 1 ] && log "and recognized RAW folders (except DNG) zipped to <date>/<extension>.zip"
    exit 0
fi

# Restore into a staging directory first. Merge without overwriting existing
# files, including when a prior -z import created a conflicting name.
: > "$WORK/restored"
: > "$WORK/restore-failed"
restore_raw_zip() { # $1 = date, $2 = uppercase extension
    local day="$1" type="$2" dir="$DEST_ROOT/$1" archive="$DEST_ROOT/$1/$2.zip"
    local tag="$1/$2" stage="$WORK/restore-$1-$2" f rel dest stem suffix n candidate entry
    grep -qxF "$tag" "$WORK/restored" && return 0
    grep -qxF "$tag" "$WORK/restore-failed" && return 1
    if [ -L "$dir" ] || [ -L "$dir/$type" ] || [ -L "$dir/$type/.incoming" ] || [ -L "$archive" ]; then
        echo "FAIL  refusing symlink at $day/$type or $type.zip" >&2
        printf '%s\n' "$tag" >> "$WORK/restore-failed"
        return 1
    fi
    if [ ! -f "$archive" ]; then
        printf '%s\n' "$tag" >> "$WORK/restored"
        return 0
    fi
    log "$day: restoring $type.zip..."
    if ! command -v unzip >/dev/null 2>&1 || ! mkdir -p "$stage" ||
       ! unzip -tq "$archive" >/dev/null 2>&1 ||
       ! unzip -Z -1 "$archive" > "$WORK/archive-entries" ||
       unzip -Z -l "$archive" | grep -q '^l' ||
       { [ -d "$dir/$type" ] && [ -n "$(find "$dir/$type" -type l -print -quit)" ]; }; then
        echo "FAIL  could not restore $day/$type.zip safely (archive retained)" >&2
        printf '%s\n' "$tag" >> "$WORK/restore-failed"
        return 1
    fi
    while IFS= read -r entry; do
        case "$entry" in
            "$type/"*) case "/$entry/" in */../*|*/./*) entry="" ;; esac ;;
            *) entry="" ;;
        esac
        if [ -z "$entry" ]; then
            echo "FAIL  unsafe entry in $day/$type.zip (archive retained)" >&2
            printf '%s\n' "$tag" >> "$WORK/restore-failed"
            return 1
        fi
    done < "$WORK/archive-entries"
    if ! unzip -q "$archive" -d "$stage" ||
       [ ! -d "$stage/$type" ]; then
        echo "FAIL  could not restore $day/$type.zip (archive retained)" >&2
        printf '%s\n' "$tag" >> "$WORK/restore-failed"
        return 1
    fi
    if ! find "$stage/$type" -type f > "$WORK/restore-files"; then
        echo "FAIL  could not enumerate $day/$type.zip (archive retained)" >&2
        printf '%s\n' "$tag" >> "$WORK/restore-failed"
        return 1
    fi
    while IFS= read -r f; do
        rel="${f#"$stage/$type/"}"; dest="$dir/$type/$rel"
        if ! mkdir -p "$(dirname "$dest")"; then
            echo "FAIL  could not restore $day/$type.zip (archive retained)" >&2
            printf '%s\n' "$tag" >> "$WORK/restore-failed"
            return 1
        fi
        stem="$dest"; suffix=""
        case "${dest##*/}" in *.*) stem="${dest%.*}"; suffix=".${dest##*.}" ;; esac
        candidate="$dest"; n=0
        while [ -e "$candidate" ] || [ -L "$candidate" ]; do
            [ ! -L "$candidate" ] && cmp -s "$f" "$candidate" && break
            n=$((n + 1)); candidate="${stem}_$n$suffix"
        done
        if [ ! -e "$candidate" ] && [ ! -L "$candidate" ] && { ! cp -p "$f" "$candidate" || ! cmp -s "$f" "$candidate"; }; then
            echo "FAIL  could not restore $day/$type.zip (archive retained)" >&2
            printf '%s\n' "$tag" >> "$WORK/restore-failed"
            return 1
        fi
    done < "$WORK/restore-files"
    printf '%s\n' "$tag" >> "$WORK/restored"
    rm -rf "$stage"
}

# ---------- 2. copy + verify --------------------------------------------------
copied=0; failed=0; raw_new=0
done_bytes=0; t0=$SECONDS
i=0
while [ $i -lt ${#TODO[@]} ]; do
    f="${TODO[$i]}"; key="${TODO_KEY[$i]}"; d="${TODO_DATE[$i]}"; i=$((i + 1))
    name=$(basename "$f"); ext=$(ext_of "$f")
    if [ -L "$DEST_ROOT/$d" ] || [ -L "$DEST_ROOT/$d/$ext" ] ||
       [ -L "$DEST_ROOT/$d/$ext/.incoming" ]; then
        echo "FAIL  refusing symlink in import path: $d/$ext" >&2
        failed=$((failed + 1)); continue
    fi
    if is_raw "$ext" && ! restore_raw_zip "$d" "$ext"; then
        failed=$((failed + 1)); continue
    fi
    p=100; [ "$total_bytes" -gt 0 ] && p=$(( done_bytes * 100 / total_bytes ))
    progress "$p" "Copying $i/${#TODO[@]} ($p%)  $(size_h $done_bytes) of $(size_h $total_bytes)  $(timing $t0 $done_bytes $total_bytes)  $name"
    done_bytes=$((done_bytes + ${TODO_SIZE[$((i - 1))]}))
    case "$ext" in
        DNG|JPG) dir="$DEST_ROOT/$d/$ext/.incoming" ;;  # DNGs/JPGs wait until renamed
        *)       dir="$DEST_ROOT/$d/$ext"
                 is_convert_raw "$ext" && dir="$dir/.incoming" ;;  # raw files wait until renamed (+ converted)
    esac
    mkdir -p "$dir" || die "cannot create $dir"
    # Remember the event for raw files, in case the run is interrupted and resumed.
    if is_convert_raw "$ext"; then
        if [ -e "$dir/.event" ]; then
            pending_event=$(head -n 1 "$dir/.event")
            [ -z "$pending_event" ] || [ "$pending_event" = "$EVENT" ] || \
                die "$ext files for $d are still waiting for event '$pending_event'; finish that import before staging event '$EVENT'."
        else
            printf '%s\n' "$EVENT" > "$dir/.event"
        fi
    fi

    # Free target name (camera counters roll over: DSC_0001 can repeat).
    # An identical file already there means it's a duplicate — don't copy it.
    stem="${name%.*}"; sfx=""; [ "$name" != "${name##*.}" ] && sfx=".${name##*.}"
    target="$dir/$name"; n=0; ok=0
    # Generic RAWs retain camera filenames, but may be duplicate backup files
    # with a different name. Compare against all previously filed files.
    if is_raw "$ext" && ! is_convert_raw "$ext"; then
        for existing in "$dir"/*; do
            [ -f "$existing" ] && [ ! -L "$existing" ] || continue
            [ "$(ext_of "$existing")" = "$ext" ] || continue
            if cmp -s "$f" "$existing"; then ok=2; target="$existing"; break; fi
        done
    fi
    while [ "$ok" -ne 2 ] && { [ -e "$target" ] || [ -L "$target" ]; }; do
        if [ ! -L "$target" ] && cmp -s "$f" "$target"; then ok=2; break; fi
        vlog "$target already exists with different contents; trying another name"
        n=$((n + 1)); target="$dir/${stem}_$n$sfx"
    done
    if [ $ok -eq 2 ]; then
        vlog "$f is identical to $target; not copied"
        printf '%s\n' "$key" >> "$MANIFEST"; already=$((already + 1)); continue
    fi

    vlog "copying $f -> $target ($([ "$VERIFY_BYTES" -eq 1 ] && echo "byte-for-byte" || echo "size") check)"
    if cp -p "$f" "$target" 2>/dev/null; then
        if [ "$VERIFY_BYTES" -eq 1 ]; then
            cmp -s "$f" "$target" && ok=1
        else
            [ "$(file_size "$target")" = "$(file_size "$f")" ] && ok=1
        fi
    fi
    if [ $ok -eq 1 ]; then
        vlog "verified $target; added to the manifest"
        printf '%s\n' "$key" >> "$MANIFEST"
        copied=$((copied + 1))
        is_convert_raw "$ext" && raw_new=$((raw_new + 1))
    else
        rm -f "$target"
        progress_end; echo "FAIL  copy $f" >&2
        failed=$((failed + 1))
    fi
done
progress_end
log "Copied $copied file(s) ($raw_new raw) in $(hms $((SECONDS - t0))), $failed failed."

check_card=0
if [ "$EJECT" -eq 1 ] && [ "$failed" -eq 0 ]; then
    check_card=1
    vlog "ejecting $SOURCE"
    if diskutil eject "$SOURCE" >/dev/null 2>&1; then
        log "Ejected $SOURCE. You can switch cards while processing continues."
    else
        log "Could not eject $SOURCE — eject it in Finder before switching cards. Processing continues."
    fi
fi

# Every date folder gets an empty prod/ next to NEF/ and DNG/; an existing one is left alone.
for day in $DATES; do
    if [ -L "$DEST_ROOT/$day" ]; then
        echo "FAIL  refusing symlink date directory: $DEST_ROOT/$day" >&2
        failed=$((failed + 1)); continue
    fi
    [ -d "$DEST_ROOT/$day" ] || continue
    [ -d "$DEST_ROOT/$day/prod" ] && continue
    if mkdir -p "$DEST_ROOT/$day/prod"; then
        log "Created  $day/prod/"
    else
        echo "FAIL  could not create $DEST_ROOT/$day/prod" >&2
        failed=$((failed + 1))
    fi
done

# ---------- 3 + 4. per date folder: rename, drop duplicates, convert, file ---
shopt -s nullglob
converted=0; conv_failed=0; dupes=0; jpg_dupes=0; raw_zipped=0

next_serial() {   # $1 = DNG dir, $2 = prefix; highest existing NNNNN, plus one
    local max=0 f n
    for f in "$1/$2"-[0-9][0-9][0-9][0-9][0-9].[Dd][Nn][Gg]; do
        n="${f##*-}"; n="${n%.*}"; n=$((10#$n))
        [ "$n" -gt "$max" ] && max=$n
    done
    echo $((max + 1))
}

file_photo() {    # $1 = NEF/JPG in .incoming, $2 = its final dir; move it (and any sidecar) out
    local src="$1" nd="$2" base t n=0 side side_ext side_target dest_stem="${3:-}"
    base=$(basename "$src"); t="$nd/$base"
    if [ -n "$dest_stem" ]; then
        t="$nd/$dest_stem.${base##*.}"
    else
        while [ -e "$t" ] || [ -L "$t" ]; do n=$((n + 1)); t="$nd/${base%.*}_$n.${base##*.}"; done
    fi
    vlog "filing $src -> $t"
    mv -n "$src" "$t"
    for side in "$src.xmp" "$src.XMP" "${src%.*}.xmp" "${src%.*}.XMP"; do
        [ -e "$side" ] || continue
        side_ext="${side##*.}"
        case "$side" in
            "$src".*) side_target="$t.$side_ext" ;;
            *)        side_target="${t%.*}.$side_ext" ;;
        esac
        vlog "filing sidecar $side -> $side_target"
        mv -n "$side" "$side_target"
    done
}

is_duplicate() {  # $1 = renamed NEF/JPG in .incoming, $2 = its final dir
    # Also check timestamp-only names from archives created before camera naming.
    local f="$1" nd="$2" stem root camera_time c
    stem=$(basename "$f"); stem="${stem%.*}"
    root=$(printf '%s' "$stem" | sed 's/_[1-9][0-9]\{0,2\}$//')
    for c in "$nd/$root".* "$nd/${root}"_[1-9]*.*; do
        [ ! -L "$c" ] && [ "$(ext_of "$c")" = "$(ext_of "$f")" ] && cmp -s "$f" "$c" && return 0
    done
    if [ "$CAMERA_NAME" -eq 1 ]; then
        camera_time="${root:0:14}"
        for c in "$nd/$camera_time"*; do
            [ ! -L "$c" ] && [ "$(ext_of "$c")" = "$(ext_of "$f")" ] && cmp -s "$f" "$c" && return 0
        done
    fi
    return 1
}

run_rename() {    # $1 = .incoming dir, $2 = file count, then any phototools_rename_raw.sh options
    local inc="$1" total="$2" n=0 line
    shift 2
    [ "$VERBOSE" -eq 0 ] || set -- -v "$@"
    vlog "running: bash $RENAME_RAW $* $inc"
    bash "$RENAME_RAW" "$@" "$inc" 2>&1 | while IFS= read -r line; do
        case "$line" in
            "OK "*)       n=$((n + 1))
                          if [ "$VERBOSE" -eq 1 ]; then progress_end; echo "          $line"
                          else progress $(( n * 100 / total )) "          renaming... $n/$total"; fi ;;
            FAIL*|SKIP*)  progress_end; echo "          $line" >&2 ;;
            Renamed:*)    progress_end; echo "          $line" ;;
            *)            [ "$VERBOSE" -eq 0 ] || [ -z "$line" ] || { progress_end; echo "          $line"; } ;;
        esac
    done
}

compress_raw() {  # $1 = YYYYMMDD, $2 = uppercase extension
    local day="$1" type="$2" dir="$DEST_ROOT/$1" tmp tmpdir f n=0
    local verify="$WORK/verify-$1-$2" bad=0
    [ -d "$dir/$type" ] && [ ! -L "$dir/$type" ] && [ ! -d "$dir/$type/.incoming" ] || return 0
    restore_raw_zip "$day" "$type" || { failed=$((failed + 1)); return 0; }
    : > "$WORK/compress-files"
    if ! (cd "$dir" && find "$type" -type f ! -iname '*.dng' -print0) > "$WORK/compress-files0"; then
        echo "FAIL  could not enumerate $day/$type (left as is)" >&2
        failed=$((failed + 1)); return 0
    fi
    while IFS= read -r -d '' f; do
        case "$f" in *$'\n'*|*$'\r'*) bad=1 ;; *) printf '%s\n' "$f" >> "$WORK/compress-files" ;; esac
    done < "$WORK/compress-files0"
    if [ "$bad" -ne 0 ]; then
        echo "FAIL  cannot safely compress $day/$type: filename contains a newline" >&2
        failed=$((failed + 1)); return 0
    fi
    [ -s "$WORK/compress-files" ] || return 0
    while :; do
        tmpdir="$dir/.photo-compress-$$-$type-$n"
        if mkdir "$tmpdir" 2>/dev/null; then break; fi
        if [ ! -e "$tmpdir" ] && [ ! -L "$tmpdir" ]; then
            echo "FAIL  cannot create staging directory for $day/$type" >&2
            failed=$((failed + 1)); return 0
        fi
        n=$((n + 1))
    done
    tmp="$tmpdir/archive.zip"
    log "$day: compressing $type/ to $type.zip..."
    vlog "zipping selected files in $dir/$type to $tmp, then testing it"
    if (cd "$dir" && zip -q "$tmp" -@ < "$WORK/compress-files") &&
       unzip -tq "$tmp" >/dev/null 2>&1 &&
       unzip -Z -1 "$tmp" | LC_ALL=C sort > "$WORK/compressed-entries" &&
       LC_ALL=C sort "$WORK/compress-files" > "$WORK/expected-entries" &&
       cmp -s "$WORK/compressed-entries" "$WORK/expected-entries" &&
       mkdir -p "$verify" && unzip -q "$tmp" -d "$verify"; then
        while IFS= read -r f; do
            if ! cmp -s "$dir/$f" "$verify/$f"; then bad=1; break; fi
        done < "$WORK/compress-files"
    else
        bad=1
    fi
    if [ "$bad" -eq 0 ] && [ ! -L "$dir/$type.zip" ] && [ ! -d "$dir/$type.zip" ] && mv -f "$tmp" "$dir/$type.zip"; then
        while IFS= read -r f; do
            if [ ! -L "$dir/$f" ] && cmp -s "$dir/$f" "$verify/$f"; then
                rm -f "$dir/$f" || failed=$((failed + 1))
            else
                echo "FAIL  $day/$f changed during compression (left as is)" >&2
                failed=$((failed + 1))
            fi
        done < "$WORK/compress-files"
        rmdir "$dir/$type" 2>/dev/null || :
        raw_zipped=$((raw_zipped + 1))
    else
        echo "WARN  could not compress $day/$type (left as is)" >&2
        failed=$((failed + 1))
    fi
    rm -f "$tmp"
    rmdir "$tmpdir" 2>/dev/null || :
    rm -rf "$verify"
    return 0
}

process_jpgs() {  # $1 = YYYYMMDD; rename new JPGs to capture time and file them in JPG/
    local day="$1" jd inc jpgs f
    jd="$DEST_ROOT/$day/JPG"; inc="$jd/.incoming"
    jpgs=( "$inc"/*.[Jj][Pp][Gg] )
    [ ${#jpgs[@]} -gt 0 ] || { rmdir "$inc" 2>/dev/null; return 0; }

    log ""
    log "$day: renaming ${#jpgs[@]} JPG(s) to capture time..."
    if [ "$CAMERA_NAME" -eq 1 ]; then
        run_rename "$inc" "${#jpgs[@]}" -m -e jpg
    else
        run_rename "$inc" "${#jpgs[@]}" -e jpg
    fi

    jpgs=( "$inc"/*.[Jj][Pp][Gg] )
    for f in "${jpgs[@]}"; do
        if is_duplicate "$f" "$jd"; then
            log "          duplicate of an existing photo, skipped: $(basename "$f")"
            rm -f "$f"; jpg_dupes=$((jpg_dupes + 1))
        else
            file_photo "$f" "$jd"
        fi
    done
    rmdir "$inc" 2>/dev/null
    return 0
}

write_rights() {  # $1 = YYYYMMDD, $2 = file count; applies $WORK/rights.args; fails if exiftool does
    local day="$1" total="$2" common n ok=1 kw
    [ -s "$WORK/rights.args" ] || return 0
    log "$day: writing copyright/photographer/keywords/caption/contact..."
    common=( -q -q -m -overwrite_original )
    [ -z "$COPYRIGHT_OWNER" ] || common+=( -MWG:Creator="$COPYRIGHT_OWNER" -XMP-xmpRights:Marked=True )
    [ -z "$PHOTOGRAPHER" ] || common+=( "-MWG:Keywords-=photographer=$PHOTOGRAPHER" "-MWG:Keywords+=photographer=$PHOTOGRAPHER" )
    if [ "$KEYWORD_COUNT" -gt 0 ]; then
        for kw in "${KEYWORD_LIST[@]}"; do
            common+=( "-MWG:Keywords-=$kw" "-MWG:Keywords+=$kw" )
        done
    fi
    [ -z "$CAPTION" ] || common+=( "-MWG:Description=$CAPTION" )
    common+=( ${CONTACT_ARGS[@]+"${CONTACT_ARGS[@]}"} )
    # -echo3 prints one line as each file is finished, for the status line.
    exiftool -@ "$WORK/rights.args" -common_args "${common[@]}" -echo3 . \
             2>/dev/null | {
        n=0
        while IFS= read -r _; do
            n=$((n + 1)); progress $(( n * 100 / total )) "          writing metadata... $n/$total"
        done
    }
    [ "${PIPESTATUS[0]}" -eq 0 ] || ok=0
    progress_end
    [ "$ok" -eq 1 ] || echo "FAIL  could not write copyright/photographer/keywords/caption/contact to $day's DNGs (re-run to retry)" >&2
    [ "$ok" -eq 1 ]
}

process_dng() {   # $1 = YYYYMMDD; rename imported DNGs to capture time, tag them, and file them in DNG/
    local day="$1" dd inc dngs f base dt total=0 rights_ok=1
    dd="$DEST_ROOT/$day/DNG"; inc="$dd/.incoming"
    dngs=( "$inc"/*.[Dd][Nn][Gg] )
    [ ${#dngs[@]} -gt 0 ] || { rmdir "$inc" 2>/dev/null; return 0; }

    log ""
    log "$day: renaming ${#dngs[@]} DNG file(s) to capture time..."
    if [ "$CAMERA_NAME" -eq 1 ]; then
        run_rename "$inc" "${#dngs[@]}" -m -e dng
    else
        run_rename "$inc" "${#dngs[@]}" -e dng
    fi

    dngs=( "$inc"/*.[Dd][Nn][Gg] )          # sorted = capture order after renaming
    # Copyright, photographer, keywords, caption and contact info go in before filing, so a failure leaves the DNGs to retry.
    if [ "$SKIP_DNG" -eq 0 ] && { [ -n "$COPYRIGHT_OWNER" ] || [ -n "$PHOTOGRAPHER" ] || [ "$KEYWORD_COUNT" -gt 0 ] || [ -n "$CAPTION" ] || [ "${#CONTACT_ARGS[@]}" -gt 0 ]; }; then
        exiftool -q -q -m -f -ext dng -d '%Y%m%d' -p '$FileName	$DateTimeOriginal' "$inc" \
            > "$WORK/dates" 2>/dev/null
        : > "$WORK/rights.args"
        for f in "${dngs[@]}"; do
            base=$(basename "$f")
            dt=$(awk -F'\t' -v n="$base" '$1 == n {print $2; exit}' "$WORK/dates")
            is_ymd "$dt" || dt="$day"
            [ -s "$WORK/rights.args" ] && echo "-execute" >> "$WORK/rights.args"
            if [ -n "$COPYRIGHT_OWNER" ]; then
                vlog "copyright for $base: © ${dt:0:4} $COPYRIGHT_OWNER"
                printf '%s\n' "-MWG:Copyright=© ${dt:0:4} $COPYRIGHT_OWNER" >> "$WORK/rights.args"
            fi
            [ -z "$PHOTOGRAPHER" ] || vlog "keyword for $base: photographer=$PHOTOGRAPHER"
            [ "$KEYWORD_COUNT" -eq 0 ] || vlog "keywords for $base: $KEYWORD_TEXT"
            printf '%s\n' "$f" >> "$WORK/rights.args"
            total=$((total + 1))
        done
        write_rights "$day" "$total" || rights_ok=0
    fi
    if [ "$rights_ok" -eq 0 ]; then
        conv_failed=$((conv_failed + ${#dngs[@]}))
        return 0
    fi

    for f in "${dngs[@]}"; do
        if is_duplicate "$f" "$dd"; then
            log "          duplicate of an existing photo, skipped: $(basename "$f")"
            rm -f "$f"; dupes=$((dupes + 1))
        else
            file_photo "$f" "$dd"
        fi
    done
    rmdir "$inc" 2>/dev/null
    return 0
}

list_raw() {      # $1 = .incoming dir, $2 = a type in CONVERT_TYPES; sets nefs to its files (any case), sorted
    local pat="" lower i
    lower=$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')
    for ((i = 0; i < ${#2}; i++)); do pat="${pat}[${2:i:1}${lower:i:1}]"; done
    # shellcheck disable=SC2206  # $pat is a glob pattern.
    nefs=( "$1"/*.$pat )
}

process_date() {  # $1 = YYYYMMDD; $2 = raw extension (one of CONVERT_TYPES)
    local day="$1" raw_type="$2" raw_ext nd dd inc din ev nefs f j base stem dng c dt prefix cur_prefix serial camera_stem out rights_ok t0 made total
    raw_ext=$(printf '%s' "$raw_type" | tr '[:upper:]' '[:lower:]')
    nd="$DEST_ROOT/$day/$raw_type"; inc="$nd/.incoming"
    dd="$DEST_ROOT/$day/DNG"; din="$dd/.converting"
    list_raw "$inc" "$raw_type"
    [ ${#nefs[@]} -gt 0 ] || { rm -f "$inc/.event"; rmdir "$inc" 2>/dev/null; return 0; }

    restore_raw_zip "$day" "$raw_type" || { failed=$((failed + 1)); return 0; }

    ev="$EVENT"
    [ -s "$inc/.event" ] && ev=$(head -n 1 "$inc/.event")

    log ""
    log "$day: renaming ${#nefs[@]} $raw_type file(s) to capture time..."
    if [ "$CAMERA_NAME" -eq 1 ]; then
        if [ "$raw_type" = "NEF" ]; then
            run_rename "$inc" "${#nefs[@]}" -m
        else
            run_rename "$inc" "${#nefs[@]}" -m -e "$raw_ext"
        fi
    else
        if [ "$raw_type" = "NEF" ]; then
            run_rename "$inc" "${#nefs[@]}"
        else
            run_rename "$inc" "${#nefs[@]}" -e "$raw_ext"
        fi
    fi

    # Drop any raw file that is byte-identical to one already imported.
    list_raw "$inc" "$raw_type"
    for f in "${nefs[@]}"; do
        if is_duplicate "$f" "$nd"; then
            log "          duplicate of an existing photo, skipped: $(basename "$f")"
            rm -f "$f"; dupes=$((dupes + 1))
        fi
    done
    list_raw "$inc" "$raw_type"             # sorted = capture order after renaming
    [ ${#nefs[@]} -gt 0 ] || { rm -f "$inc/.event"; rmdir "$inc" 2>/dev/null; return 0; }

    if [ "$SKIP_DNG" -eq 1 ]; then
        for f in "${nefs[@]}"; do file_photo "$f" "$nd"; done
    else
        log "$day: converting ${#nefs[@]} $raw_type file(s) to DNG ($ev)..."
        rm -rf "$din"; mkdir -p "$din" || die "cannot create $din"
        t0=$SECONDS; j=0
        while [ $j -lt ${#nefs[@]} ]; do         # one converter launch per batch
            # Run in the background and count the DNGs as they appear.
            vlog "converting $raw_type files $((j + 1))-$((j + DNG_BATCH < ${#nefs[@]} ? j + DNG_BATCH : ${#nefs[@]})) of ${#nefs[@]}: $DNG_CONVERTER $DNG_OPTS -d $din"
            # shellcheck disable=SC2086
            "$DNG_CONVERTER" $DNG_OPTS -d "$din" "${nefs[@]:$j:$DNG_BATCH}" >/dev/null 2>&1 &
            CONV_PID=$!
            while kill -0 "$CONV_PID" 2>/dev/null; do
                made=( "$din"/*.[Dd][Nn][Gg] )
                progress $(( ${#made[@]} * 100 / ${#nefs[@]} )) \
                    "          converting... ${#made[@]}/${#nefs[@]}  $(timing $t0 ${#made[@]} ${#nefs[@]})"
                sleep 1
            done
            wait "$CONV_PID"; CONV_PID=""
            j=$((j + DNG_BATCH))
        done
        progress_end
        log "          converted in $(hms $((SECONDS - t0)))"

        exiftool -q -q -m -f -ext "$raw_ext" -d '%Y%m%d' -p '$FileName	$DateTimeOriginal' "$inc" \
            > "$WORK/dates" 2>/dev/null

        # Copyright, photographer, keywords, caption and contact info go in before filing, so a failure leaves the raw files to retry.
        rights_ok=1
        if [ -n "$COPYRIGHT_OWNER" ] || [ -n "$PHOTOGRAPHER" ] || [ "$KEYWORD_COUNT" -gt 0 ] || [ -n "$CAPTION" ] || [ "${#CONTACT_ARGS[@]}" -gt 0 ]; then
            : > "$WORK/rights.args"
            total=0
            for f in "${nefs[@]}"; do
                base=$(basename "$f"); stem="${base%.*}"
                for c in "$din/$stem.dng" "$din/$stem.DNG"; do
                    [ -e "$c" ] || continue
                    dt=$(awk -F'\t' -v n="$base" '$1 == n {print $2; exit}' "$WORK/dates")
                    is_ymd "$dt" || dt="$day"
                    [ -s "$WORK/rights.args" ] && echo "-execute" >> "$WORK/rights.args"
                    if [ -n "$COPYRIGHT_OWNER" ]; then
                        vlog "copyright for $(basename "$c"): © ${dt:0:4} $COPYRIGHT_OWNER"
                        printf '%s\n' "-MWG:Copyright=© ${dt:0:4} $COPYRIGHT_OWNER" >> "$WORK/rights.args"
                    fi
                    [ -z "$PHOTOGRAPHER" ] || vlog "keyword for $(basename "$c"): photographer=$PHOTOGRAPHER"
                    [ "$KEYWORD_COUNT" -eq 0 ] || vlog "keywords for $(basename "$c"): $KEYWORD_TEXT"
                    printf '%s\n' "$c" >> "$WORK/rights.args"
                    total=$((total + 1))
                    break   # on a case-insensitive disk .dng and .DNG are the same file
                done
            done
            write_rights "$day" "$total" || rights_ok=0
        fi

        cur_prefix=""; serial=0
        for f in "${nefs[@]}"; do
            [ "$rights_ok" -eq 1 ] || { conv_failed=$((conv_failed + 1)); continue; }
            base=$(basename "$f"); stem="${base%.*}"; dng=""
            for c in "$din/$stem.dng" "$din/$stem.DNG"; do [ -e "$c" ] && dng="$c"; done
            if [ -z "$dng" ]; then
                echo "FAIL  DNG conversion: $day/$raw_type/.incoming/$base (re-run to retry)" >&2
                conv_failed=$((conv_failed + 1)); continue
            fi
            dt=$(awk -F'\t' -v n="$base" '$1 == n {print $2; exit}' "$WORK/dates")
            is_ymd "$dt" || dt="$day"
            if [ "$CAMERA_NAME" -eq 1 ]; then
                camera_stem="$stem"
                serial=1
                while [ -e "$dd/$camera_stem.dng" ] || [ -e "$nd/$camera_stem.${f##*.}" ]; do
                    camera_stem="${stem}_$serial"
                    serial=$((serial + 1))
                done
                out="$dd/$camera_stem.dng"
            else
                prefix="$dt-$ev"
                # Continue from the highest number already there (e.g. an earlier card).
                if [ "$prefix" != "$cur_prefix" ]; then cur_prefix="$prefix"; serial=$(next_serial "$dd" "$prefix"); fi
                out=$(printf '%s/%s-%05d.dng' "$dd" "$prefix" "$serial")
                while [ -e "$out" ]; do serial=$((serial + 1)); out=$(printf '%s/%s-%05d.dng' "$dd" "$prefix" "$serial"); done
            fi
            vlog "filing DNG $dng -> $out"
            if mv -n "$dng" "$out" && [ -e "$out" ] && [ ! -e "$dng" ]; then
                serial=$((serial + 1)); converted=$((converted + 1))
                if [ "$CAMERA_NAME" -eq 1 ]; then
                    file_photo "$f" "$nd" "$camera_stem"
                else
                    file_photo "$f" "$nd"
                fi
            else
                echo "FAIL  could not file $dng" >&2
                conv_failed=$((conv_failed + 1))
            fi
        done
        rm -rf "$din"
    fi
    list_raw "$inc" "$raw_type"
    if [ ${#nefs[@]} -eq 0 ]; then rm -f "$inc/.event"; rmdir "$inc" 2>/dev/null; fi
    return 0
}

for day in $DATES; do
    unsafe_day=0
    if [ -L "$DEST_ROOT/$day" ]; then unsafe_day=1; fi
    for type in $CONVERT_TYPES JPG DNG; do
        if [ -L "$DEST_ROOT/$day/$type" ] || [ -L "$DEST_ROOT/$day/$type/.incoming" ]; then unsafe_day=1; fi
    done
    if [ "$unsafe_day" -ne 0 ]; then
        echo "FAIL  refusing symlink in import paths for $day" >&2
        failed=$((failed + 1)); continue
    fi
    process_jpgs "$day"; process_dng "$day"
    for raw_type in $CONVERT_TYPES; do process_date "$day" "$raw_type"; done
    if [ "$COMPRESS_NEF" -eq 1 ] && [ "$SKIP_DNG" -eq 0 ]; then
        for raw_dir in "$DEST_ROOT/$day"/*; do
            [ -d "$raw_dir" ] && [ ! -L "$raw_dir" ] || continue
            raw_type=$(basename "$raw_dir")
            is_raw "$raw_type" && compress_raw "$day" "$raw_type"
        done
    fi
done
log ""
[ "$SKIP_DNG" -eq 0 ] && log "Converted $converted raw file(s) to DNG, $conv_failed failed."
[ "$raw_zipped" -gt 0 ] && log "Compressed $raw_zipped RAW folder(s) to extension ZIPs."
[ "$dupes" -gt 0 ] && log "Dropped $dupes duplicate raw file(s)."
[ "$jpg_dupes" -gt 0 ] && log "Dropped $jpg_dupes duplicate JPG(s)."

# ---------- 5. wrap up --------------------------------------------------------
log ""
log "Done in $(hms $SECONDS)."
for day in $DATES; do
    [ -d "$DEST_ROOT/$day" ] || continue
    line=""
    for sub in "$DEST_ROOT/$day"/*/; do
        c=$(find "$sub" -maxdepth 1 -type f ! -name '.*' | wc -l | tr -d ' ')
        line="$line  $(basename "$sub")/ $c"
    done
    log "  $day:$line"
done

if [ "$failed" -gt 0 ] || [ "$conv_failed" -gt 0 ]; then
    log ""
    log "Some files had problems (see FAIL lines above)."
    exit 2
fi

[ "$check_card" -eq 1 ] || exit 0
if [ "$WAIT_CARD" -eq 1 ]; then
    log "Insert another card and press Enter to check, or enter q to finish:"
    IFS= read -r reply || exit 0
    case "$reply" in q|Q) exit 0 ;; esac
fi
next_source=""
if [ "$SCAN_VOLUMES" -eq 1 ]; then
    found=0
    for v in "$VOLUMES_DIR"/*; do
        [ -d "$v/DCIM" ] || continue
        card_path=$(cd "$v" && pwd)
        [ "$card_path" = "$DEST_ROOT" ] && continue
        skip_card=0
        for other_card in ${other_cards[@]+"${other_cards[@]}"}; do
            [ "$card_path" = "$other_card" ] && skip_card=1
        done
        [ "$skip_card" -eq 0 ] || continue
        next_source="$v"; found=$((found + 1))
    done
    if [ "$found" -gt 1 ]; then
        log "More than one card found — use -s to select one."
        exit 0
    fi
elif [ -d "$SOURCE" ]; then
    next_source="$SOURCE"
fi
if [ -z "$next_source" ]; then
    log "No replacement card found."
    exit 0
fi
SOURCE=$(cd "$next_source" && pwd)
followup=1
log "Checking replacement card: $SOURCE"
done
