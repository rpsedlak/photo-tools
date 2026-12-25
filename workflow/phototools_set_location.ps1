<#
.SYNOPSIS
Store or update the location (city, state and country) in the metadata of DNG and JPEG photos.

.DESCRIPTION
phototools_set_location.ps1 (Windows PowerShell version of phototools_set_location.sh) writes
a city, state and country into DNG and JPEG files with exiftool, as the MWG city, state and
country tags (XMP, and IPTC where a file already has it), which Lightroom shows as City, State/Province and Country.
Running it again replaces whatever location is stored. Fields that are not given are left
as they are.

A photo that already has GPS coordinates is not changed: the script warns and skips it,
because the coordinates are the more precise location and a typed city could contradict
them. Use -Force to store the location anyway.

Requires exiftool:  winget install OliverBetz.ExifTool   (or run tools\phototools_prereqs.ps1)

Works with Windows PowerShell 5.1 and PowerShell 7+.

.PARAMETER Directory
The folder holding the photos.

.PARAMETER City
City, e.g. "Detroit".

.PARAMETER State
State or province, e.g. "Michigan".

.PARAMETER Country
Country, e.g. "United States". Give at least one of -City, -State and -Country.

.PARAMETER DryRun
Show what would be written, change nothing.

.PARAMETER Recurse
Recurse into subdirectories.

.PARAMETER Force
Also write the location to photos that have GPS coordinates.

.PARAMETER VerboseLog
Verbose: show the settings and each file examined. (This is not the common -Verbose parameter.)

.PARAMETER Timestamp
Prefix each message with the date and time, e.g. [2026-10-17 20:18:45]. Off by default.

.EXAMPLE
phototools_set_location.ps1 -DryRun -City Detroit -State Michigan -Country "United States" D:\Photos\20261017\DNG

.EXAMPLE
phototools_set_location.ps1 -City Detroit -State Michigan -Country "United States" D:\Photos\20261017\DNG
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Directory,
    [string]$City,
    [string]$State,
    [string]$Country,
    [switch]$DryRun,
    [switch]$Recurse,
    [switch]$Force,
    [switch]$VerboseLog,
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
    Write-ErrLine 'Usage: phototools_set_location.ps1 [-DryRun] [-Recurse] [-Force] [-VerboseLog] [-Timestamp] [-City CITY] [-State STATE] [-Country COUNTRY] DIRECTORY'
    Write-ErrLine '  -City        city, e.g. "Detroit"                        (bash: -c)'
    Write-ErrLine '  -State       state or province, e.g. "Michigan"          (bash: -s)'
    Write-ErrLine '  -Country     country, e.g. "United States"               (bash: -C)'
    Write-ErrLine '               (give at least one of -City, -State and -Country)'
    Write-ErrLine '  -DryRun      dry run (show changes only)'
    Write-ErrLine '  -Recurse     recurse into subdirectories'
    Write-ErrLine '  -Force       also write the location to photos that have GPS coordinates'
    Write-ErrLine '  -VerboseLog  verbose: show what is happening (default: off)'
    exit 1
}
function Stop-Script {
    param([string]$Message)
    Write-ErrLine "Error: $Message"
    exit 1
}
function Write-VLog {
    param([string]$Message)
    if ($VerboseLog) { Write-ErrLine "verbose: $Message" }
}

if (-not $Directory) { Show-Usage }
$City = "$City".Trim(); $State = "$State".Trim(); $Country = "$Country".Trim()
if (-not ($City -or $State -or $Country)) {
    Stop-Script 'a location is required (give at least one of -City, -State and -Country).'
}
if (-not (Test-Path -LiteralPath $Directory -PathType Container)) { Stop-Script "'$Directory' is not a directory." }
if (-not (Get-Command exiftool -ErrorAction SilentlyContinue)) {
    Stop-Script "exiftool not found. Install it (e.g. 'winget install OliverBetz.ExifTool')."
}
$Directory = (Resolve-Path -LiteralPath $Directory).ProviderPath

$location = (@($City, $State, $Country) | Where-Object { $_ }) -join ', '

# Run exiftool with its arguments in a UTF-8 argument file, so folder names and
# place names with accented or non-Latin characters survive on any code page.
# Returns its output lines; with -AllowFailure an error sets $script:ExifToolFailed instead of stopping.
function Invoke-ExifTool {
    param([string[]]$ToolArgs, [switch]$AllowFailure)
    $argFile = [IO.Path]::GetTempFileName()
    $oldEncoding = $null
    $script:ExifToolFailed = $false
    try {
        [IO.File]::WriteAllLines($argFile, [string[]](@('-charset', 'filename=UTF8', '-charset', 'UTF8') + $ToolArgs),
                                 (New-Object System.Text.UTF8Encoding($false)))
        try {
            $oldEncoding = [Console]::OutputEncoding
            [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        } catch { $oldEncoding = $null }
        $output = & exiftool -charset UTF8 -@ $argFile 2>$null
        if ($LASTEXITCODE -ne 0) {
            if ($AllowFailure) { $script:ExifToolFailed = $true; return }
            Stop-Script 'exiftool failed while reading GPS coordinates.'
        }
        $output
    } finally {
        if ($oldEncoding) { try { [Console]::OutputEncoding = $oldEncoding } catch { Write-Verbose 'could not restore console encoding' } }
        Remove-Item -LiteralPath $argFile -Force -ErrorAction SilentlyContinue
    }
}

$writeArgs = @('-q', '-q', '-m', '-overwrite_original')
if ($City)    { $writeArgs += "-MWG:City=$City" }
if ($State)   { $writeArgs += "-MWG:State=$State" }
if ($Country) { $writeArgs += "-MWG:Country=$Country" }

Write-VLog ("directory: $Directory; location: $location; recurse: " + $(if ($Recurse) { 'yes' } else { 'no' }) +
            '; dry run: ' + $(if ($DryRun) { 'yes' } else { 'no' }) +
            '; write over GPS: ' + $(if ($Force) { 'yes' } else { 'no' }))
Write-VLog 'reading GPS coordinates with exiftool...'

$updated = 0; $skipped = 0; $failed = 0; $found = 0

# ExifTool reports '-' for a missing tag (-f).
$toolArgs = @('-q', '-q', '-m', '-f')
if ($Recurse) { $toolArgs += '-r' }
$toolArgs += @('-ext', 'dng', '-ext', 'jpg', '-ext', 'jpeg',
               '-p', ('$Directory/$FileName' + "`t" + '$GPSLatitude' + "`t" + '$GPSLongitude'),
               $Directory)
$lines = @(Invoke-ExifTool $toolArgs | Where-Object { $_ })
[Array]::Sort($lines, [StringComparer]::Ordinal)

foreach ($line in $lines) {
    $parts = $line -split "`t"
    $src = $parts[0]
    $lat = if ($parts.Count -gt 1) { $parts[1] } else { '-' }
    $lon = if ($parts.Count -gt 2) { $parts[2] } else { '-' }
    if (-not $src) { continue }
    $found++
    # exiftool prints forward slashes; use the platform's separator from here on.
    $src = [IO.Path]::GetFullPath($src)
    Write-VLog "found $src (GPSLatitude=$lat GPSLongitude=$lon)"
    if ($lat -ne '-' -or $lon -ne '-') {
        Write-ErrLine "WARN  $src has GPS coordinates ($lat, $lon)"
        if (-not $Force) {
            Write-ErrLine "SKIP  $src (use -Force to store the location anyway)"
            $skipped++
            continue
        }
    }
    if ($DryRun) {
        Write-Output "WOULD $src -> $location"
    } else {
        [void](Invoke-ExifTool ($writeArgs + $src) -AllowFailure)
        if ($script:ExifToolFailed) {
            Write-ErrLine "FAIL  $src"
            $failed++
        } else {
            Write-Output "OK    $src -> $location"
            $updated++
        }
    }
}

Write-VLog "examined $found file(s)"
Write-Output ''
if ($DryRun) {
    Write-Output 'Dry run complete - nothing was changed.'
} else {
    Write-Output "Updated: $updated   Skipped: $skipped   Failed: $failed"
    if ($failed -gt 0) { exit 2 }
}
exit 0
