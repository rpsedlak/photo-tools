<#
.SYNOPSIS
Rename raw photo files by the EXIF capture time (NEF by default).

.DESCRIPTION
phototools_rename_raw.ps1 (Windows PowerShell version of phototools_rename_raw.sh) renames raw photo
files to YYYYMMDDHHMMSS<subseconds>.NEF using the capture time stored in EXIF.
With -Extension, other types (e.g. the JPG of a RAW+JPEG shot) are renamed the
same way, so a NEF and its JPG end up with the same name.

    20261017201845.NEF   <- 2026-10-17 20:18:45 (no subseconds available)
    2026101720184537.NEF <- 2026-10-17 20:18:45.37

Uses DateTimeOriginal + SubSecTimeOriginal. If two shots land on the exact same
subsecond (rare, but possible in fast bursts), a suffix _1, _2, ... is added.
Matching Lightroom/Photoshop .xmp sidecars are renamed alongside.

Requires exiftool:  winget install OliverBetz.ExifTool   (or run tools\phototools_prereqs.ps1)

Works with Windows PowerShell 5.1 and PowerShell 7+.

.PARAMETER Directory
The folder holding the files to rename.

.PARAMETER DryRun
Show what would be renamed, change nothing.

.PARAMETER Recurse
Recurse into subdirectories.

.PARAMETER Extension
Rename files with this extension instead of NEF, e.g. -Extension jpg, crw, cr2, cr3, raf, rw2, orf, nrw, sr2, srf, arw, 3fr, dcr, dcs, drf, erf, fff, iiq, kdc, mef, mos, mrw, pef, raw, rwl or srw
(matches upper and lower case; the extension's case is kept).

.PARAMETER Timestamp
Prefix each message with the date and time, e.g. [2026-10-17 20:18:45]. Off by default.

.EXAMPLE
phototools_rename_raw.ps1 D:\Photos\20261017\NEF

.EXAMPLE
phototools_rename_raw.ps1 -DryRun -Recurse -Extension jpg D:\Photos
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Directory,
    [switch]$DryRun,
    [switch]$Recurse,
    [string]$Extension = 'NEF',
    [switch]$Timestamp
)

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

function Show-Usage {
    Write-ErrLine 'Usage: phototools_rename_raw.ps1 [-DryRun] [-Recurse] [-Extension EXT] DIRECTORY'
    Write-ErrLine '  -DryRun      dry run (show changes only)'
    Write-ErrLine '  -Recurse     recurse into subdirectories'
    Write-ErrLine '  -Extension   rename this file type instead of NEF (e.g. jpg, crw, cr2, cr3, raf, rw2, orf, nrw, sr2, srf, arw, 3fr, dcr, dcs, drf, erf, fff, iiq, kdc, mef, mos, mrw, pef, raw, rwl or srw)'
    exit 1
}

$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$nameComparer = if ($onWindows) { [StringComparer]::OrdinalIgnoreCase } else { [StringComparer]::Ordinal }

if (-not $Directory) { Show-Usage }
$Extension = $Extension.TrimStart('.')
if ($Extension -notmatch '^[A-Za-z0-9]+$') {
    Write-ErrLine "Error: -Extension takes a file extension such as jpg, got '$Extension'"
    exit 1
}
if (-not (Test-Path -LiteralPath $Directory -PathType Container)) {
    Write-ErrLine "Error: '$Directory' is not a directory"
    exit 1
}
if (-not (Get-Command exiftool -ErrorAction SilentlyContinue)) {
    Write-ErrLine "Error: exiftool not found. Install it (e.g. 'winget install OliverBetz.ExifTool')."
    exit 1
}
$Directory = (Resolve-Path -LiteralPath $Directory).ProviderPath

# Run exiftool with its arguments in a UTF-8 argument file, so folder names with
# accented or non-Latin characters survive on any code page. Returns its output lines.
function Invoke-ExifTool {
    param([string[]]$ToolArgs)
    $argFile = [IO.Path]::GetTempFileName()
    $oldEncoding = $null
    try {
        [IO.File]::WriteAllLines($argFile, [string[]](@('-charset', 'filename=UTF8', '-charset', 'UTF8') + $ToolArgs),
                                 (New-Object System.Text.UTF8Encoding($false)))
        try {
            $oldEncoding = [Console]::OutputEncoding
            [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        } catch { $oldEncoding = $null }
        & exiftool -charset UTF8 -@ $argFile 2>$null
    } finally {
        if ($oldEncoding) { try { [Console]::OutputEncoding = $oldEncoding } catch { Write-Verbose 'could not restore console encoding' } }
        Remove-Item -LiteralPath $argFile -Force -ErrorAction SilentlyContinue
    }
}

$renamed = 0; $skipped = 0; $failed = 0
$planned = New-Object 'System.Collections.Generic.HashSet[string]' $nameComparer   # names already claimed in this run

# One exiftool call for the whole directory: path <TAB> datetime <TAB> subsec
# -f prints "-" for missing tags; -ext matches upper and lower case (.nef/.NEF).
$toolArgs = @('-q', '-q', '-m', '-f')
if ($Recurse) { $toolArgs += '-r' }
$toolArgs += @('-ext', $Extension, '-d', '%Y%m%d%H%M%S',
               '-p', ('$Directory/$FileName' + "`t" + '$DateTimeOriginal' + "`t" + '$SubSecTimeOriginal'),
               $Directory)
$lines = @(Invoke-ExifTool $toolArgs | Where-Object { $_ })
[Array]::Sort($lines, [StringComparer]::Ordinal)

foreach ($line in $lines) {
    $parts = $line -split "`t"
    $src = $parts[0]
    $dto = if ($parts.Count -gt 1) { $parts[1] } else { '' }
    $subsec = if ($parts.Count -gt 2) { $parts[2] } else { '' }
    if (-not $src) { continue }
    # exiftool prints forward slashes; use the platform's separator from here on.
    $src = [IO.Path]::GetFullPath($src)
    $dir = [IO.Path]::GetDirectoryName($src)
    $file = [IO.Path]::GetFileName($src)
    $ext = [IO.Path]::GetExtension($file).TrimStart('.')
    $stem = [IO.Path]::GetFileNameWithoutExtension($file)

    if (-not $dto -or $dto -eq '-') {
        Write-Output "SKIP  $src (no DateTimeOriginal in EXIF)"
        $skipped++
        continue
    }

    $subsec = $subsec -replace '[^0-9]', ''   # strip spaces / "-" placeholder
    $base = "$dto$subsec"

    # Carry along sidecars: IMG.xmp / IMG.XMP and IMG.NEF.xmp styles
    $sidecars = @()
    $handled = New-Object 'System.Collections.Generic.HashSet[string]' $nameComparer
    foreach ($side in @((Join-Path $dir "$stem.xmp"), (Join-Path $dir "$stem.XMP"), "$src.xmp", "$src.XMP")) {
        if (-not $handled.Add($side)) { continue }
        if (-not (Test-Path -LiteralPath $side -PathType Leaf)) { continue }
        $sideExt = [IO.Path]::GetExtension($side).TrimStart('.')
        if ($side.StartsWith("$src.", [StringComparison]::Ordinal) -or ($onWindows -and $side.StartsWith("$src.", [StringComparison]::OrdinalIgnoreCase))) {
            $sideSuffix = ".$ext" + $side.Substring($src.Length)
        } else {
            $sideSuffix = ".$sideExt"
        }
        $sidecars += [pscustomobject]@{ Path = $side; Suffix = $sideSuffix }
    }

    # Pick a free target name
    $new = $base
    $n = 0
    while ($true) {
        $target = Join-Path $dir "$new.$ext"
        if ($nameComparer.Equals($target, $src)) { break }   # already correctly named
        $available = -not $planned.Contains($target) -and -not (Test-Path -LiteralPath $target)
        foreach ($sidecar in $sidecars) {
            $sideTarget = Join-Path $dir "$new$($sidecar.Suffix)"
            if (-not $nameComparer.Equals($sideTarget, $sidecar.Path) -and
                ($planned.Contains($sideTarget) -or (Test-Path -LiteralPath $sideTarget))) {
                $available = $false
                break
            }
        }
        if ($available) { break }
        $n++
        $new = "${base}_$n"
    }

    if ($nameComparer.Equals($target, $src)) {
        $skipped++
        continue
    }
    [void]$planned.Add($target)
    foreach ($sidecar in $sidecars) {
        [void]$planned.Add((Join-Path $dir "$new$($sidecar.Suffix)"))
    }

    if ($DryRun) {
        Write-Output "WOULD $src -> $new.$ext"
    } else {
        try {
            [IO.File]::Move($src, $target)   # fails rather than overwrite, like mv -n
            Write-Output "OK    $src -> $new.$ext"
            $renamed++
        } catch {
            Write-Output "FAIL  $src"
            $failed++
            continue
        }
    }

    foreach ($sidecar in $sidecars) {
        $side = $sidecar.Path
        $sideTarget = Join-Path $dir "$new$($sidecar.Suffix)"
        if ($nameComparer.Equals($side, $sideTarget)) { continue }
        $sideName = [IO.Path]::GetFileName($side)
        $sideTargetName = [IO.Path]::GetFileName($sideTarget)
        if ($DryRun) {
            Write-Output "      + $sideName -> $sideTargetName"
        } else {
            try {
                [IO.File]::Move($side, $sideTarget)
                Write-Output "      + $sideName -> $sideTargetName"
            } catch {
                Write-Output "FAIL  $side"
                $failed++
            }
        }
    }
}

Write-Output ''
if ($DryRun) {
    Write-Output 'Dry run complete - nothing was changed.'
} else {
    Write-Output "Renamed: $renamed   Skipped: $skipped   Failed: $failed"
    if ($failed -gt 0) { exit 2 }
}
if ($failed -gt 0) { exit 1 }
exit 0
