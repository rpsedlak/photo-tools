#!/usr/bin/env bash
#
# phototools_upload_aws.sh — upload a photo folder to Amazon S3 with the AWS CLI.
#
# AWS CLI credentials and region are taken from the normal AWS CLI configuration
# (for example, `aws configure` or `aws sso login`).
#
# Usage:
#   phototools_upload_aws.sh -b BUCKET [-p PREFIX] [-e EXTENSIONS] [-n] [-v] [-S] DIR
#     -b BUCKET     S3 bucket to upload to (default: $AWS_BUCKET)
#     -p PREFIX     optional destination prefix inside the bucket
#     -e EXTENSIONS comma-separated filename extensions to ignore
#                   (default: $PHOTO_UPLOAD_IGNORE_EXTENSIONS, else camera RAWs and ZIP)
#     -n            dry run: show what would be uploaded, without changing S3
#     -S            prefix every output line with the date and time (default: off)
#     -v            verbose: show the AWS CLI command being run
#
# Files are uploaded under PREFIX, keeping their paths relative to DIR.
# Camera RAW formats and ZIP files are skipped by default. Existing S3 objects
# are not deleted. Exit status is the AWS CLI exit status.

set -u

DEFAULT_IGNORE_EXTENSIONS="nef,crw,cr2,cr3,raf,rw2,orf,nrw,sr2,srf,arw,3fr,dcr,dcs,drf,erf,fff,iiq,kdc,mef,mos,mrw,pef,raw,rwl,srw,zip"
BUCKET="${AWS_BUCKET:-}"
PREFIX=""
IGNORE_EXTENSIONS="${PHOTO_UPLOAD_IGNORE_EXTENSIONS-$DEFAULT_IGNORE_EXTENSIONS}"
DRY_RUN=0
VERBOSE=0

usage() { sed -n '/^# Usage:/,/^# Files/p' "$0" | sed -e 's/^# \{0,1\}//' -e '$d' >&2; exit 1; }
die() { echo "Error: $*" >&2; exit 1; }

TIMESTAMP=0
ORIG_ARGS=("$@")
while getopts ":Sb:p:e:nvh" opt; do
    case "$opt" in
        b) BUCKET="$OPTARG" ;;
        p) PREFIX="$OPTARG" ;;
        e) IGNORE_EXTENSIONS="$OPTARG" ;;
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

[ $# -eq 1 ] || usage
[ -n "$BUCKET" ] || die "S3 bucket is required; use -b or set AWS_BUCKET."
SOURCE="$1"
[ -d "$SOURCE" ] || die "source folder not found: $SOURCE"
command -v aws >/dev/null 2>&1 || die "AWS CLI (aws) is not installed or not on PATH."

IGNORE_EXTENSIONS=${IGNORE_EXTENSIONS//[[:space:]]/}
if [ -n "$IGNORE_EXTENSIONS" ]; then
    case "$IGNORE_EXTENSIONS" in
        ,*|*,|*,,*) die "extensions must be a comma-separated list without empty entries." ;;
    esac
fi

TARGET="s3://$BUCKET"
PREFIX="${PREFIX#/}"
while [ -n "$PREFIX" ] && [ "${PREFIX%/}" != "$PREFIX" ]; do PREFIX="${PREFIX%/}"; done
[ -z "$PREFIX" ] || TARGET="$TARGET/$PREFIX"

AWS_ARGS=(s3 sync "$SOURCE" "$TARGET" --no-progress)
[ "$DRY_RUN" -eq 1 ] || AWS_ARGS+=(--only-show-errors)
if [ -n "$IGNORE_EXTENSIONS" ]; then
    IFS=',' read -r -a extensions <<< "$IGNORE_EXTENSIONS"
    for extension in "${extensions[@]}"; do
        case "$extension" in
            *[!A-Za-z0-9]*|"") die "invalid extension '$extension'." ;;
        esac
        pattern=""
        for ((i = 0; i < ${#extension}; i++)); do
            char="${extension:i:1}"
            upper=$(printf '%s' "$char" | tr '[:lower:]' '[:upper:]')
            lower=$(printf '%s' "$char" | tr '[:upper:]' '[:lower:]')
            if [ "$upper" = "$lower" ]; then
                pattern="$pattern$char"
            else
                pattern="${pattern}[$lower$upper]"
            fi
        done
        AWS_ARGS+=(--exclude "*.$pattern")
    done
fi
[ "$DRY_RUN" -eq 0 ] || AWS_ARGS+=(--dryrun)

if [ "$VERBOSE" -eq 1 ]; then
    printf 'Uploading %s to %s\n' "$SOURCE" "$TARGET" >&2
    printf 'verbose: aws' >&2
    printf ' %q' "${AWS_ARGS[@]}" >&2
    printf '\n' >&2
fi

aws "${AWS_ARGS[@]}"
