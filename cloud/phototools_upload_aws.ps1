<#
.SYNOPSIS
Upload a photo folder to Amazon S3 with the AWS CLI.

.DESCRIPTION
Uploads files under a local folder to an S3 bucket and optional prefix, keeping
their paths relative to the source folder. The AWS CLI's normal credentials and
region configuration are used (for example, `aws configure` or `aws sso login`).
Camera RAW formats and ZIP files are skipped by default. Existing S3 objects are
not deleted.

Requires the AWS CLI (winget install Amazon.AWSCLI).

.PARAMETER Bucket
S3 bucket to upload to (default: $env:AWS_BUCKET).

.PARAMETER Source
Local folder to upload.

.PARAMETER Prefix
Optional destination prefix inside the bucket.

.PARAMETER IgnoreExtensions
Comma-separated filename extensions to ignore without dots (default:
$env:PHOTO_UPLOAD_IGNORE_EXTENSIONS, else common camera RAWs and ZIP). An empty
value disables filtering.

.PARAMETER DryRun
Show what would be uploaded without changing S3.

.PARAMETER VerboseLog
Show the AWS CLI command being run.

.PARAMETER Timestamp
Prefix each message with the date and time, e.g. [2026-10-17 20:18:45]. Off by default.

.EXAMPLE
.\phototools_upload_aws.ps1 -Bucket my-photo-bucket -Source 'D:\Photos\Trip' -Prefix 2026

.EXAMPLE
.\phototools_upload_aws.ps1 -Source 'D:\Photos\Trip' -DryRun
#>
[CmdletBinding()]
param(
    [string]$Bucket,
    [Parameter(Mandatory = $true)]
    [string]$Source,
    [string]$Prefix,
    [AllowEmptyString()]
    [string]$IgnoreExtensions,
    [switch]$DryRun,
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

if (-not $Bucket) { $Bucket = $env:AWS_BUCKET }
if (-not $Bucket) {
    Write-ErrLine 'Error: S3 bucket is required; use -Bucket or set AWS_BUCKET.'
    exit 1
}
if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
    Write-ErrLine "Error: source folder not found: $Source"
    exit 1
}
$aws = Get-Command aws -ErrorAction SilentlyContinue
if (-not $aws) {
    Write-ErrLine 'Error: AWS CLI (aws) is not installed or not on PATH.'
    exit 1
}

if ($PSBoundParameters.ContainsKey('IgnoreExtensions')) {
    $extensionsText = $IgnoreExtensions
} elseif ($null -ne $env:PHOTO_UPLOAD_IGNORE_EXTENSIONS) {
    $extensionsText = $env:PHOTO_UPLOAD_IGNORE_EXTENSIONS
} else {
    $extensionsText = 'nef,crw,cr2,cr3,raf,rw2,orf,nrw,sr2,srf,arw,3fr,dcr,dcs,drf,erf,fff,iiq,kdc,mef,mos,mrw,pef,raw,rwl,srw,zip'
}

$extensionsText = $extensionsText -replace '\s', ''
$extensions = @()
if ($extensionsText) {
    $extensions = @($extensionsText.Split(','))
    if (@($extensions | Where-Object { $_ -notmatch '^[A-Za-z0-9]+$' }).Count -gt 0) {
        Write-ErrLine 'Error: extensions must be a comma-separated list without empty entries and contain only letters or digits.'
        exit 1
    }
}

$target = "s3://$Bucket"
$cleanPrefix = if ($Prefix) { $Prefix.Trim('/').Replace('\', '/') } else { '' }
if ($cleanPrefix) { $target += "/$cleanPrefix" }

$awsArgs = @('s3', 'sync', $Source, $target, '--no-progress')
if (-not $DryRun) { $awsArgs += '--only-show-errors' }
foreach ($extension in $extensions) {
    $pattern = -join @($extension.ToCharArray() | ForEach-Object {
        if ([char]::IsLetter($_)) { '[' + $_.ToString().ToLowerInvariant() + $_.ToString().ToUpperInvariant() + ']' }
        else { $_ }
    })
    $awsArgs += @('--exclude', "*.$pattern")
}
if ($DryRun) { $awsArgs += '--dryrun' }

if ($VerboseLog) {
    Write-ErrLine "Uploading $Source to $target"
    Write-ErrLine "verbose: aws $($awsArgs -join ' ')"
}

& $aws.Source @awsArgs
exit $LASTEXITCODE
