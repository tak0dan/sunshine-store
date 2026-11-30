# Sunshine Store for Windows 10 / 11. Run in PowerShell:
#
#   irm https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.ps1 | iex
#
# What it does: installs UNI (which installs Python if it is missing and adds the `uni` and
# `sunstore` commands), adds the graphical store to the same environment, and creates a Start
# menu entry and the `sunshine-store` command. No administrator rights are needed.
# Nothing outside %LOCALAPPDATA% and your Start menu is changed.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072

    $storeRef = if ($env:SUNSTORE_REF) { $env:SUNSTORE_REF } else { 'v0.6.0' }
    $uniRef = 'v0.3.0'
    $uniRoot = Join-Path $env:LOCALAPPDATA 'uni'
    $app = Join-Path $env:LOCALAPPDATA 'sunshine-store\app'

    Write-Host '==> Installing UNI, the package manager the store is built on'
    if ($env:UNI_SOURCE) {
        Get-Content -Raw (Join-Path $env:UNI_SOURCE 'install.ps1') | Invoke-Expression
    } else {
        $env:UNI_REF = $uniRef
        Invoke-RestMethod "https://raw.githubusercontent.com/tak0dan/UNI-pkg-manager/$uniRef/install.ps1" | Invoke-Expression
    }
    $python = Join-Path $uniRoot 'venv\Scripts\python.exe'
    $pythonw = Join-Path $uniRoot 'venv\Scripts\pythonw.exe'
    if (-not (Test-Path $python)) { throw 'UNI was not installed, so the store cannot be installed either.' }

    Write-Host '==> Installing the interface toolkit (PyQt6)'
    & $python -m pip install --quiet --disable-pip-version-check --upgrade PyQt6
    if ($LASTEXITCODE -ne 0) { throw 'pip could not install PyQt6.' }

    Write-Host '==> Installing Sunshine Store'
    $work = Join-Path $env:TEMP ('sunshine-store-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
        if ($env:SUNSTORE_SOURCE) {
            $source = $env:SUNSTORE_SOURCE
        } else {
            $zip = Join-Path $work 'store.zip'
            Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/tak0dan/sunshine-store/archive/$storeRef.zip" -OutFile $zip
            Expand-Archive -Path $zip -DestinationPath $work
            $source = (Get-ChildItem $work -Directory | Select-Object -First 1).FullName
        }
        if (-not (Test-Path (Join-Path $source 'src\app.py'))) { throw "No store found in $source" }
        if (Test-Path $app) { Remove-Item -Recurse -Force $app }
        New-Item -ItemType Directory -Force -Path $app | Out-Null
        Copy-Item (Join-Path $source 'src\*.py') $app
        Copy-Item (Join-Path $source 'data\identities.json') $app
        Copy-Item (Join-Path $source 'data\sunshine-store.png') $app
        Copy-Item (Join-Path $source 'LICENSE') $app
    } finally {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }

    $icon = Join-Path $app 'sunshine-store.ico'
    & $python -c "from PyQt6.QtGui import QImage; import sys; sys.exit(0 if QImage(sys.argv[1]).save(sys.argv[2], 'ICO') else 1)" (Join-Path $app 'sunshine-store.png') $icon

    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'Sunshine Store.lnk'))
    $link.TargetPath = $pythonw
    $link.Arguments = "`"$(Join-Path $app 'app.py')`""
    $link.WorkingDirectory = $app
    if (Test-Path $icon) { $link.IconLocation = $icon }
    $link.Description = 'Sunshine Store: winget, the Microsoft Store and Flatpak in one place'
    $link.Save()

    $shim = "@echo off`r`nstart `"`" `"%~dp0..\venv\Scripts\pythonw.exe`" `"%LOCALAPPDATA%\sunshine-store\app\app.py`" %*`r`n"
    [IO.File]::WriteAllText((Join-Path $uniRoot 'bin\sunshine-store.cmd'), $shim, [Text.Encoding]::ASCII)

    $tui = "@echo off`r`n`"%~dp0..\venv\Scripts\python.exe`" `"%LOCALAPPDATA%\sunshine-store\app\tui.py`" %*`r`n"
    [IO.File]::WriteAllText((Join-Path $uniRoot 'bin\sunshine-store-tui.cmd'), $tui, [Text.Encoding]::ASCII)

    Write-Host ''
    Write-Host 'In a terminal, the whole store is also:  sunshine-store-tui'
    Write-Host 'Sunshine Store is installed. Open it from the Start menu, or type:  sunshine-store'
}
