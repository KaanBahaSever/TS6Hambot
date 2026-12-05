# Installs or updates the Hambot Aurora theme in the TeamSpeak 6 client (Windows).
#
# TeamSpeak keeps using an older copy of a theme until it is restarted, so this
# replaces the installed folder completely. Afterwards close TeamSpeak completely
# and start it again; reloading the extensions in the settings is not enough.
#
# The new copy is prepared next to the installed one first and only swapped in
# once it is complete, so a failed copy never leaves you without the theme.

$ErrorActionPreference = 'Stop'

$name = 'de.hambot.aurora'
$source = Join-Path $PSScriptRoot $name

if (-not (Test-Path -LiteralPath (Join-Path $source 'package.json'))) {
    throw "Theme folder not found next to this script: $source"
}

if ([string]::IsNullOrWhiteSpace($env:APPDATA)) {
    throw 'The APPDATA environment variable is empty, so the TeamSpeak folder cannot be found.'
}

$profileDir = Join-Path $env:APPDATA 'TeamSpeak\Default'
if (-not (Test-Path -LiteralPath $profileDir)) {
    throw "TeamSpeak profile folder not found: $profileDir`nStart TeamSpeak 6 once, close it, then run this again."
}

$extensions = Join-Path $profileDir 'extensions'
if (-not (Test-Path -LiteralPath $extensions)) {
    New-Item -ItemType Directory -Path $extensions | Out-Null
}

$target = Join-Path $extensions $name
$sourceFull = (Resolve-Path -LiteralPath $source).ProviderPath.TrimEnd('\')
if (Test-Path -LiteralPath $target) {
    $targetFull = (Resolve-Path -LiteralPath $target).ProviderPath.TrimEnd('\')
    if ($sourceFull -ieq $targetFull) {
        throw "The theme is already in the extensions folder ($target). Nothing to do: just restart TeamSpeak."
    }
}

# Prepare the new copy next to the target, then swap it in
$staging = Join-Path $extensions ".$name.new"
$backup = Join-Path $extensions ".$name.old"
foreach ($leftover in @($staging, $backup)) {
    if (Test-Path -LiteralPath $leftover) { Remove-Item -LiteralPath $leftover -Recurse -Force }
}

Copy-Item -LiteralPath $source -Destination $staging -Recurse

if (Test-Path -LiteralPath $target) {
    Rename-Item -LiteralPath $target -NewName ".$name.old"
}
try {
    Rename-Item -LiteralPath $staging -NewName $name
} catch {
    if (Test-Path -LiteralPath $backup) { Rename-Item -LiteralPath $backup -NewName $name }
    throw
}
if (Test-Path -LiteralPath $backup) {
    Remove-Item -LiteralPath $backup -Recurse -Force
}

$version = (Get-Content -LiteralPath (Join-Path $target 'package.json') -Raw | ConvertFrom-Json).version
Write-Output "Hambot Aurora $version installed to $target"
Write-Output 'Close TeamSpeak completely and start it again, then pick a "Hambot" theme under Settings > Appearance > User Theme.'
