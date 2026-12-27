<#
.SYNOPSIS
Import photos from one SD card onto a destination disk (Windows PowerShell version of phototools_import_photos.sh).

.DESCRIPTION
phototools_import_photos.ps1 imports photos from one SD card in five steps:

  1. COPY    Every file in the card's DCIM folder is copied (never moved -
             the card is left untouched) into a folder for its capture date,
             then a subfolder for its extension, and each copy is verified:
                 <destination>\20261017\NEF\
                                       \CR2\
                                       \CR3\
                                       \CRW\
                                       \RAF\
                                       \RW2\
                                       \ORF\

                                       \NRW\
                                       \SR2\
                                       \SRF\
                                       \ARW\    (and likewise for every other camera raw type)
                                       \DNG\
                                       \JPG\
                                       \MOV\
                 <destination>\20261018\NEF\ ...
             The date comes from the photo's EXIF capture time
             (DateTimeOriginal), or the file's timestamp when there is none.
             Each of those date folders also gets an empty prod\ folder
             (left as-is if it already exists).
             RAW+JPEG shots (DSC_0001.NEF + DSC_0001.JPG) are both copied,
             each to its own extension folder.
  2. RENAME  The newly imported camera raw files (NEF, CR2, CR3, CRW, RAF, RW2, ORF, NRW, SR2, SRF, ARW, 3FR, DCR, DCS, DRF,
             ERF, FFF, IIQ, KDC, MEF, MOS, MRW, PEF, RAW, RWL and SRW), DNGs, and JPGs are renamed to their capture
             time, YYYYMMDDHHMMSS<subsec>.NEF / .JPG, by phototools_rename_raw.ps1 (same
             folder as this script), so they sort by time and the two files
             of a RAW+JPEG shot share a name:
                 20261017\NEF\2026101720184537.NEF
                 20261017\DNG\2026101720184537.DNG   (imported DNGs)
                 20261017\JPG\2026101720184537.JPG
             Other types (MOV, ...) keep their camera names.
  3. DNG     Those camera raw files (NEF, CR2, ..., SRW) are converted with Adobe DNG Converter into the
             date folder's DNG\, named <YYYYMMDD>-<event>-<nnnnn>.dng in
             capture order. JPG files are not converted. DNG files imported
             from the card need no conversion: they are renamed, tagged and
             filed in DNG\.
  4. COPYRIGHT, PHOTOGRAPHER, KEYWORDS, CAPTION AND CONTACT
             With an owner set (-CopyrightOwner, or PHOTO_COPYRIGHT_OWNER),
             each new DNG (converted or imported) gets "(c) <year> <owner>"
             (with the (c) sign) as its copyright, with <year> taken from that
             photo's capture date.
             With a photographer set (-Photographer, or PHOTO_PHOTOGRAPHER),
             each new DNG gets the keyword "photographer=<photographer>" (XMP
             subject, and IPTC keywords if present); existing keywords are kept.
             With keywords set (-Keywords, or PHOTO_KEYWORDS), each new DNG also
             gets every one of those keywords, written the same way.
             With a caption set (-Caption), the same caption is written to
             every new DNG as its description (EXIF ImageDescription, XMP
             dc:description and IPTC Caption-Abstract).
             With a contact email (-ContactEmail), phone (-ContactPhone) or
             website (-ContactWebsite) set, each new DNG gets it in the
             creator contact info (XMP Iptc4xmpCore:CreatorContactInfo).
             Camera raw originals (NEF, CR2, ..., SRW) are never modified.
  5. COMPRESS
             Recognized camera raw folders except DNG are zipped separately,
             e.g. NEF\ into NEF.zip, CR2\ into CR2.zip, MEF\ into MEF.zip and X3F\ into X3F.zip. Each zip is tested
             before its archived files are removed. ZIP entry CRCs are checked
             before restoring or replacing an archive; changed loose files are
             retained. Turn this off with -NoCompress or
             PHOTO_COMPRESS_RAW=0. Not done with -SkipDng, or while that type
             has files waiting for conversion. Earlier archives are restored
             before importing or merging, even when compression is disabled.
             Other recognized raw types (BAY, CAP, CS1, DC2, EIP, GPR, J6I, K25, KC2, MDC, MFW, ORI, PTX, PXN,
             RWZ, STI and X3F, which Adobe DNG Converter does not read) are copied directly under their
             camera names, not renamed or converted to DNG.

Several cards for the same date and event
  Import them one after another. <nnnnn> continues from the highest number
  already in that date's DNG\ for that event, so the second card's DNGs
  carry on (...-00143, ...-00144, ...) and a DNG name is never reused or
  overwritten. Two events on the same day each have their own sequence.

No duplicates
  * A manifest (.photo-import-manifest.tsv on the destination) remembers every
    file imported (name + size + EXIF capture time), so re-inserting a card -
    or importing the backup card from the camera's second slot - copies
    nothing. The manifest has the same format as the Mac version's, so one
    manifest can be shared between both.
  * Before converting, each new raw file is compared byte-for-byte with files
    of the same type already in that date folder; duplicates are dropped.
    New JPGs are checked the same way.

The card is the drive that has a DCIM folder at its root (other than the
destination); name it with -Source if there is none or more than one. -Source
can be a drive root such as E:\ or any folder.

Exit codes: 0 = done, 2 = done but some files had problems (see the FAIL
lines; copy failures prevent ejection), 1 = error (nothing imported).

Requires: exiftool (winget install OliverBetz.ExifTool), Adobe DNG Converter
(free, from Adobe) unless -SkipDng, and phototools_rename_raw.ps1 next to this script.

Works with Windows PowerShell 5.1 and PowerShell 7+.

Environment overrides:
  PHOTO_IMPORT_DEST      destination root (same as -Destination; the
                         parameter overrides it)
  PHOTO_COPYRIGHT_OWNER  default for -CopyrightOwner; set it once, e.g.
                         setx PHOTO_COPYRIGHT_OWNER "Photographer or Studio Name"
  PHOTO_PHOTOGRAPHER     default for -Photographer; set it once, e.g.
                         setx PHOTO_PHOTOGRAPHER "Photographer Name"
  PHOTO_KEYWORDS         default for -Keywords (comma-separated); set it once,
                         e.g. setx PHOTO_KEYWORDS "wedding,Detroit"
  PHOTO_CONTACT_EMAIL    default for -ContactEmail; set it once, e.g.
                         setx PHOTO_CONTACT_EMAIL "you@example.com"
  PHOTO_CONTACT_PHONE    default for -ContactPhone; set it once, e.g.
                         setx PHOTO_CONTACT_PHONE "+1 555 0100"
  PHOTO_CONTACT_WEBSITE  default for -ContactWebsite; set it once, e.g.
                         setx PHOTO_CONTACT_WEBSITE "https://example.com"
  PHOTO_COMPRESS_RAW     set to 0 (or no/false/off/n) to stop compressing raw
                         folders after import (same as -NoCompress)
  PHOTO_COMPRESS_NEF     legacy fallback when PHOTO_COMPRESS_RAW is unset or
                         empty; PHOTO_COMPRESS_RAW takes precedence
  DNG_CONVERTER          path to the converter program (default:
                         C:\Program Files\Adobe\Adobe DNG Converter.exe,
                         else the Program Files (x86) equivalent)
  DNG_OPTS               converter options (default: "-c -p1" = lossless
                         compressed, medium preview). See Adobe's DNG Converter
                         command-line notes.

.PARAMETER EventName
Event name (required). "Detroit Riverwalk" -> detroit-riverwalk

.PARAMETER CopyrightOwner
Copyright owner written into each new DNG, e.g. "Photographer or Studio Name"
(default: $env:PHOTO_COPYRIGHT_OWNER; no copyright if neither is set).

.PARAMETER Photographer
Photographer written into each new DNG as the keyword "photographer=NAME"
(default: $env:PHOTO_PHOTOGRAPHER; no photographer keyword if neither is set).

.PARAMETER Keywords
Keywords written into each new DNG: a comma-separated list such as
"wedding,Detroit,2026", or several values (-Keywords wedding,Detroit)
(default: $env:PHOTO_KEYWORDS; no extra keywords if neither is set).

.PARAMETER Caption
Caption (description) written into every new DNG, e.g. "Opening ceremony"
(default: none; applies to all photos imported in this run).

.PARAMETER ContactEmail
Creator contact email written into each new DNG (XMP
Iptc4xmpCore:CreatorContactInfo; default: $env:PHOTO_CONTACT_EMAIL).

.PARAMETER ContactPhone
Creator contact phone written into each new DNG (default: $env:PHOTO_CONTACT_PHONE).

.PARAMETER ContactWebsite
Creator contact website written into each new DNG (default: $env:PHOTO_CONTACT_WEBSITE).

.PARAMETER Source
The card: a drive root such as E:\ or any folder (default: the drive that has
a DCIM folder at its root).

.PARAMETER Destination
Destination root (required unless $env:PHOTO_IMPORT_DEST is set).

.PARAMETER Date
YYYYMMDD: put everything in this one date folder instead of sorting by each
file's capture date.

.PARAMETER VerifyBytes
Verify copies byte-for-byte (default: size check).

.PARAMETER SkipDng
Copy and rename only; skip DNG conversion and raw compression.

.PARAMETER NoCompress
Do not zip recognized raw folders afterwards (default: zip them;
PHOTO_COMPRESS_RAW=0 turns it off too (PHOTO_COMPRESS_NEF is the legacy fallback).

.PARAMETER Force
Ignore the manifest and copy everything again (identical photos are still
never converted twice).

.PARAMETER Eject
Eject after copying and check for another card after processing (drive roots only).

.PARAMETER WaitForCard
With -Eject, wait for confirmation before checking for another card.

.PARAMETER DryRun
Show what would happen, change nothing.

.PARAMETER Timestamp
Prefix each message with the date and time, e.g. [2026-10-17 20:18:45]. Off by default.

.EXAMPLE
.\phototools_import_photos.ps1 -EventName "Detroit Riverwalk" -Destination D:\Photos -CopyrightOwner "Photographer or Studio Name"

.EXAMPLE
.\phototools_import_photos.ps1 -EventName wedding -Destination D:\Photos -Source E:\ -Eject

.EXAMPLE
.\phototools_import_photos.ps1 -EventName wedding -Destination D:\Photos -DryRun

.NOTES
The DNG conversion and copyright steps need the real Adobe DNG Converter and
exiftool on PATH. Output goes to the console; a line is printed at every 10%
instead of a rewritten status line when the output is redirected to a file.
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory = $true)]
    [AllowEmptyString()]
    [string]$EventName,
    [string]$CopyrightOwner = $env:PHOTO_COPYRIGHT_OWNER,
    [string]$Photographer = $env:PHOTO_PHOTOGRAPHER,
    [string[]]$Keywords = $env:PHOTO_KEYWORDS,
    [string]$Caption,
    [string]$ContactEmail = $env:PHOTO_CONTACT_EMAIL,
    [string]$ContactPhone = $env:PHOTO_CONTACT_PHONE,
    [string]$ContactWebsite = $env:PHOTO_CONTACT_WEBSITE,
    [string]$Source,
    [string]$Destination = $env:PHOTO_IMPORT_DEST,
    [string]$Date,
    [switch]$VerifyBytes,
    [switch]$SkipDng,
    [switch]$NoCompress,
    [switch]$Force,
    [switch]$Eject,
    [switch]$WaitForCard,
    [switch]$DryRun,
    [switch]$Timestamp
)

# Native commands (exiftool) may write to stderr; that must never become a terminating error in 5.1.
$ErrorActionPreference = 'Continue'

# -Timestamp: prefix each message with the date and time (blank lines and in-place status lines are left alone).
function Get-Stamp { if ($Timestamp) { '[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' } else { '' } }
function Write-ErrLine { param([string]$Text) [Console]::Error.WriteLine($(if ($Text) { (Get-Stamp) + $Text } else { $Text })) }
if ($Timestamp) {
    function Write-Host {
        param([Parameter(Position = 0, ValueFromRemainingArguments = $true)][object[]]$Object, [switch]$NoNewline)
        $text = $Object -join ' '
        if ($NoNewline -or -not $text) { Microsoft.PowerShell.Utility\Write-Host -NoNewline:$NoNewline $text }
        else { Microsoft.PowerShell.Utility\Write-Host ((Get-Stamp) + $text) }
    }
    function Write-Output {
        param([Parameter(Position = 0, ValueFromRemainingArguments = $true)][object[]]$InputObject)
        foreach ($o in $InputObject) { if ($o -is [string] -and $o) { (Get-Stamp) + $o } else { $o } }
    }
}

# ---------- settings ----------------------------------------------------------
$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$nameComparer = if ($onWindows) { [StringComparer]::OrdinalIgnoreCase } else { [StringComparer]::Ordinal }
$nameCompare = if ($onWindows) { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
$sep = [string][IO.Path]::DirectorySeparatorChar
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$inv = [Globalization.CultureInfo]::InvariantCulture
$latin1 = [Text.Encoding]::GetEncoding(28591)   # 1:1 byte <-> char, for fast chunk comparison
$copySign = [string][char]0x00A9
$RenameScript = Join-Path $PSScriptRoot 'phototools_rename_raw.ps1'

$DngConverter = $env:DNG_CONVERTER
if (-not $DngConverter) {
    $DngConverter = 'C:\Program Files\Adobe\Adobe DNG Converter.exe'
    foreach ($pf in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $pf) { continue }
        foreach ($relative in @('Adobe\Adobe DNG Converter.exe', 'Adobe\Adobe DNG Converter\Adobe DNG Converter.exe')) {
            $candidate = [IO.Path]::Combine($pf, $relative)
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $DngConverter = $candidate; break }
        }
        if (Test-Path -LiteralPath $DngConverter -PathType Leaf) { break }
    }
}
$DngOpts = if ($env:DNG_OPTS) { $env:DNG_OPTS } else { '-c -p1' }
$DngBatch = 100                  # raw files per converter launch
$DngCmdLimit = 30000             # characters per converter command line

$CompressNef = $true
$compressSetting = if ($env:PHOTO_COMPRESS_RAW) { $env:PHOTO_COMPRESS_RAW } else { $env:PHOTO_COMPRESS_NEF }
if (@('0', 'no', 'false', 'off', 'n') -contains ([string]$compressSetting).ToLowerInvariant()) { $CompressNef = $false }
if ($NoCompress) { $CompressNef = $false }
# -Keywords / PHOTO_KEYWORDS: split on commas, trim, drop blanks and repeats.
$KeywordList = @(@($Keywords) | ForEach-Object { ([string]$_) -split ',' } |
    ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique)
$RawExtensions = @('3FR', 'ARW', 'BAY', 'CAP', 'CR2', 'CR3', 'CRW', 'CS1',
    'DC2', 'DCR', 'DCS', 'DRF', 'EIP', 'ERF', 'FFF', 'GPR', 'IIQ', 'J6I',
    'K25', 'KC2', 'KDC', 'MDC', 'MEF', 'MFW', 'MOS', 'MRW', 'NEF', 'NRW',
    'ORF', 'ORI', 'PEF', 'PTX', 'PXN', 'RAF', 'RAW', 'RWL', 'RW2', 'RWZ',
    'SR2', 'SRF', 'SRW', 'STI', 'X3F')
# RAW types that are renamed to capture time and converted to DNG (the formats Adobe DNG Converter reads).
# Other recognized RAW types are copied under their camera names and archived without conversion.
$ConvertTypes = @('NEF', 'CR2', 'CR3', 'CRW', 'RAF', 'RW2', 'ORF', 'NRW', 'SR2', 'SRF', 'ARW',
    '3FR', 'DCR', 'DCS', 'DRF', 'ERF', 'FFF', 'IIQ', 'KDC', 'MEF', 'MOS', 'MRW', 'PEF', 'RAW', 'RWL', 'SRW')
$ConvertNames = ($ConvertTypes | ForEach-Object { "${_}s" }) -join ', '   # NEFs, CR2s, ...

$script:Clock = [Diagnostics.Stopwatch]::StartNew()
$script:ProgTty = -not [Console]::IsOutputRedirected
$script:ProgStep = -1
$script:ProgLen = 0
$script:ProgLast = -1000
$script:ExifExit = 0
$script:ConvProc = $null
$script:Finished = $false
$script:Failed = 0
$script:ConvFailed = 0
$script:Converted = 0
$script:Dupes = 0
$script:JpgDupes = 0
$script:NefZipped = 0

try { Add-Type -AssemblyName System.IO.Compression } catch { Write-Verbose 'System.IO.Compression not loaded' }
try { Add-Type -AssemblyName System.IO.Compression.FileSystem } catch { Write-Verbose 'System.IO.Compression.FileSystem not loaded' }

# ---------- helpers -----------------------------------------------------------
function Write-Line { param([string]$Text) Write-Host $Text }
function Write-Err { param([string]$Text) Write-ErrLine $Text }

function Stop-Import {
    param([string]$Message)
    $script:Finished = $true
    Write-Err "Error: $Message"
    exit 1
}

function Get-IntDiv { param([long]$A, [long]$B) [long][Math]::Floor($A / $B) }

function Test-Ymd { param([string]$Text) $Text -match '^[12][0-9]{3}[01][0-9][0-3][0-9]$' }

function Get-ExtOf {
    param([string]$Path)
    $e = [IO.Path]::GetExtension([IO.Path]::GetFileName($Path)).TrimStart('.')
    if ($e) { $e.ToUpperInvariant() } else { 'OTHER' }
}

function Get-CleanPath {
    param([string]$Path)
    $full = [IO.Path]::GetFullPath($Path)
    $root = [IO.Path]::GetPathRoot($full)
    if ($full.Length -gt $root.Length) { $full = $full.TrimEnd([char]'\', [char]'/') }
    $full
}

# ---------- progress display --------------------------------------------------
# On a terminal one status line is rewritten in place; when the output goes to
# a file or pipe, a line is printed at every 10% instead.
function Show-Status {
    param([long]$Percent, [string]$Text)
    if ($script:ProgTty) {
        $now = $script:Clock.ElapsedMilliseconds
        if (($now - $script:ProgLast) -lt 100) { return }
        $script:ProgLast = $now
        $width = 0
        try { $width = [Console]::WindowWidth } catch { $width = 0 }
        if ($width -gt 1 -and $Text.Length -ge $width) { $Text = $Text.Substring(0, $width - 1) }
        $pad = ''
        if ($script:ProgLen -gt $Text.Length) { $pad = ' ' * ($script:ProgLen - $Text.Length) }
        Write-Host ("`r" + $Text + $pad) -NoNewline
        $script:ProgLen = $Text.Length
    } else {
        $step = [int](Get-IntDiv ([Math]::Min([Math]::Max($Percent, 0), 100)) 10)
        if ($step -ne $script:ProgStep) {
            $script:ProgStep = $step
            Write-Host $Text
        }
    }
}

function Clear-Status {     # clear the status line before normal output resumes
    if ($script:ProgTty -and $script:ProgLen -gt 0) {
        Write-Host ("`r" + (' ' * $script:ProgLen) + "`r") -NoNewline
    }
    $script:ProgLen = 0
    $script:ProgStep = -1
}

function Get-ElapsedSec { [long][Math]::Floor($script:Clock.Elapsed.TotalSeconds) }

function Format-Hms {
    param([long]$Seconds)
    if ($Seconds -ge 3600) {
        '{0}h{1:D2}m' -f (Get-IntDiv $Seconds 3600), (Get-IntDiv ($Seconds % 3600) 60)
    } else {
        '{0}m{1:D2}s' -f (Get-IntDiv $Seconds 60), ($Seconds % 60)
    }
}

function Format-SizeH {
    param([long]$Bytes)
    if ($Bytes -ge 1073741824) {
        '{0}.{1} GB' -f (Get-IntDiv $Bytes 1073741824), (Get-IntDiv (($Bytes % 1073741824) * 10) 1073741824)
    } else {
        '{0} MB' -f (Get-IntDiv $Bytes 1048576)
    }
}

function Get-Timing {       # "1m02s, ~3m10s left"
    param([long]$Start, [long]$Done, [long]$Total)
    $el = (Get-ElapsedSec) - $Start
    $text = Format-Hms $el
    if ($Done -gt 0 -and $Done -lt $Total -and $el -ge 2) {
        $text += ', ~' + (Format-Hms (Get-IntDiv ($el * ($Total - $Done)) $Done)) + ' left'
    }
    $text
}

# ---------- file helpers ------------------------------------------------------
function Write-ArgFile {    # UTF-8 without BOM, LF newlines
    param([string]$Path, [string[]]$Lines)
    [IO.File]::WriteAllText($Path, (($Lines -join "`n") + "`n"), $utf8NoBom)
}

# Run exiftool with its arguments in a UTF-8 argument file, so folder names and
# owner names with accented or non-Latin characters survive on any code page.
# -CommonArgs go in a second argument file after -common_args (they apply to every
# -execute section). Emits exiftool's output lines; its exit code is in $script:ExifExit.
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [string[]]$CommonArgs)
    $charsetArgs = @('-charset', 'filename=UTF8', '-charset', 'UTF8')
    $argFile = [IO.Path]::GetTempFileName()
    $commonFile = $null
    try {
        Write-ArgFile $argFile ($charsetArgs + $ToolArgs)
        $cmd = @('-charset', 'UTF8', '-@', $argFile)
        if ($CommonArgs) {
            $commonFile = [IO.Path]::GetTempFileName()
            Write-ArgFile $commonFile ($charsetArgs + $CommonArgs)
            $cmd += @('-common_args', '-charset', 'UTF8', '-@', $commonFile)
        }
        & exiftool @cmd 2>$null
        $script:ExifExit = $LASTEXITCODE
    } finally {
        Remove-Item -LiteralPath $argFile -Force -ErrorAction SilentlyContinue
        if ($commonFile) { Remove-Item -LiteralPath $commonFile -Force -ErrorAction SilentlyContinue }
    }
}

function Read-Full {        # fill the buffer from the stream; returns the byte count (less only at the end)
    param([IO.Stream]$Stream, [byte[]]$Buffer)
    $got = 0
    while ($got -lt $Buffer.Length) {
        $n = $Stream.Read($Buffer, $got, $Buffer.Length - $got)
        if ($n -le 0) { break }
        $got += $n
    }
    $got
}

function Compare-Stream {   # byte-for-byte, 1 MB at a time
    param([IO.Stream]$A, [IO.Stream]$B)
    $bufA = New-Object byte[] 1048576
    $bufB = New-Object byte[] 1048576
    while ($true) {
        $na = Read-Full $A $bufA
        $nb = Read-Full $B $bufB
        if ($na -ne $nb) { return $false }
        if ($na -eq 0) { return $true }
        if (-not [string]::Equals($latin1.GetString($bufA, 0, $na), $latin1.GetString($bufB, 0, $nb), [StringComparison]::Ordinal)) { return $false }
    }
}

function Compare-FileBytes {    # size check first, then the contents; like cmp -s
    param([string]$PathA, [string]$PathB)
    $sa = $null; $sb = $null
    try {
        if ((New-Object IO.FileInfo $PathA).Length -ne (New-Object IO.FileInfo $PathB).Length) { return $false }
        $sa = New-Object IO.FileStream($PathA, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $sb = New-Object IO.FileStream($PathB, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        return (Compare-Stream $sa $sb)
    } catch {
        return $false
    } finally {
        if ($sa) { $sa.Dispose() }
        if ($sb) { $sb.Dispose() }
    }
}

# All files under a folder, skipping hidden files and folders (names starting with '.').
function Get-ScanFiles {
    param([string]$Root)
    $result = New-Object 'System.Collections.Generic.List[string]'
    $stack = New-Object 'System.Collections.Generic.Stack[string]'
    $stack.Push($Root)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        try {
            foreach ($f in [IO.Directory]::GetFiles($dir)) {
                if (-not [IO.Path]::GetFileName($f).StartsWith('.')) { $result.Add($f) }
            }
            foreach ($d in [IO.Directory]::GetDirectories($dir)) {
                if ([IO.Path]::GetFileName($d).StartsWith('.')) { continue }
                if (([IO.File]::GetAttributes($d) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { continue }
                $stack.Push($d)
            }
        } catch {
            Stop-Import "cannot read folder $dir : $_"
        }
    }
    $all = $result.ToArray()
    [Array]::Sort($all, [StringComparer]::Ordinal)
    $all
}

# Files directly in a folder with this extension (any case), no hidden files, sorted by name.
function Get-IncomingFiles {
    param([string]$Dir, [string]$Ext)
    if (-not [IO.Directory]::Exists($Dir)) { return @() }
    $result = New-Object 'System.Collections.Generic.List[string]'
    foreach ($f in [IO.Directory]::GetFiles($Dir)) {
        $n = [IO.Path]::GetFileName($f)
        if ($n.StartsWith('.')) { continue }
        if ([IO.Path]::GetExtension($n).Equals(".$Ext", [StringComparison]::OrdinalIgnoreCase)) { $result.Add($f) }
    }
    $all = $result.ToArray()
    [Array]::Sort($all, [StringComparer]::Ordinal)
    $all
}

function Remove-EmptyDir {
    param([string]$Path)
    try { if ([IO.Directory]::Exists($Path)) { [IO.Directory]::Delete($Path) } } catch { Write-Verbose "$Path is not empty" }
}

function Remove-FileQuiet {
    param([string]$Path)
    try { [IO.File]::Delete($Path) } catch { Write-Verbose "could not delete ${Path}: $_" }
}

function Remove-Tree {
    param([string]$Path)
    try { if ([IO.Directory]::Exists($Path)) { [IO.Directory]::Delete($Path, $true) } } catch { Write-Verbose "could not remove ${Path}: $_" }
}

function Test-PathExists { param([string]$Path) [IO.File]::Exists($Path) -or [IO.Directory]::Exists($Path) }

function Add-ManifestKey {
    param([string]$Key)
    if ($script:ManifestSet.Add($Key)) {
        [IO.File]::AppendAllText($script:Manifest, $Key + "`n", $utf8NoBom)
    }
}

# ---------- per-date steps ----------------------------------------------------
function Get-NextSerial {   # highest existing NNNNN for the prefix, plus one
    param([string]$Dir, [string]$Prefix)
    $max = 0
    if ([IO.Directory]::Exists($Dir)) {
        $rx = '^' + [regex]::Escape($Prefix) + '-([0-9]{5})\.dng$'
        foreach ($f in [IO.Directory]::GetFiles($Dir)) {
            $m = [regex]::Match([IO.Path]::GetFileName($f), $rx, [Text.RegularExpressions.RegexOptions]::IgnoreCase)
            if ($m.Success) {
                $n = [int]$m.Groups[1].Value
                if ($n -gt $max) { $max = $n }
            }
        }
    }
    $max + 1
}

# Move a raw/JPG (and any sidecar) out of .incoming into its final folder.
function Move-ToFinal {
    param([string]$Src, [string]$FinalDir, $Names)
    $script:LastFiledTarget = $null
    $base = [IO.Path]::GetFileName($Src)
    $stem = [IO.Path]::GetFileNameWithoutExtension($Src)
    $ext = [IO.Path]::GetExtension($Src)
    $target = Join-Path $FinalDir $base
    $n = 0
    while (Test-PathExists $target) { $n++; $target = Join-Path $FinalDir "${stem}_$n$ext" }
    try {
        [IO.File]::Move($Src, $target)     # fails rather than overwrite, like mv -n
        $Names.Add([IO.Path]::GetFileName($target))
    } catch {
        Write-Err "FAIL  could not file $Src"
        $script:Failed++
        return $false
    }
    $srcStem = [IO.Path]::Combine([IO.Path]::GetDirectoryName($Src), $stem)
    foreach ($side in @("$Src.xmp", "$Src.XMP", "$srcStem.xmp", "$srcStem.XMP")) {
        if (-not [IO.File]::Exists($side)) { continue }
        $sideExt = [IO.Path]::GetExtension($side)
        if ($side.StartsWith("$Src.", [StringComparison]::Ordinal)) {
            $sideTarget = "$target$sideExt"
        } else {
            $targetStem = [IO.Path]::GetFileNameWithoutExtension($target)
            $sideTarget = Join-Path $FinalDir "$targetStem$sideExt"
        }
        if (Test-PathExists $sideTarget) {
            Write-Err "FAIL  sidecar destination already exists: $sideTarget"
            $script:Failed++
            continue
        }
        try { [IO.File]::Move($side, $sideTarget) } catch {
            Write-Err "FAIL  could not move sidecar $side"
            $script:Failed++
        }
    }
    $script:LastFiledTarget = $target
    return $true
}

function Restore-FiledPhoto {
    param([string]$FiledPath, [string]$IncomingPath)
    try {
        [IO.File]::Move($FiledPath, $IncomingPath)
    } catch {
        Write-Err "FAIL  could not restore $FiledPath to $IncomingPath"
        return $false
    }
    $fileStem = [IO.Path]::GetFileNameWithoutExtension($FiledPath)
    $incomingStem = [IO.Path]::GetFileNameWithoutExtension($IncomingPath)
    $fileDir = [IO.Path]::GetDirectoryName($FiledPath)
    $incomingDir = [IO.Path]::GetDirectoryName($IncomingPath)
    foreach ($pair in @(
        [pscustomobject]@{ From = "$FiledPath.xmp"; To = "$IncomingPath.xmp" },
        [pscustomobject]@{ From = "$FiledPath.XMP"; To = "$IncomingPath.XMP" },
        [pscustomobject]@{ From = (Join-Path $fileDir "$fileStem.xmp"); To = (Join-Path $incomingDir "$incomingStem.xmp") },
        [pscustomobject]@{ From = (Join-Path $fileDir "$fileStem.XMP"); To = (Join-Path $incomingDir "$incomingStem.XMP") }
    )) {
        if (-not [IO.File]::Exists($pair.From)) { continue }
        try {
            [IO.File]::Move($pair.From, $pair.To)
        } catch {
            Write-Err "FAIL  could not restore sidecar $($pair.From)"
            return $false
        }
    }
    return $true
}

# Same photo => same capture-time name (rename_raw adds _1, _2 on clashes).
function Test-Duplicate {
    param([string]$File, [string]$FinalDir, $Names, [string[]]$AdditionalFiles = @())
    $stem = [IO.Path]::GetFileNameWithoutExtension($File)
    $root = [regex]::Replace($stem, '_[1-9][0-9]{0,2}$', '')
    $r1 = $root + '.'
    $r2 = $root + '_'
    $timestamp = [regex]::Match($root, '^([0-9]{14})')
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    foreach ($name in $Names) { $candidates.Add((Join-Path $FinalDir $name)) }
    foreach ($candidate in $AdditionalFiles) { $candidates.Add($candidate) }
    foreach ($candidate in $candidates) {
        if (-not [IO.Path]::GetExtension($candidate).Equals([IO.Path]::GetExtension($File), [StringComparison]::OrdinalIgnoreCase)) { continue }
        $name = [IO.Path]::GetFileName($candidate)
        $hit = $false
        if ($name.StartsWith($r1, $nameCompare)) {
            $hit = $true
        } elseif ($name.StartsWith($r2, $nameCompare) -and $name.Length -gt $r2.Length) {
            $c = $name[$r2.Length]
            if ($c -ge [char]'1' -and $c -le [char]'9' -and $name.IndexOf('.', $r2.Length + 1) -ge 0) { $hit = $true }
        }
        if (-not $hit -and $timestamp.Success) {
            $candidateStem = [IO.Path]::GetFileNameWithoutExtension($candidate)
            $candidateRoot = [regex]::Replace($candidateStem, '_[1-9][0-9]{0,2}$', '')
            $candidateTimestamp = [regex]::Match($candidateRoot, '^([0-9]{14})(?=$|[0-9-])')
            $hit = $candidateTimestamp.Success -and $candidateTimestamp.Groups[1].Value -eq $timestamp.Groups[1].Value
        }
        if ($hit -and (Compare-FileBytes $File $candidate)) { return $true }
    }
    return $false
}

function Get-FolderNames {  # names of the files directly in a folder
    param([string]$Dir)
    $names = New-Object 'System.Collections.Generic.List[string]'
    if ([IO.Directory]::Exists($Dir)) {
        foreach ($f in [IO.Directory]::GetFiles($Dir)) { $names.Add([IO.Path]::GetFileName($f)) }
    }
    # a comma keeps the (possibly empty) list from being unrolled
    , $names
}

# Run phototools_rename_raw.ps1 in-process and turn its output into progress.
function Invoke-Rename {
    param([string]$Inc, [int]$Total, [string]$Ext)
    $renameArgs = @{ Directory = $Inc }
    if ($Ext) { $renameArgs.Extension = $Ext }
    $state = @{ N = 0 }
    & $RenameScript @renameArgs 2>&1 | ForEach-Object {
        $line = [string]$_
        if ($line.StartsWith('OK ', [StringComparison]::Ordinal)) {
            $state.N++
            Show-Status (Get-IntDiv ($state.N * 100) $Total) "          renaming... $($state.N)/$Total"
        } elseif ($line.StartsWith('FAIL', [StringComparison]::Ordinal)) {
            $script:Failed++
            Clear-Status
            Write-Err "          $line"
        } elseif ($line.StartsWith('SKIP', [StringComparison]::Ordinal)) {
            Clear-Status
            Write-Err "          $line"
        } elseif ($line.StartsWith('Renamed:', [StringComparison]::Ordinal)) {
            Clear-Status
            Write-Line "          $line"
        }
    }
    Clear-Status
}

# Reject links in the raw tree rather than following them outside the date folder.
function Assert-SafeRawPath {
    param([string]$Root, [string]$Path)
    $current = $Root
    if ([IO.File]::Exists($current) -or [IO.Directory]::Exists($current)) {
        if (([IO.File]::GetAttributes($current) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "link in raw path: $current" }
    }
    $relative = $Path.Substring($Root.Length).TrimStart([char]'\', [char]'/')
    foreach ($part in ($relative -split '[/\\]')) {
        if (-not $part) { continue }
        $current = Join-Path $current $part
        if ([IO.File]::Exists($current) -or [IO.Directory]::Exists($current)) {
            if (([IO.File]::GetAttributes($current) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "link in raw path: $current" }
        }
    }
}

function Get-SafeRawFiles {
    param([string]$Root)
    Assert-SafeRawPath $Root $Root
    $pending = New-Object 'System.Collections.Generic.Stack[string]'
    $pending.Push($Root)
    while ($pending.Count -gt 0) {
        foreach ($path in [IO.Directory]::GetFileSystemEntries($pending.Pop())) {
            Assert-SafeRawPath $Root $path
            if ([IO.Directory]::Exists($path)) { $pending.Push($path) }
            elseif (-not [IO.Path]::GetExtension($path).Equals('.dng', [StringComparison]::OrdinalIgnoreCase)) { $path }
        }
    }
}

function Assert-ZipCrc {
    param([IO.Compression.ZipArchive]$Zip)
    if (-not ('PhotoImportZipCrc' -as [type])) {
        Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.IO;
using System.Reflection;

// Reflection keeps Add-Type independent of System.IO.Compression references in PowerShell 5.1.
public static class PhotoImportZipCrc {
    private static readonly uint[] Table = BuildTable();
    private static uint[] BuildTable() {
        var table = new uint[256];
        for (uint i = 0; i < table.Length; i++) {
            uint value = i;
            for (int bit = 0; bit < 8; bit++)
                value = (value >> 1) ^ ((value & 1) != 0 ? 0xedb88320u : 0u);
            table[i] = value;
        }
        return table;
    }

    public static void Validate(object entry) {
        const BindingFlags flags = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        var type = entry.GetType();
        var property = type.GetProperty("Crc32", flags);
        var field = type.GetField("_crc32", flags);
        if (property == null && field == null)
            throw new InvalidOperationException("ZIP CRC metadata is unavailable");
        object stored = property != null ? property.GetValue(entry, null) : field.GetValue(entry);
        if (!(stored is uint)) throw new InvalidOperationException("ZIP CRC metadata is invalid");
        uint crc = 0xffffffff;
        long length = 0;
        byte[] buffer = new byte[65536];
        var open = type.GetMethod("Open", Type.EmptyTypes);
        var lengthProperty = type.GetProperty("Length");
        if (open == null || lengthProperty == null)
            throw new InvalidOperationException("ZIP entry validation is unavailable");
        using (Stream stream = (Stream)open.Invoke(entry, null)) {
            int count;
            while ((count = stream.Read(buffer, 0, buffer.Length)) != 0) {
                length += count;
                for (int i = 0; i < count; i++)
                    crc = (crc >> 8) ^ Table[(crc ^ buffer[i]) & 0xff];
            }
        }
        if ((crc ^ 0xffffffff) != (uint)stored || length != (long)lengthProperty.GetValue(entry, null))
            throw new InvalidDataException("ZIP entry CRC or length mismatch");
    }
}
'@
    }
    foreach ($entry in $Zip.Entries) { [PhotoImportZipCrc]::Validate($entry) }
}

function Remove-VerifiedRawFile {
    param([IO.Compression.ZipArchiveEntry]$Entry, [string]$Path)
    Assert-SafeRawPath $script:DestRoot $Path
    $es = $Entry.Open()
    $fs = $null
    try {
        $fs = New-Object IO.FileStream($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        if (-not (Compare-Stream $es $fs)) { return $false }
    } finally {
        $es.Dispose()
        if ($fs) { $fs.Dispose() }
    }
    [IO.File]::Delete($Path)
    return $true
}

# Restore an earlier archive without overwriting conflicting loose files.
function Restore-RawZip {
    param([string]$Day, [string]$RawType)
    $dir = Join-Path $script:DestRoot $Day
    $zipPath = Join-Path $dir "$RawType.zip"
    $zip = $null
    try {
        $rawRoot = Get-CleanPath (Join-Path $dir $RawType)
        $dirFull = $rawRoot + $sep
        Assert-SafeRawPath $script:DestRoot $zipPath
        Assert-SafeRawPath $script:DestRoot $rawRoot
        if (-not [IO.File]::Exists($zipPath)) { return $true }
        Write-Line "${Day}: unpacking $RawType.zip..."
        $zip = [IO.Compression.ZipFile]::OpenRead($zipPath)
        Assert-ZipCrc $zip
        foreach ($e in $zip.Entries) {
            if ($e.FullName.EndsWith('/')) { continue }
            if ($e.FullName.Contains('\') -or (($e.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) { throw "unsafe entry $($e.FullName)" }
            $dest = [IO.Path]::GetFullPath((Join-Path $dir ($e.FullName.Replace('/', $sep))))
            if (-not $dest.StartsWith($dirFull, $nameCompare)) { throw "unsafe entry name $($e.FullName)" }
            Assert-SafeRawPath $script:DestRoot $dest
            if ([IO.File]::Exists($dest)) {
                $es = $e.Open()
                $fs = $null
                try {
                    $fs = [IO.File]::OpenRead($dest)
                    if (-not (Compare-Stream $es $fs)) { throw "conflicting entry $($e.FullName)" }
                } finally {
                    $es.Dispose()
                    if ($fs) { $fs.Dispose() }
                }
                continue
            }
            $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
            [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $dest, $false)
        }
        return $true
    } catch {
        Write-Verbose "restore failed: $_"
        Write-Err "FAIL  could not unpack $Day/$RawType.zip"
        return $false
    } finally {
        if ($zip) { $zip.Dispose() }
    }
}

# Merge, test and replace the archive before removing the loose folder.
function Compress-Raw {
    param([string]$Day, [string]$RawType)
    $dir = Join-Path $script:DestRoot $Day
    $rawDir = Join-Path $dir $RawType
    $archive = Join-Path $dir "$RawType.zip"
    $tmp = Join-Path $dir ".$RawType.tmp.zip"
    try { Assert-SafeRawPath $script:DestRoot $rawDir }
    catch {
        Write-Err "FAIL  unsafe raw directory $rawDir"
        $script:Failed++
        return
    }
    if (-not [IO.Directory]::Exists($rawDir)) { return }
    if ([IO.Directory]::Exists((Join-Path $rawDir '.incoming'))) { return }
    if (-not (Restore-RawZip $Day $RawType)) { $script:Failed++; return }
    try { $files = @(Get-SafeRawFiles $rawDir) }
    catch {
        Write-Verbose "unsafe raw folder: $_"
        Write-Err "FAIL  cannot safely compress $Day/$RawType"
        $script:Failed++
        return
    }
    if ($files.Count -eq 0) { return }
    Write-Line "${Day}: compressing $RawType/ to $RawType.zip..."
    $createdTmp = $false
    try {
        $fs = New-Object IO.FileStream($tmp, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        $createdTmp = $true
        $zip = $null
        try {
            $zip = New-Object IO.Compression.ZipArchive($fs, [IO.Compression.ZipArchiveMode]::Create)
            foreach ($f in $files) {
                $rel = $f.Substring($rawDir.Length + 1).Replace($sep, '/')
                $null = [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f, "$RawType/$rel", [IO.Compression.CompressionLevel]::Optimal)
            }
        } finally {
            if ($zip) { $zip.Dispose() }
            $fs.Dispose()
        }

        # Test: reopen, check the entry count, and compare every entry with its source file.
        $zr = [IO.Compression.ZipFile]::OpenRead($tmp)
        try {
            if ($zr.Entries.Count -ne $files.Count) { throw 'entry count differs' }
            Assert-ZipCrc $zr
            foreach ($e in $zr.Entries) {
                $srcFile = Join-Path $dir ($e.FullName.Replace('/', $sep))
                $es = $e.Open()
                $ss = $null
                try {
                    $ss = New-Object IO.FileStream($srcFile, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
                    if (-not (Compare-Stream $es $ss)) { throw "entry $($e.FullName) differs" }
                } finally {
                    $es.Dispose()
                    if ($ss) { $ss.Dispose() }
                }
            }
        } finally {
            $zr.Dispose()
        }

        if ([IO.File]::Exists($archive)) { [IO.File]::Replace($tmp, $archive, [System.Management.Automation.Language.NullString]::Value) }
        else { [IO.File]::Move($tmp, $archive) }
        $zr = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            foreach ($e in $zr.Entries) {
                $f = Join-Path $dir ($e.FullName.Replace('/', $sep))
                if (-not (Remove-VerifiedRawFile $e $f)) {
                    Write-Err "FAIL  file changed during compression: $f (left as is)"
                    $script:Failed++
                }
            }
        } finally { $zr.Dispose() }
        $dirs = @([IO.Directory]::GetDirectories($rawDir, '*', [IO.SearchOption]::AllDirectories) | Sort-Object { $_.Length } -Descending)
        foreach ($subdir in $dirs) { Remove-EmptyDir $subdir }
        Remove-EmptyDir $rawDir
        $script:NefZipped++
    } catch {
        Write-Verbose "compress failed: $_"
        if ($createdTmp) { try { [IO.File]::Delete($tmp) } catch { Write-Verbose 'could not remove the temporary zip' } }
        Write-Err "WARN  could not compress $Day/$RawType (left as is)"
        $script:Failed++
    }
}

# Quote one argument for a Windows command line.
function ConvertTo-QuotedArg {
    param([string]$Text)
    $q = [regex]::Replace($Text, '(\\*)"', '$1$1\"')
    $q = [regex]::Replace($q, '(\\+)$', '$1$1')
    '"' + $q + '"'
}

function Get-DngCount {
    param([string]$Dir)
    $n = 0
    foreach ($f in [IO.Directory]::GetFiles($Dir)) {
        if ([IO.Path]::GetExtension($f).Equals('.dng', [StringComparison]::OrdinalIgnoreCase)) { $n++ }
    }
    $n
}

function Test-DngOutput {
    param([string]$Path)
    if (-not [IO.File]::Exists($Path)) { return $false }
    try {
        if ((New-Object IO.FileInfo $Path).Length -eq 0) { return $false }
    } catch { return $false }
    $validation = @(Invoke-ExifTool @('-validate', '-s3', $Path))
    if ($script:ExifExit -ne 0 -or $validation.Count -ne 1 -or
        ($validation[0] -ne 'OK' -and $validation[0] -notmatch '^\d+ Warnings? \(all minor\)$')) { return $false }
    $version = @(Invoke-ExifTool @('-s3', '-DNGVersion', $Path))
    return ($script:ExifExit -eq 0 -and $version.Count -eq 1 -and -not [string]::IsNullOrWhiteSpace($version[0]))
}

# Adobe DNG Converter is a GUI program, so '&' would not wait for it: start it, then poll.
function Invoke-DngConvert {
    param([string[]]$Files, [string]$OutDir, [long]$Start)
    $total = $Files.Count
    $head = $DngOpts + ' -d ' + (ConvertTo-QuotedArg $OutDir)
    $j = 0
    while ($j -lt $total) {
        $cmdLine = New-Object Text.StringBuilder $head
        $count = 0
        while (($j + $count) -lt $total -and $count -lt $DngBatch) {
            $quoted = ConvertTo-QuotedArg $Files[$j + $count]
            if ($count -gt 0 -and ($cmdLine.Length + 1 + $quoted.Length) -gt $DngCmdLimit) { break }
            $null = $cmdLine.Append(' ').Append($quoted)
            $count++
        }
        $startArgs = @{ FilePath = $DngConverter; ArgumentList = $cmdLine.ToString(); PassThru = $true; ErrorAction = 'Stop' }
        if ($onWindows) { $startArgs.WindowStyle = 'Hidden' }
        try {
            $proc = Start-Process @startArgs
        } catch {
            Write-Err "FAIL  could not start the DNG converter: $($_.Exception.Message)"
            return
        }
        $script:ConvProc = $proc
        $null = $proc.Handle     # keep the handle so ExitCode is available
        while (-not $proc.HasExited) {
            $made = Get-DngCount $OutDir
            Show-Status (Get-IntDiv ($made * 100) $total) "          converting... $made/$total  $(Get-Timing $Start $made $total)"
            Start-Sleep -Seconds 1
        }
        $proc.WaitForExit()
        $code = $proc.ExitCode
        $script:ConvProc = $null
        if ($code -ne 0) {
            Clear-Status
            Write-Err "WARN  the DNG converter exited with code $code"
        }
        $j += $count
    }
}

function Invoke-JpgStep {   # rename new JPGs to capture time and file them in JPG\
    param([string]$Day)
    $jd = Join-Path (Join-Path $script:DestRoot $Day) 'JPG'
    $inc = Join-Path $jd '.incoming'
    try { Assert-SafeRawPath $script:DestRoot $inc }
    catch {
        Write-Err "FAIL  unsafe incoming directory $inc"
        $script:Failed++
        return
    }
    $jpgs = @(Get-IncomingFiles $inc 'jpg')
    if ($jpgs.Count -eq 0) { Remove-EmptyDir $inc; return }

    Write-Line ''
    Write-Line "${Day}: renaming $($jpgs.Count) JPG(s) to capture time..."
    Invoke-Rename $inc $jpgs.Count 'jpg'

    $names = Get-FolderNames $jd
    foreach ($f in @(Get-IncomingFiles $inc 'jpg')) {
        if (Test-Duplicate $f $jd $names) {
            Write-Line "          duplicate of an existing photo, skipped: $([IO.Path]::GetFileName($f))"
            [IO.File]::Delete($f)
            $script:JpgDupes++
        } else {
            $null = Move-ToFinal $f $jd $names
        }
    }
    Remove-EmptyDir $inc
}

# Write copyright/photographer/keywords/caption/contact info to the DNGs listed in $RightsArgs (exiftool -@ argument-file lines).
function Write-DngRights {   # returns $true when exiftool succeeded (or had nothing to do)
    param([string]$Day, $RightsArgs, [int]$Count)
    if ($Count -le 0) { return $true }
    Write-Line "${Day}: writing copyright/photographer/keywords/caption/contact..."
    $common = @('-q', '-q', '-m', '-overwrite_original')
    if ($CopyrightOwner) { $common += @("-MWG:Creator=$CopyrightOwner", '-XMP-xmpRights:Marked=True') }
    if ($Photographer) { $common += "-MWG:Keywords+=photographer=$Photographer" }
    foreach ($kw in @($KeywordList)) { if ($kw) { $common += "-MWG:Keywords+=$kw" } }
    if ($Caption) { $common += "-MWG:Description=$Caption" }
    if ($ContactEmail) { $common += "-XMP-iptcCore:CreatorWorkEmail=$ContactEmail" }
    if ($ContactPhone) { $common += "-XMP-iptcCore:CreatorWorkTelephone=$ContactPhone" }
    if ($ContactWebsite) { $common += "-XMP-iptcCore:CreatorWorkURL=$ContactWebsite" }
    # -echo3 prints one line as each file is finished, for the status line.
    $common += @('-echo3', '.')
    $state = @{ N = 0 }
    Invoke-ExifTool $RightsArgs.ToArray() $common | ForEach-Object {
        $state.N++
        Show-Status (Get-IntDiv ($state.N * 100) $Count) "          writing metadata... $($state.N)/$Count"
    }
    $ok = ($script:ExifExit -eq 0)
    Clear-Status
    if (-not $ok) { Write-Err "FAIL  could not write copyright/photographer/keywords/caption/contact to $Day's DNGs (re-run to retry)" }
    return $ok
}

function Invoke-DngStep {   # rename imported DNGs to capture time, tag them, and file them in DNG\
    param([string]$Day)
    $dd = [IO.Path]::Combine($script:DestRoot, $Day, 'DNG')
    $inc = Join-Path $dd '.incoming'
    try { Assert-SafeRawPath $script:DestRoot $inc }
    catch {
        Write-Err "FAIL  unsafe incoming directory $inc"
        $script:Failed++
        return
    }
    $dngs = @(Get-IncomingFiles $inc 'dng')
    if ($dngs.Count -eq 0) { Remove-EmptyDir $inc; return }

    Write-Line ''
    Write-Line "${Day}: renaming $($dngs.Count) DNG file(s) to capture time..."
    Invoke-Rename $inc $dngs.Count 'dng'
    $dngs = @(Get-IncomingFiles $inc 'dng')        # sorted = capture order after renaming

    # Copyright, photographer, keywords, caption and contact info go in before filing, so a failure leaves the DNGs to retry.
    if (-not $SkipDng -and ($CopyrightOwner -or $Photographer -or $KeywordList -or $Caption -or $ContactEmail -or $ContactPhone -or $ContactWebsite)) {
        $dates = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([StringComparer]::Ordinal)
        $dateArgs = @('-q', '-q', '-m', '-f', '-ext', 'dng', '-d', '%Y%m%d', '-p', ('$FileName' + "`t" + '$DateTimeOriginal'), $inc)
        foreach ($line in @(Invoke-ExifTool $dateArgs)) {
            $p = ([string]$line).Split("`t")
            if ($p.Count -ge 2 -and $p[0]) { $dates[$p[0]] = $p[1] }
        }
        $rightsArgs = New-Object 'System.Collections.Generic.List[string]'
        foreach ($f in $dngs) {
            $dt = ''
            $base = [IO.Path]::GetFileName($f)
            if ($dates.ContainsKey($base)) { $dt = $dates[$base] }
            if (-not (Test-Ymd $dt)) { $dt = $Day }
            if ($rightsArgs.Count -gt 0) { $rightsArgs.Add('-execute') }
            if ($CopyrightOwner) {
                $rightsArgs.Add('-MWG:Copyright=' + $copySign + ' ' + $dt.Substring(0, 4) + ' ' + $CopyrightOwner)
            }
            $rightsArgs.Add($f)
        }
        if (-not (Write-DngRights $Day $rightsArgs $dngs.Count)) {
            $script:ConvFailed += $dngs.Count
            return
        }
    }

    $names = Get-FolderNames $dd
    foreach ($f in $dngs) {
        if (Test-Duplicate $f $dd $names) {
            Write-Line "          duplicate of an existing photo, skipped: $([IO.Path]::GetFileName($f))"
            [IO.File]::Delete($f)
            $script:Dupes++
        } else {
            $null = Move-ToFinal $f $dd $names
        }
    }
    Remove-EmptyDir $inc
}

function Invoke-DateStep {  # rename, drop duplicates, convert, write copyright, file
    param([string]$Day, [string]$RawType = 'NEF')
    $rawExt = $RawType.ToLowerInvariant()
    $nd = [IO.Path]::Combine($script:DestRoot, $Day, $RawType)
    $inc = Join-Path $nd '.incoming'
    $dd = [IO.Path]::Combine($script:DestRoot, $Day, 'DNG')
    $din = Join-Path $dd '.converting'
    $eventFile = Join-Path $inc '.event'
    try {
        Assert-SafeRawPath $script:DestRoot $inc
        if (-not $SkipDng) { Assert-SafeRawPath $script:DestRoot $din }
    } catch {
        Write-Err "FAIL  unsafe incoming directory for $Day/$RawType"
        $script:Failed++
        return
    }
    $rawFiles = @(Get-IncomingFiles $inc $rawExt)
    if ($rawFiles.Count -eq 0) {
        Remove-FileQuiet $eventFile; Remove-EmptyDir $inc
        return
    }

    if (-not (Restore-RawZip $Day $RawType)) { $script:Failed++; return }

    $ev = $script:EventSlug
    if ([IO.File]::Exists($eventFile)) {
        $first = @([IO.File]::ReadAllLines($eventFile))
        if ($first.Count -gt 0 -and $first[0].Trim()) { $ev = $first[0].Trim() }
    }

    Write-Line ''
    Write-Line "${Day}: renaming $($rawFiles.Count) $RawType file(s) to capture time..."
    Invoke-Rename $inc $rawFiles.Count $(if ($RawType -eq 'NEF') { '' } else { $rawExt })

    # Drop any raw file that is byte-identical to one already imported.
    $names = Get-FolderNames $nd
    $accepted = New-Object 'System.Collections.Generic.List[string]'
    foreach ($f in @(Get-IncomingFiles $inc $rawExt)) {
        if (Test-Duplicate $f $nd $names $accepted.ToArray()) {
            Write-Line "          duplicate of an existing photo, skipped: $([IO.Path]::GetFileName($f))"
            [IO.File]::Delete($f)
            $script:Dupes++
        } else {
            $accepted.Add($f)
        }
    }
    $rawFiles = @(Get-IncomingFiles $inc $rawExt)        # sorted = capture order after renaming
    if ($rawFiles.Count -eq 0) {
        Remove-FileQuiet $eventFile; Remove-EmptyDir $inc
        return
    }

    if ($SkipDng) {
        foreach ($f in $rawFiles) { $null = Move-ToFinal $f $nd $names }
    } else {
        Write-Line "${Day}: converting $($rawFiles.Count) $RawType file(s) to DNG ($ev)..."
        try { $null = [IO.Directory]::CreateDirectory($din) } catch { Stop-Import "cannot create $din" }
        $toConvert = New-Object 'System.Collections.Generic.List[string]'
        foreach ($f in $rawFiles) {
            $stem = [IO.Path]::GetFileNameWithoutExtension($f)
            $existingDng = ''
            foreach ($c in @((Join-Path $din "$stem.dng"), (Join-Path $din "$stem.DNG"))) {
                if ([IO.File]::Exists($c)) { $existingDng = $c; break }
            }
            if ($existingDng) {
                if (Test-DngOutput $existingDng) { continue }
                Write-Err "WARN  removing incomplete DNG: $existingDng"
                try { [IO.File]::Delete($existingDng) } catch { Write-Err "FAIL  could not remove incomplete DNG: $existingDng" }
            }
            $toConvert.Add($f)
        }
        $t0 = Get-ElapsedSec
        if ($toConvert.Count -gt 0) { Invoke-DngConvert $toConvert.ToArray() $din $t0 }
        Clear-Status
        if ($toConvert.Count -gt 0) { Write-Line "          converted in $(Format-Hms ((Get-ElapsedSec) - $t0))" }

        $validDngs = New-Object 'System.Collections.Generic.HashSet[string]' $nameComparer
        foreach ($f in $rawFiles) {
            $stem = [IO.Path]::GetFileNameWithoutExtension($f)
            foreach ($c in @((Join-Path $din "$stem.dng"), (Join-Path $din "$stem.DNG"))) {
                if (-not [IO.File]::Exists($c)) { continue }
                if (Test-DngOutput $c) {
                    $null = $validDngs.Add($c)
                } else {
                    Write-Err "WARN  removing incomplete DNG: $c"
                    try { [IO.File]::Delete($c) } catch { Write-Err "FAIL  could not remove incomplete DNG: $c" }
                }
                break
            }
        }

        $dates = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([StringComparer]::Ordinal)
        $dateArgs = @('-q', '-q', '-m', '-f', '-ext', $rawExt, '-d', '%Y%m%d', '-p', ('$FileName' + "`t" + '$DateTimeOriginal'), $inc)
        foreach ($line in @(Invoke-ExifTool $dateArgs)) {
            $p = ([string]$line).Split("`t")
            if ($p.Count -ge 2 -and $p[0]) { $dates[$p[0]] = $p[1] }
        }

        # Copyright, photographer, keywords, caption and contact info go in before filing, so a failure leaves the raw files to retry.
        $rightsOk = $true
        if ($CopyrightOwner -or $Photographer -or $KeywordList -or $Caption -or $ContactEmail -or $ContactPhone -or $ContactWebsite) {
            $rightsArgs = New-Object 'System.Collections.Generic.List[string]'
            $rightsCount = 0
            foreach ($f in $rawFiles) {
                $base = [IO.Path]::GetFileName($f)
                $stem = [IO.Path]::GetFileNameWithoutExtension($f)
                foreach ($c in @((Join-Path $din "$stem.dng"), (Join-Path $din "$stem.DNG"))) {
                    if (-not $validDngs.Contains($c)) { continue }
                    $dt = ''
                    if ($dates.ContainsKey($base)) { $dt = $dates[$base] }
                    if (-not (Test-Ymd $dt)) { $dt = $Day }
                    if ($rightsArgs.Count -gt 0) { $rightsArgs.Add('-execute') }
                    if ($CopyrightOwner) {
                        $rightsArgs.Add('-MWG:Copyright=' + $copySign + ' ' + $dt.Substring(0, 4) + ' ' + $CopyrightOwner)
                    }
                    $rightsArgs.Add($c)
                    $rightsCount++
                    break   # on a case-insensitive disk .dng and .DNG are the same file
                }
            }
            if (-not (Write-DngRights $Day $rightsArgs $rightsCount)) { $rightsOk = $false }
        }

        $curPrefix = ''
        $serial = 0
        foreach ($f in $rawFiles) {
            if (-not $rightsOk) { $script:ConvFailed++; continue }
            $base = [IO.Path]::GetFileName($f)
            $stem = [IO.Path]::GetFileNameWithoutExtension($f)
            $dng = ''
            foreach ($c in @((Join-Path $din "$stem.dng"), (Join-Path $din "$stem.DNG"))) {
                if ($validDngs.Contains($c)) { $dng = $c }
            }
            if (-not $dng) {
                Write-Err "FAIL  DNG conversion: $Day/$RawType/.incoming/$base (re-run to retry)"
                $script:ConvFailed++
                continue
            }
            $dt = ''
            if ($dates.ContainsKey($base)) { $dt = $dates[$base] }
            if (-not (Test-Ymd $dt)) { $dt = $Day }
            $prefix = "$dt-$ev"
            # Continue from the highest number already there (e.g. an earlier card).
            if ($prefix -ne $curPrefix) { $curPrefix = $prefix; $serial = Get-NextSerial $dd $prefix }
            $out = Join-Path $dd ($prefix + '-' + $serial.ToString('00000', $inv) + '.dng')
            while (Test-PathExists $out) {
                $serial++
                $out = Join-Path $dd ($prefix + '-' + $serial.ToString('00000', $inv) + '.dng')
            }
            if (-not (Move-ToFinal $f $nd $names)) { $script:ConvFailed++; continue }
            $filedNef = $script:LastFiledTarget
            $moved = $false
            try { [IO.File]::Move($dng, $out); $moved = $true } catch { Write-Verbose "move failed: $_" }
            if ($moved -and [IO.File]::Exists($out) -and -not [IO.File]::Exists($dng)) {
                $serial++
                $script:Converted++
            } else {
                Write-Err "FAIL  could not file $dng"
                $script:ConvFailed++
                if (Restore-FiledPhoto $filedNef $f) {
                    $null = $names.Remove([IO.Path]::GetFileName($filedNef))
                } else {
                    $script:Failed++
                }
            }
        }
        if (@(Get-IncomingFiles $inc $rawExt).Count -eq 0) { Remove-Tree $din }
    }
    $rawFiles = @(Get-IncomingFiles $inc $rawExt)
    if ($rawFiles.Count -eq 0) { Remove-FileQuiet $eventFile; Remove-EmptyDir $inc }
}

function Invoke-EjectCard {   # returns $true when the card is gone
    if ($onWindows -and $Source -match '^[A-Za-z]:\\?$') {
        try {
            $item = (New-Object -ComObject Shell.Application).Namespace(17).ParseName($Source.Substring(0, 2))
            if ($item) {
                $item.InvokeVerb('Eject')
                for ($i = 0; $i -lt 10; $i++) {
                    Start-Sleep -Milliseconds 500
                    $ready = $true
                    try { $ready = (New-Object IO.DriveInfo $Source.Substring(0, 2)).IsReady } catch { $ready = $false }
                    if (-not $ready -or -not [IO.Directory]::Exists($Source)) { return $true }
                }
            }
        } catch {
            Write-Verbose "eject failed: $_"
        }
        Write-Line "Could not eject $Source - eject it in File Explorer before switching cards. Processing continues."
    } else {
        Write-Line "Could not eject $Source (it is not a drive root) - eject it in File Explorer before switching cards. Processing continues."
    }
    return $false
}

# ---------- main --------------------------------------------------------------
$oldConsoleEncoding = $null
try {
    try {
        $oldConsoleEncoding = [Console]::OutputEncoding
        [Console]::OutputEncoding = $utf8NoBom     # exiftool output and the (c) sign
    } catch { $oldConsoleEncoding = $null }

    # ---------- validate ----------
    if (-not $EventName) { Stop-Import 'an event name is required (-EventName).' }
    $EventSlug = ([regex]::Replace($EventName.ToLowerInvariant(), '[^a-z0-9]+', '-')).Trim('-')
    if (-not $EventSlug) { Stop-Import "event name '$EventName' has no usable letters or digits." }
    if ($Date -and -not (Test-Ymd $Date)) { Stop-Import "-Date must be YYYYMMDD, got '$Date'." }
    if ($WaitForCard -and -not $Eject) { Stop-Import '-WaitForCard requires -Eject.' }

    if (-not $Destination) { Stop-Import 'a destination root is required (-Destination or PHOTO_IMPORT_DEST).' }
    if (-not (Test-Path -LiteralPath $Destination -PathType Container)) { Stop-Import "destination '$Destination' not found." }
    $DestRoot = Get-CleanPath (Resolve-Path -LiteralPath $Destination).ProviderPath    # the DNG converter needs absolute paths
    if (-not $DryRun) {
        $probe = Join-Path $DestRoot ('.photo-import-write-test-' + [guid]::NewGuid().ToString('N'))
        try { [IO.File]::WriteAllText($probe, ''); [IO.File]::Delete($probe) } catch { Stop-Import "destination '$DestRoot' is not writable." }
    }

    if (-not (Get-Command exiftool -ErrorAction SilentlyContinue)) {
        Stop-Import "exiftool not found. Install it with: winget install OliverBetz.ExifTool"
    }
    if (-not (Test-Path -LiteralPath $RenameScript -PathType Leaf)) {
        Stop-Import "phototools_rename_raw.ps1 not found next to this script ($PSScriptRoot)."
    }
    if (-not $SkipDng -and -not $DryRun -and -not (Test-Path -LiteralPath $DngConverter -PathType Leaf)) {
        Stop-Import ("Adobe DNG Converter not found at:`n  $DngConverter`n" +
            "Install it from Adobe, set DNG_CONVERTER to its path, or use -SkipDng to skip DNG conversion.")
    }

    # The card: the drive with a DCIM folder at its root (other than the destination).
    $autoSource = -not $Source
    if ($autoSource) {
        $found = 0
        foreach ($drv in [IO.DriveInfo]::GetDrives()) {
            try {
                if (-not $drv.IsReady) { continue }
                $root = $drv.RootDirectory.FullName
                if (-not [IO.Directory]::Exists((Join-Path $root 'DCIM'))) { continue }
                $destDrive = [IO.Path]::GetPathRoot($DestRoot)
                if ((Get-CleanPath $root).Equals((Get-CleanPath $destDrive), $nameCompare)) { continue }
                $Source = $root; $found++
            } catch { continue }
        }
        if ($found -eq 0) { Stop-Import 'no SD card found (no drive has a DCIM folder). Use -Source to name one.' }
        if ($found -gt 1) { Stop-Import 'more than one drive has a DCIM folder - name the card with -Source.' }
    }
    if ($Source -match '^[A-Za-z]:$') { $Source += '\' }
    if (-not (Test-Path -LiteralPath $Source -PathType Container)) { Stop-Import "source '$Source' not found." }
    $Source = Get-CleanPath (Resolve-Path -LiteralPath $Source).ProviderPath

    # Ignore other cards that were already present when an explicit drive was selected.
    $scanDrives = $autoSource -or ($onWindows -and $Source -match '^[A-Za-z]:\\?$')
    $otherCards = New-Object 'System.Collections.Generic.HashSet[string]' $nameComparer
    if ($scanDrives) {
        foreach ($drv in [IO.DriveInfo]::GetDrives()) {
            try {
                if (-not $drv.IsReady) { continue }
                $root = Get-CleanPath $drv.RootDirectory.FullName
                if (-not [IO.Directory]::Exists((Join-Path $root 'DCIM'))) { continue }
                if (-not $root.Equals($Source, $nameCompare)) { $null = $otherCards.Add($root) }
            } catch { continue }
        }
    }

    $Manifest = Join-Path $DestRoot '.photo-import-manifest.tsv'
    if (-not [IO.File]::Exists($Manifest) -and -not $DryRun) { [IO.File]::WriteAllText($Manifest, '', $utf8NoBom) }
    $ManifestSet = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    if ([IO.File]::Exists($Manifest)) {
        foreach ($m in [IO.File]::ReadAllLines($Manifest, $utf8NoBom)) { $null = $ManifestSet.Add($m.TrimEnd("`r")) }
    }

    Write-Line "Event:   $EventSlug"
    Write-Line "Card:    $Source"
    Write-Line "Dest:    $DestRoot"
    if (-not $SkipDng) {
        if ($CopyrightOwner) {
            Write-Line "Rights:  $copySign <capture year> $CopyrightOwner"
        } else {
            Write-Line 'Rights:  none (set -CopyrightOwner or PHOTO_COPYRIGHT_OWNER to add a copyright)'
        }
        if ($Photographer) { Write-Line "Keyword: photographer=$Photographer" }
        if ($KeywordList) { Write-Line ('Keywords: ' + ($KeywordList -join ', ')) }
        if ($Caption) { Write-Line "Caption: $Caption" }
        if ($ContactEmail) { Write-Line "Contact: email $ContactEmail" }
        if ($ContactPhone) { Write-Line "Contact: phone $ContactPhone" }
        if ($ContactWebsite) { Write-Line "Contact: website $ContactWebsite" }
    }
    Write-Line ''

    $followup = $false
    while ($true) {
    # ---------- 1. plan: what is new on the card, and which date is it? ----------
    $scan = $Source
    if ([IO.Directory]::Exists((Join-Path $Source 'DCIM'))) { $scan = Join-Path $Source 'DCIM' }
    $files = @(Get-ScanFiles $scan)

    # Capture time for every file: one exiftool pass per chunk: path, YYYYMMDDHHMMSS, subsec.
    $exif = New-Object 'System.Collections.Generic.Dictionary[string,string[]]' $nameComparer
    if ($files.Count -gt 0) {
        Write-Line "Reading capture dates from $($files.Count) file(s)..."
        $chunkSize = 200
        $timeArgs = @('-q', '-q', '-m', '-f', '-fast2', '-d', '%Y%m%d%H%M%S',
                      '-p', ('$Directory/$FileName' + "`t" + '$DateTimeOriginal' + "`t" + '$SubSecTimeOriginal'))
        for ($i = 0; $i -lt $files.Count; $i += $chunkSize) {
            Show-Status (Get-IntDiv ($i * 100) $files.Count) "Reading capture dates... $i/$($files.Count)"
            $last = [Math]::Min($i + $chunkSize, $files.Count) - 1
            foreach ($line in @(Invoke-ExifTool ($timeArgs + $files[$i..$last]))) {
                $p = ([string]$line).Split("`t")
                if ($p.Count -lt 2 -or -not $p[0]) { continue }
                $exif[[IO.Path]::GetFullPath($p[0])] = @($p[1], $(if ($p.Count -gt 2) { $p[2] } else { '-' }))
            }
        }
        Clear-Status
    }

    $todo = New-Object 'System.Collections.Generic.List[object]'
    $totalBytes = [long]0
    $compressBytes = [long]0
    $rawBytes = [long]0
    $already = 0
    $datesSeen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $k = 0
    foreach ($f in $files) {
        $k++
        Show-Status (Get-IntDiv ($k * 100) $files.Count) "Checking against the manifest... $k/$($files.Count)"
        $fi = New-Object IO.FileInfo $f
        $name = $fi.Name
        $size = [long]$fi.Length
        $mtime = ([DateTimeOffset]$fi.LastWriteTimeUtc).ToUnixTimeSeconds()
        $dto = '-'; $sub = ''
        if ($exif.ContainsKey($f)) { $dto = $exif[$f][0]; $sub = $exif[$f][1] }
        $sub = $sub -replace '[^0-9]', ''
        # Identity of a file: name + size + EXIF capture time. (Card timestamps
        # can shift an hour with daylight saving, so they're only a fallback.)
        if ($dto -match '^[12][0-9]{13}$') {
            $key = "$name`t$size`t$dto$sub"
        } else {
            $key = "$name`t$size`t$mtime"
        }
        if ((-not $Force -or $followup) -and $ManifestSet.Contains($key)) { $already++; continue }

        if ($Date) {
            $d = $Date
        } else {
            $d = if ($dto.Length -ge 8) { $dto.Substring(0, 8) } else { '' }
            if (-not (Test-Ymd $d)) { $d = $fi.LastWriteTime.ToString('yyyyMMdd', $inv) }
        }
        $ext = Get-ExtOf $f
        $todo.Add([pscustomobject]@{ Path = $f; Name = $name; Key = $key; Date = $d; Size = $size; Ext = $ext })
        $totalBytes += $size
        if ($ext -in $RawExtensions) { $compressBytes += $size }
        if ($ext -in $ConvertTypes) { $rawBytes += $size }
    }
    Clear-Status

    # Camera raw files (NEFs, CR2s, ...), DNGs, and JPGs left in .incoming by an interrupted run are finished too.
    $leftover = 0
    $dateDirs = @([IO.Directory]::GetDirectories($DestRoot) | Where-Object { Test-Ymd ([IO.Path]::GetFileName($_)) })
    [Array]::Sort($dateDirs, [StringComparer]::Ordinal)
    foreach ($t in @($ConvertTypes + @('DNG', 'JPG'))) {
        foreach ($dayDir in $dateDirs) {
            $incDir = [IO.Path]::Combine($dayDir, $t, '.incoming')
            try { Assert-SafeRawPath $script:DestRoot $incDir }
            catch { Stop-Import "unsafe incoming directory: $incDir" }
            if (-not [IO.Directory]::Exists($incDir)) { continue }
            $n = @(Get-IncomingFiles $incDir $t).Count
            if ($n -eq 0) { continue }
            $d = [IO.Path]::GetFileName($dayDir)
            $leftover += $n
            Write-Line "Resume:  $n $t(s) in $d/$t/.incoming from an earlier run"
            $null = $datesSeen.Add($d)
        }
    }

    Write-Line "New:     $($todo.Count) file(s), $(Get-IntDiv $totalBytes 1048576) MB   (already imported: $already)"
    foreach ($item in $todo) { $null = $datesSeen.Add($item.Date) }
    $dates = @($datesSeen)
    [Array]::Sort($dates, [StringComparer]::Ordinal)
    if ($dates.Count -gt 0) { Write-Line "Dates:   $($dates -join ' ')" }
    Write-Line ''

    if ($todo.Count -eq 0 -and $leftover -eq 0) {
        Write-Line 'Nothing new to import.'
        if (-not $Eject -or $DryRun -or $followup) {
            if ($Eject -and -not $DryRun -and $followup) {
                if (Invoke-EjectCard) { Write-Line "Ejected $Source" }
            }
            $script:Finished = $true
            exit 0
        }
    }

    # Free-space check: the copies, plus about as much again for the DNGs, plus 1%.
    # Skipped for network (UNC) destinations, where free space cannot be read this way.
    $needKb = 0; $availKb = 0
    if (-not $DestRoot.StartsWith('\\')) {
        try {
            $availKb = Get-IntDiv ((New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($DestRoot))).AvailableFreeSpace) 1024
            $needBytes = $totalBytes
            if (-not $SkipDng) { $needBytes += $rawBytes }
            if (-not $SkipDng -and $CompressNef) { $needBytes += $compressBytes }
            $needKb = (Get-IntDiv $needBytes 1024) + (Get-IntDiv $needBytes 102400)
        } catch {
            Write-Verbose "free space unknown: $_"
            $needKb = 0; $availKb = 0
        }
        if ($needKb -gt $availKb) {
            Stop-Import "not enough space on ${DestRoot}: need $(Get-IntDiv $needKb 1024) MB, have $(Get-IntDiv $availKb 1024) MB."
        }
    }

    if ($DryRun) {
        foreach ($item in $todo) {
            Write-Line "WOULD COPY  $($item.Path) -> $($item.Date)/$($item.Ext)/"
        }
        foreach ($day in $dates) {
            if (-not [IO.Directory]::Exists([IO.Path]::Combine($DestRoot, $day, 'prod'))) { Write-Line "WOULD CREATE  $day/prod/" }
        }
        Write-Line ''
        Write-Line "Dry run complete - nothing was changed. $ConvertNames, DNGs, and JPGs would then be renamed to capture time"
        if (-not $SkipDng) { Write-Line "and the $ConvertNames converted to <date>/DNG/<YYYYMMDD>-$EventSlug-<nnnnn>.dng" }
        if (-not $SkipDng -and $CompressNef) { Write-Line "and recognized raw folders zipped by type (except DNG)" }
        $script:Finished = $true
        exit 0
    }

    foreach ($day in $dates) {
        try { Assert-SafeRawPath $script:DestRoot (Join-Path $script:DestRoot $day) }
        catch { Stop-Import "unsafe date directory: $day" }
    }

    $eventDays = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    foreach ($item in $todo) {
        if ($item.Ext -notin $ConvertTypes -or -not $eventDays.Add("$($item.Date)/$($item.Ext)")) { continue }
        foreach ($rawType in @($item.Ext)) {
        $inc = Join-Path (Join-Path (Join-Path $DestRoot $item.Date) $rawType) '.incoming'
        try { Assert-SafeRawPath $script:DestRoot $inc }
        catch { Stop-Import "unsafe incoming directory: $inc" }
        $eventFile = Join-Path $inc '.event'
        if (-not [IO.File]::Exists($eventFile)) { continue }
        try { $pendingEvent = [IO.File]::ReadAllText($eventFile).Trim() }
        catch { Stop-Import "cannot read pending event file '$eventFile'." }
        if ($pendingEvent -and -not $pendingEvent.Equals($EventSlug, [StringComparison]::Ordinal)) {
            Stop-Import "$rawType files for $($item.Date) are still waiting for event '$pendingEvent'; finish that import before staging event '$EventSlug'."
        }
        }
    }

    # Restore before copying even when compression is disabled, so direct-copy
    # types and converted types both see previously archived names and bytes.
    $restoreResults = @{}
    foreach ($item in $todo) {
        if ($item.Ext -notin $RawExtensions) { continue }
        $restoreKey = "$($item.Date)/$($item.Ext)"
        if (-not $restoreResults.ContainsKey($restoreKey)) {
            $restoreResults[$restoreKey] = Restore-RawZip $item.Date $item.Ext
            if (-not $restoreResults[$restoreKey]) { $script:Failed++ }
        }
    }

    # ---------- 2. copy + verify ----------
    $copied = 0; $rawNew = 0
    $doneBytes = [long]0
    $t0 = Get-ElapsedSec
    $i = 0
    foreach ($item in $todo) {
        $i++
        $f = $item.Path; $name = $item.Name; $d = $item.Date; $ext = $item.Ext
        if ($ext -in $RawExtensions -and -not $restoreResults["$d/$ext"]) { continue }
        $p = 100
        if ($totalBytes -gt 0) { $p = Get-IntDiv ($doneBytes * 100) $totalBytes }
        Show-Status $p "Copying $i/$($todo.Count) ($p%)  $(Format-SizeH $doneBytes) of $(Format-SizeH $totalBytes)  $(Get-Timing $t0 $doneBytes $totalBytes)  $name"
        $doneBytes += $item.Size
        $dayDir = Join-Path $DestRoot $d
        if ($ext -in @($ConvertTypes + @('DNG', 'JPG'))) {
            $dir = [IO.Path]::Combine($dayDir, $ext, '.incoming')   # new raw files/DNGs/JPGs wait until renamed (+ converted)
        } else {
            $dir = Join-Path $dayDir $ext
        }
        if ($ext -in $RawExtensions -or $ext -in @('DNG', 'JPG')) {
            try { Assert-SafeRawPath $script:DestRoot $dir }
            catch {
                Write-Err "FAIL  unsafe raw directory $dir"
                $script:Failed++
                continue
            }
        }
        try { $null = [IO.Directory]::CreateDirectory($dir) } catch { Stop-Import "cannot create $dir" }
        # Remember the event for raw files, in case the run is interrupted and resumed.
        $eventFile = Join-Path $dir '.event'
        if ($ext -in $ConvertTypes) {
            if ([IO.File]::Exists($eventFile)) {
                try { $pendingEvents = @([IO.File]::ReadAllLines($eventFile)) }
                catch { Stop-Import "cannot read pending event from $eventFile" }
                if ($pendingEvents.Count -gt 0) {
                    $pendingEvent = $pendingEvents[0].Trim()
                    if ($pendingEvent -and $pendingEvent -ne $EventSlug) {
                        Stop-Import "finish pending event '$pendingEvent' for $d before importing '$EventSlug'."
                    }
                }
            } else {
                [IO.File]::WriteAllText($eventFile, $EventSlug + "`n", $utf8NoBom)
            }
        }

        if ($ext -in $RawExtensions -and $ext -notin $ConvertTypes) {
            $duplicate = $false
            $unsafe = $false
            foreach ($existing in [IO.Directory]::GetFiles($dir)) {
                if (-not [IO.Path]::GetExtension($existing).Equals(".$ext", [StringComparison]::OrdinalIgnoreCase)) { continue }
                try { Assert-SafeRawPath $script:DestRoot $existing }
                catch { $unsafe = $true; break }
                if (Compare-FileBytes $f $existing) { $duplicate = $true; break }
            }
            if ($unsafe) {
                Write-Err "FAIL  unsafe raw file in $dir"
                $script:Failed++
                continue
            }
            if ($duplicate) {
                Add-ManifestKey $item.Key
                $already++
                continue
            }
        }

        # Free target name (camera counters roll over: DSC_0001 can repeat).
        # An identical file already there means it's a duplicate - don't copy it.
        $stem = [IO.Path]::GetFileNameWithoutExtension($name)
        $sfx = [IO.Path]::GetExtension($name)
        $target = Join-Path $dir $name
        $n = 0; $ok = 0
        while (Test-PathExists $target) {
            if ($ext -in $RawExtensions) {
                try { Assert-SafeRawPath $script:DestRoot $target }
                catch { $ok = -1; break }
            }
            if (Compare-FileBytes $f $target) { $ok = 2; break }
            $n++
            $target = Join-Path $dir "${stem}_$n$sfx"
        }
        if ($ok -eq -1) {
            Write-Err "FAIL  unsafe raw target $target"
            $script:Failed++
            continue
        }
        if ($ok -eq 2) {
            Add-ManifestKey $item.Key
            $already++
            continue
        }

        try {
            [IO.File]::Copy($f, $target, $false)
            $src = New-Object IO.FileInfo $f
            try {
                [IO.File]::SetLastWriteTimeUtc($target, $src.LastWriteTimeUtc)
                [IO.File]::SetCreationTimeUtc($target, $src.CreationTimeUtc)
            } catch { Write-Verbose "could not set times on ${target}: $_" }
            if ($VerifyBytes) {
                if (Compare-FileBytes $f $target) { $ok = 1 }
            } elseif ((New-Object IO.FileInfo $target).Length -eq $item.Size) {
                $ok = 1
            }
        } catch {
            Write-Verbose "copy failed: $_"
        }
        if ($ok -eq 1) {
            Add-ManifestKey $item.Key
            $copied++
            if ($ext -in $ConvertTypes) { $rawNew++ }
        } else {
            try { [IO.File]::Delete($target) } catch { Write-Verbose "could not remove ${target}" }
            Clear-Status
            Write-Err "FAIL  copy $f"
            $script:Failed++
        }
    }
    Clear-Status
    Write-Line "Copied $copied file(s) ($rawNew raw) in $(Format-Hms ((Get-ElapsedSec) - $t0)), $($script:Failed) failed."

    $checkCard = $false
    if ($Eject -and $script:Failed -eq 0) {
        $destinationDrive = Get-CleanPath ([IO.Path]::GetPathRoot($DestRoot))
        if ($onWindows -and $Source.Equals($destinationDrive, $nameCompare)) {
            Write-Line "Not ejecting $Source because the import destination is on the same drive. Processing continues."
        } else {
            $checkCard = $true
            if (Invoke-EjectCard) { Write-Line "Ejected $Source. You can switch cards while processing continues." }
        }
    }

    # Every date folder gets an empty prod\ next to the raw and DNG folders; existing prod\ is left alone.
    foreach ($day in $dates) {
        $dayDir = Join-Path $DestRoot $day
        if (-not [IO.Directory]::Exists($dayDir)) { continue }
        $prod = Join-Path $dayDir 'prod'
        if ([IO.Directory]::Exists($prod)) { continue }
        try {
            $null = [IO.Directory]::CreateDirectory($prod)
            Write-Line "Created  $day/prod/"
        } catch {
            Write-Err "FAIL  could not create $prod"
            $script:Failed++
        }
    }

    # ---------- 3 + 4 + 5. per date folder: rename, drop duplicates, convert, file, compress ----------
    foreach ($day in $dates) {
        Invoke-JpgStep $day
        Invoke-DngStep $day
        foreach ($rawType in $ConvertTypes) { Invoke-DateStep $day $rawType }
        if ($CompressNef -and -not $SkipDng) {
            foreach ($rawType in $RawExtensions) {
                if ($restoreResults.ContainsKey("$day/$rawType") -and -not $restoreResults["$day/$rawType"]) { continue }
                Compress-Raw $day $rawType
            }
        }
    }
    Write-Line ''
    if (-not $SkipDng) { Write-Line "Converted $($script:Converted) raw file(s) to DNG, $($script:ConvFailed) failed." }
    if ($script:NefZipped -gt 0) { Write-Line "Compressed $($script:NefZipped) raw folder(s) to type-specific archives." }
    if ($script:Dupes -gt 0) { Write-Line "Dropped $($script:Dupes) duplicate raw file(s)." }
    if ($script:JpgDupes -gt 0) { Write-Line "Dropped $($script:JpgDupes) duplicate JPG(s)." }

    # ---------- wrap up ----------
    Write-Line ''
    Write-Line "Done in $(Format-Hms (Get-ElapsedSec))."
    foreach ($day in $dates) {
        $dayDir = Join-Path $DestRoot $day
        if (-not [IO.Directory]::Exists($dayDir)) { continue }
        $line = ''
        $subs = @([IO.Directory]::GetDirectories($dayDir) | Where-Object { -not [IO.Path]::GetFileName($_).StartsWith('.') })
        [Array]::Sort($subs, [StringComparer]::OrdinalIgnoreCase)
        foreach ($sub in $subs) {
            $c = 0
            foreach ($sf in [IO.Directory]::GetFiles($sub)) {
                if (-not [IO.Path]::GetFileName($sf).StartsWith('.')) { $c++ }
            }
            $line += "  $([IO.Path]::GetFileName($sub))/ $c"
        }
        Write-Line "  ${day}:$line"
    }

    if ($script:Failed -gt 0 -or $script:ConvFailed -gt 0) {
        Write-Line ''
        Write-Line 'Some files had problems (see FAIL lines above).'
        $script:Finished = $true
        exit 2
    }

    if (-not $checkCard) { $script:Finished = $true; exit 0 }
    if ($WaitForCard) {
        if ([Console]::IsInputRedirected) {
            Write-Line 'Insert another card and press Enter to check, or enter q to finish:'
            $reply = [Console]::In.ReadLine()
        } else {
            $reply = Read-Host 'Insert another card and press Enter to check, or enter q to finish'
        }
        if ($null -eq $reply -or $reply -eq 'q') { $script:Finished = $true; exit 0 }
    }
    $nextSource = $null
    if ($scanDrives) {
        $candidates = @(
            foreach ($drv in [IO.DriveInfo]::GetDrives()) {
                try {
                    if (-not $drv.IsReady) { continue }
                    $root = $drv.RootDirectory.FullName
                    if (-not [IO.Directory]::Exists((Join-Path $root 'DCIM'))) { continue }
                    if ((Get-CleanPath $root).Equals((Get-CleanPath ([IO.Path]::GetPathRoot($DestRoot))), $nameCompare)) { continue }
                    if ($otherCards.Contains((Get-CleanPath $root))) { continue }
                    $root
                } catch { continue }
            }
        )
        if ($candidates.Count -gt 1) {
            Write-Line 'More than one card found - use -Source to select one.'
            $script:Finished = $true; exit 0
        }
        if ($candidates.Count -eq 1) { $nextSource = $candidates[0] }
    } elseif ([IO.Directory]::Exists($Source)) {
        $nextSource = $Source
    }
    if (-not $nextSource) {
        Write-Line 'No replacement card found.'
        $script:Finished = $true; exit 0
    }
    $Source = Get-CleanPath (Resolve-Path -LiteralPath $nextSource).ProviderPath
    $followup = $true
    Write-Line "Checking replacement card: $Source"
    }
} finally {
    if (-not $script:Finished) {
        # Ctrl-C or an unexpected error: stop the converter (it ignores Ctrl-C itself).
        try { if ($script:ConvProc -and -not $script:ConvProc.HasExited) { try { $script:ConvProc.Kill($true) } catch { $script:ConvProc.Kill() } } } catch { Write-Verbose 'converter already gone' }
        Write-Line ''
        Write-Err 'Interrupted - re-run the same command to finish.'
        try { $host.SetShouldExit(130) } catch { Write-Verbose 'could not set interrupted exit code' }
    }
    if ($oldConsoleEncoding) { try { [Console]::OutputEncoding = $oldConsoleEncoding } catch { Write-Verbose 'could not restore console encoding' } }
}
