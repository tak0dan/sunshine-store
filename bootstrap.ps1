# Sunshine Store bootstrap for Windows 10 / 11 (Linux and Android have their own: bootstrap.sh).
#
#   irm https://raw.githubusercontent.com/tak0dan/sunshine-store/v0.11.0/bootstrap.ps1 | iex
#
# It looks at what is there, says what is going to happen, asks, and hands over to this release's
# install.ps1, which installs Python if it is missing, then UNI and the store, for your user only.
# $env:SUNSTORE_YES = '1' answers yes (for installations nobody is watching).
#
# Everything is one block, so a download that was cut off does not even parse.
# This file must stay pure ASCII and must never call `exit` (it runs through `irm | iex`).

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $release = 'v0.11.0'    # this release; tests/test_packaging.py keeps it equal to VERSION in src/app.py
    $raw = 'https://raw.githubusercontent.com/tak0dan/sunshine-store'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch { }

    if ($env:OS -ne 'Windows_NT') {
        Write-Host "This line is for Windows. On Linux or Termux: curl -fsSL $raw/$release/bootstrap.sh | sh"
        return
    }
    $ref = if ($env:SUNSTORE_REF) { $env:SUNSTORE_REF } else { $release }

    # A real Python answers; the Microsoft Store's placeholder does not.
    $python = $null
    foreach ($name in 'py', 'python') {
        if (Get-Command $name -ErrorAction SilentlyContinue) {
            try { $found = & $name --version 2>$null; if ("$found" -match '^Python 3') { $python = "$found"; break } } catch { }
        }
    }
    $winget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
    Write-Host "==> System: $([Environment]::OSVersion.VersionString)"
    Write-Host "==> Python: $(if ($python) { $python } else { 'not found (the installer will install it)' })"
    Write-Host "==> winget: $(if ($winget) { 'found' } else { 'not found (install App Installer from the Microsoft Store)' })"
    Write-Host "==> Plan: install Sunshine Store $ref for your user. No administrator rights are asked for by this script."

    if (-not $env:SUNSTORE_YES) {
        try { $answer = Read-Host 'Continue? [y/N]' }
        catch { Write-Host "There is nobody to ask. Nothing was changed. To go ahead unattended, set `$env:SUNSTORE_YES = '1'."; return }
        if ("$answer".Trim() -notmatch '^(y|yes)$') { Write-Host '==> Nothing was changed.'; return }
    }

    if ($env:SUNSTORE_SOURCE) {
        $script = Get-Content -Raw -LiteralPath (Join-Path $env:SUNSTORE_SOURCE 'install.ps1')
    } else {
        $script = [string](Invoke-RestMethod -UseBasicParsing "$raw/$ref/install.ps1")
    }
    # a cut-off answer or a sign-in page must not run
    $text = "$script".Trim()
    if (-not ($text.StartsWith('# Sunshine Store') -and $text.EndsWith('}'))) {
        throw 'The download is not a complete installer. Nothing was changed.'
    }
    $before = $env:SUNSTORE_REF
    try {
        $env:SUNSTORE_REF = $ref
        Invoke-Expression $script
    } finally { $env:SUNSTORE_REF = $before }
}
