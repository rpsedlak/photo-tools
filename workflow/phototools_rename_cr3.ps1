<#
.SYNOPSIS
Rename Canon CR3 files using EXIF capture time.

.DESCRIPTION
Uses the naming rules and sidecar handling of phototools_rename_nef.ps1.
Keep both scripts in the same directory.

.PARAMETER Directory
The folder holding the files to rename.

.PARAMETER DryRun
Show what would be renamed, change nothing.

.PARAMETER Recurse
Recurse into subdirectories.

.PARAMETER Extension
Rename this file type instead of CR3, for example JPG for RAW+JPEG pairs.

.EXAMPLE
phototools_rename_cr3.ps1 -DryRun D:\Photos\CR3
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Directory,
    [switch]$DryRun,
    [switch]$Recurse,
    [string]$Extension = 'CR3'
)

$scriptPath = Join-Path $PSScriptRoot 'phototools_rename_nef.ps1'
if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
    [Console]::Error.WriteLine("Error: phototools_rename_nef.ps1 not found next to this script ($PSScriptRoot).")
    exit 1
}

$arguments = @{ Directory = $Directory; Extension = $Extension; DryRun = $DryRun; Recurse = $Recurse }
if ($PSBoundParameters.ContainsKey('Verbose')) { $arguments.Verbose = $PSBoundParameters.Verbose }
& $scriptPath @arguments
exit $LASTEXITCODE
