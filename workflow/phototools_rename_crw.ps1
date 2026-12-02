<#
.SYNOPSIS
Rename Canon CRW files to YYYYMMDDHHMMSS<subseconds>.CRW using EXIF capture time.

.DESCRIPTION
Uses the same naming rules and sidecar handling as phototools_rename_nef.ps1.

.PARAMETER Directory
The folder holding the files to rename.

.PARAMETER DryRun
Show what would be renamed, change nothing.

.PARAMETER Recurse
Recurse into subdirectories.

.PARAMETER Extension
Rename this file type instead of CRW, for example JPG for RAW+JPEG pairs.

.EXAMPLE
phototools_rename_crw.ps1 -DryRun D:\Photos\CRW
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Directory,
    [switch]$DryRun,
    [switch]$Recurse,
    [string]$Extension = 'CRW'
)

$scriptPath = Join-Path $PSScriptRoot 'phototools_rename_nef.ps1'
if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
    [Console]::Error.WriteLine("Error: phototools_rename_nef.ps1 not found next to this script ($PSScriptRoot).")
    exit 1
}

$arguments = @{ Directory = $Directory; Extension = $Extension }
if ($DryRun) { $arguments.DryRun = $true }
if ($Recurse) { $arguments.Recurse = $true }
if ($PSBoundParameters.ContainsKey('Verbose')) { $arguments.Verbose = $PSBoundParameters.Verbose }
& $scriptPath @arguments
exit $LASTEXITCODE
