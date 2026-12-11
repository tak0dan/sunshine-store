# Sunshine Store for Windows 10 / 11. Run in PowerShell:
#
#   irm https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.ps1 | iex
#
# What it does: installs UNI (which installs Python if it is missing and adds the `uni` and
# `sunstore` commands), adds the graphical store to the same environment, and creates a Start
# menu entry and the `sunshine-store` command. No administrator rights are needed.
# The newest release of the store is installed, with the newest release of UNI. The store says
# in its src\enginever.py which UNI it needs at least; no version is written in this script.
# SUNSTORE_REF / SUNSTORE_SOURCE and UNI_REF / UNI_SOURCE choose something else.
# Nothing outside %LOCALAPPDATA% and your Start menu is changed (apart from what UNI and Python
# need: your PATH and uni's settings in your user folder).
#
# An older release never replaces a newer one unless $env:SUNSTORE_ALLOW_DOWNGRADE is set.
# A scheduled task looks once a day for a newer release and only says so; $env:SUNSTORE_NO_UPDATE_CHECK=1
# keeps it from being set up, now and on later updates ('0' sets it up again).
# The new version is prepared first and switched in at the end, so a failed installation leaves
# the previous one in place. Log: %LOCALAPPDATA%\sunshine-store\install.log
# $env:UNI_CLOSE_WAIT: seconds to wait for you to close the running store (default 60); after that
# it is closed for you, unless $env:UNI_NO_FORCE_CLOSE is 1.
#
# This file must stay pure ASCII and must never call `exit` (it runs through `irm | iex`).

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $PSNativeCommandUseErrorActionPreference = $false
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch { }
    try { [Net.WebRequest]::DefaultWebProxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials } catch { }

    if (-not $env:LOCALAPPDATA -or -not [IO.Path]::IsPathRooted($env:LOCALAPPDATA)) {
        throw 'Sunshine Store installation failed: the LOCALAPPDATA environment variable is not set.'
    }

    $storeRepository = 'tak0dan/sunshine-store'
    $uniRepository = 'tak0dan/UNI-pkg-manager'
    $storeRef = $env:SUNSTORE_REF
    $uniRef = $env:UNI_REF
    $uniRoot = Join-Path $env:LOCALAPPDATA 'uni'
    $storeRoot = Join-Path $env:LOCALAPPDATA 'sunshine-store'
    $app = Join-Path $storeRoot 'app'
    $log = Join-Path $storeRoot 'install.log'
    $id = [guid]::NewGuid().ToString('N').Substring(0, 6)
    $staged = Join-Path $storeRoot "app-new-$id"
    $previous = Join-Path $storeRoot "app-old-$id"
    $work = Join-Path ([IO.Path]::GetTempPath()) ('sunshine-store-' + [guid]::NewGuid().ToString('N'))
    # Older: what to put back when an older UNI installer was used and something failed.
    $state = @{ Step = 'Preparing'; Committed = $false; Older = $null }

    function Write-Log([string]$text) {
        try { Add-Content -LiteralPath $log -Value ('{0} {1}' -f (Get-Date -Format 's'), $text) -Encoding UTF8 } catch { }
    }

    function Write-Step([string]$text) {
        $state.Step = $text
        Write-Host "==> $text"
        Write-Log "==> $text"
    }

    function Write-Note([string]$text) {
        Write-Host "    $text"
        Write-Log "    $text"
    }

    # See UNI's installer: stderr must not stop Windows PowerShell 5.1; the exit code decides.
    function Invoke-Native([string]$exe, [string[]]$arguments) {
        $ErrorActionPreference = 'Continue'
        $lines = New-Object 'System.Collections.Generic.List[string]'
        $code = -1
        try {
            $global:LASTEXITCODE = $null
            & $exe @arguments 2>&1 | ForEach-Object { $lines.Add("$_") }
            if ($null -ne $global:LASTEXITCODE) { $code = $global:LASTEXITCODE }
        } catch {
            $lines.Add("$_")
        }
        Write-Log "run: $exe $($arguments -join ' ')  -> exit $code"
        foreach ($line in $lines) { Write-Log "    | $line" }
        return @{ Code = $code; Lines = $lines.ToArray() }
    }

    function Invoke-WithRetry([string]$what, [scriptblock]$action, [int]$attempts = 5) {
        for ($try = 1; $try -le $attempts; $try++) {
            try {
                return (& $action $try)
            } catch {
                $problem = $_
                Write-Log "$what, attempt $try of $attempts failed: $problem"
                $status = 0
                try { $status = [int]$problem.Exception.Response.StatusCode } catch { }
                # "Not found", or "refused" (GitHub's request limit), does not get better by waiting.
                if ($try -ge $attempts -or @(403, 404) -contains $status) { throw "$what failed: $problem" }
                $delay = [Math]::Min(30, [Math]::Pow(2, $try))
                Write-Note "$what failed ($problem). Trying again in $delay s ($try of $attempts)."
                Start-Sleep -Seconds $delay
            }
        }
    }

    function Remove-Tree([string]$path) {
        $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        if (-not $item) { return }
        $isLink = [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
        if ($item.PSIsContainer) {
            if (-not $isLink) {
                foreach ($child in (New-Object IO.DirectoryInfo $item.FullName).GetFileSystemInfos()) { Remove-Tree $child.FullName }
            }
            if (-not $isLink) { $item.Attributes = [IO.FileAttributes]::Directory }    # clears read-only
            [IO.Directory]::Delete($item.FullName, $false)
        } else {
            if (-not $isLink) { [IO.File]::SetAttributes($item.FullName, [IO.FileAttributes]::Normal) }
            [IO.File]::Delete($item.FullName)
        }
    }

    function Remove-Quietly([string]$path) {
        for ($try = 1; $try -le 3; $try++) {
            try { Remove-Tree $path; return } catch { Write-Log "could not remove $path (attempt $try): $_"; Start-Sleep -Seconds 1 }
        }
    }

    # [IO.Directory]::Move renames completely or not at all. (Move-Item may copy and delete.)
    function Move-Folder([string]$from, [string]$to) {
        for ($try = 1; $try -le 5; $try++) {
            try { [IO.Directory]::Move($from, $to); return } catch {
                if ($try -eq 5) { throw "Could not rename $from. A program is using it: close Sunshine Store and any terminal opened in that folder, then run the installer again. ($_)" }
                Start-Sleep -Seconds 2
            }
        }
    }

    function Get-BlockingProcess {
        $inside = @("$uniRoot\venv\", "$uniRoot\v-")
        $mentioned = $inside + @("$app\")
        try {
            $all = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)
        } catch {
            Write-Log "Get-CimInstance failed, using Get-Process: $_"
            $all = @(Get-Process | ForEach-Object { New-Object PSObject -Property @{ ProcessId = $_.Id; Name = "$($_.ProcessName).exe"; ExecutablePath = $_.Path; CommandLine = '' } })
        }
        foreach ($p in $all) {
            if ($p.ProcessId -eq $PID) { continue }
            $path = "$($p.ExecutablePath)"
            $line = "$($p.CommandLine)".Replace('\bin\..\', '\')
            $hit = $false
            foreach ($prefix in $inside) {
                if ($path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { $hit = $true }
            }
            if (-not $hit -and $p.Name -match '^(python|pythonw|py|uni|uni-cli|sunstore)[0-9.]*(\.exe)?$') {
                foreach ($prefix in $mentioned) {
                    if ($line.IndexOf($prefix, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $hit = $true }
                }
            }
            if (-not $hit) { continue }
            $program = 'a Python program that runs from uni'
            if ($line -match 'sunshine-store\\app\\(app|tui)\.py') { $program = 'Sunshine Store' }
            elseif ($line -match 'sunshine-store\\app\\updatecheck\.py') { $program = 'the "update available" window of Sunshine Store' }
            elseif ($line -match '\\(uni|uni-cli|sunstore)(\.exe)?"?(\s|$)') { $program = 'uni (the terminal tool)' }
            "$program [$($p.Name), process $($p.ProcessId)]"
        }
    }

    function Wait-NothingRunning {
        $limit = 60
        if ($env:UNI_CLOSE_WAIT -match '^\d{1,4}$') { $limit = [int]$env:UNI_CLOSE_WAIT }
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $told = $false
        $forced = $false
        while ($true) {
            $running = @(Get-BlockingProcess)
            if ($running.Count -eq 0) { return }
            if ($clock.Elapsed.TotalSeconds -ge $limit) {
                # Our own programs: closing them is what the person was asked to do. A window gets the
                # chance to close by itself first; what is left after that is stopped.
                if ($env:UNI_NO_FORCE_CLOSE -ne '1' -and -not $forced) {
                    $forced = $true
                    $ids = @($running | ForEach-Object { if ($_ -match 'process (\d+)\]$') { [int]$Matches[1] } })
                    Write-Note "Still running after $limit seconds. Closing: $($running -join '; ')"
                    foreach ($id in $ids) { try { [void](Get-Process -Id $id -ErrorAction Stop).CloseMainWindow() } catch { } }
                    Start-Sleep -Seconds 5
                    foreach ($id in $ids) { try { Stop-Process -Id $id -Force -ErrorAction Stop; Write-Log "stopped process $id" } catch { } }
                    Start-Sleep -Seconds 2
                    continue
                }
                throw "Close these programs, then run the installer again: $($running -join '; ')."
            }
            if (-not $told) {
                Write-Note "Please close: $($running -join '; ')"
                Write-Note "Waiting up to $limit seconds..."
                $told = $true
            }
            Start-Sleep -Seconds 2
        }
    }

    function Test-StoreSource([string]$folder) {
        foreach ($needed in 'src\app.py', 'src\engine.py', 'data\sunshine-store.png', 'LICENSE') {
            if (-not (Test-Path -LiteralPath (Join-Path $folder $needed))) { throw "No store found in $folder (missing $needed)" }
        }
    }

    # Download and unpack are retried together, so a partial or corrupt archive is fetched again.
    function Get-StoreSource {
        $url = "https://github.com/$storeRepository/archive/$storeRef.zip"
        Invoke-WithRetry "Downloading $url" {
            param($try)
            $zip = Join-Path $work "store-$try.zip"
            $unpacked = Join-Path $work "unpacked-$try"
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 120
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpacked)
            $folder = (Get-ChildItem -LiteralPath $unpacked -Directory | Select-Object -First 1).FullName
            if (-not $folder) { throw 'the downloaded archive is empty' }
            Test-StoreSource $folder
            $folder
        }
    }

    # "v1.2.3" -> 1, 2, 3
    function ConvertTo-Release([string]$text) {
        if ($text -notmatch '^\s*v?(\d+(\.\d+)*)') { return $null }
        return , ([long[]]($Matches[1] -split '\.'))
    }

    function Compare-Release([long[]]$left, [long[]]$right) {
        for ($i = 0; $i -lt [Math]::Max($left.Count, $right.Count); $i++) {
            $a = 0; $b = 0
            if ($i -lt $left.Count) { $a = $left[$i] }
            if ($i -lt $right.Count) { $b = $right[$i] }
            if ($a -ne $b) { return [Math]::Sign($a - $b) }
        }
        return 0
    }

    # The same rule as `enginever.py pick`, needed here because there may be no Python yet (CI
    # checks that the two agree): the newest released tag that is at least $minimum.
    function Select-Release([string[]]$names, [string]$minimum) {
        $need = $null
        if ($minimum) {
            $need = ConvertTo-Release $minimum
            if ($null -eq $need) { throw "not a version: '$minimum'" }
        }
        $best = $null
        foreach ($name in $names) {
            if ($name -cnotmatch '^v?\d+(\.\d+)+$') { continue }
            $release = ConvertTo-Release $name
            if ($null -ne $need -and (Compare-Release $release $need) -lt 0) { continue }
            if ($null -eq $best -or (Compare-Release $release (ConvertTo-Release $best)) -gt 0) { $best = $name }
        }
        return $best
    }

    function Get-ApiTag([string]$repository) {
        Invoke-WithRetry "Reading the list of releases of $repository" {
            $reply = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/tags?per_page=100" -UserAgent 'installer' -TimeoutSec 30
            # Windows PowerShell 5.1 returns the list as one object; piping the variable unrolls it.
            $names = @($reply | ForEach-Object { $_.name } | Where-Object { $_ })
            if ($names.Count -eq 0) { throw 'the answer holds no tags' }
            $names
        } 3
    }

    # The same list the way git reads it, which GitHub's API request limit does not apply to.
    function Get-GitTag([string]$repository) {
        Invoke-WithRetry "Reading the tags of $repository" {
            $content = (Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$repository.git/info/refs?service=git-upload-pack" -UserAgent 'installer' -TimeoutSec 30).Content
            if ($content -is [byte[]]) { $content = [Text.Encoding]::UTF8.GetString($content) }
            $names = @([regex]::Matches($content, 'refs/tags/([^\s\x00^]+)') | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique)
            if ($names.Count -eq 0) { throw 'the answer holds no tags' }
            $names
        } 3
    }

    # Which release of the store to install: the newest, else the installed one.
    function Resolve-StoreRef {
        foreach ($reader in 'Get-ApiTag', 'Get-GitTag') {
            try {
                $tag = Select-Release @(& $reader $storeRepository) ''
                if ($tag) { return $tag }
            } catch {
                Write-Log "${reader}: $_"
            }
        }
        $installed = Join-Path $app 'app.py'
        if ((Test-Path -LiteralPath $installed) -and (Get-Content -Raw -LiteralPath $installed -Encoding UTF8) -match '(?m)^VERSION\s*=\s*["''](\d+(\.\d+)+)["'']') {
            Write-Note "The list of releases cannot be read. Reinstalling the installed release, $($Matches[1])."
            return "v$($Matches[1])"
        }
        throw "The newest Sunshine Store release could not be found out. Check the connection to GitHub, or set `$env:SUNSTORE_REF to a release tag and run the installer again."
    }

    # MINIMUM in the store's enginever.py. A store from before that file states no minimum here.
    function Get-EngineMinimum([string]$file) {
        if (-not (Test-Path -LiteralPath $file)) { return '' }
        if ((Get-Content -Raw -LiteralPath $file -Encoding UTF8) -match '(?m)^MINIMUM\s*=\s*["'']([^"''\r\n]+)["'']') { return $Matches[1] }
        throw "The MINIMUM line could not be read from $file"
    }

    # The newest released UNI that is at least $minimum. Both ways of reading the tags are tried
    # (the API has a request limit, git's listing has not); only then $minimum itself is used.
    function Resolve-UniRef([string]$minimum) {
        foreach ($reader in 'Get-ApiTag', 'Get-GitTag') {
            try {
                $names = @(& $reader $uniRepository)
            } catch {
                Write-Log "${reader}: $_"
                continue
            }
            $tag = Select-Release $names $minimum
            if (-not $tag) { throw "This Sunshine Store needs UNI $minimum or newer, and no such release exists yet." }
            return $tag
        }
        if ($minimum) {
            $fallback = 'v' + ($minimum -replace '^v', '')
            Write-Note "The list of UNI releases cannot be read. Using $fallback, the oldest this store accepts."
            return $fallback
        }
        throw "The newest UNI release could not be found out. Check the connection to GitHub, or set `$env:UNI_REF to a release tag and run the installer again."
    }

    function Test-EngineVersion([string]$python, [string]$checker, [string]$minimum) {
        # -I: never import uni from the folder the installer happens to be run in.
        $have = Invoke-Native $python @('-I', '-c', 'import uni; print(uni.__version__)')
        if ($have.Code -ne 0) { throw "The installed UNI version could not be read: $($have.Lines -join ' ')" }
        $version = "$($have.Lines | Select-Object -Last 1)".Trim()
        $check = Invoke-Native $python @('-I', '-B', $checker, 'check', $version)
        if ($check.Code -ne 0) { throw "UNI $version is too old for this Sunshine Store, which needs $minimum or newer. $($check.Lines -join ' ')" }
        Write-Note "UNI $version is new enough (this store needs $minimum or newer)"
    }

    # An older UNI installer changes the installed environment in place. So that environment is
    # set aside first, the older script builds a fresh one, and a failure puts the old one back.
    function Suspend-UniEnvironment {
        $venv = Join-Path $uniRoot 'venv'
        $undo = @{ Target = $null; Moved = $null }
        $current = Get-Item -LiteralPath $venv -Force -ErrorAction SilentlyContinue
        if ($current) {
            if ($current.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                $undo.Target = "$($current.Target | Select-Object -First 1)" -replace '^\\\?\?\\', ''
                [IO.Directory]::Delete($venv, $false)    # removes the link only
            } else {
                $undo.Moved = Join-Path $uniRoot "v-old-$id"
                Move-Folder $venv $undo.Moved
            }
        }
        $state.Older = $undo
    }

    function Restore-UniEnvironment($undo) {
        if (-not $undo.Target -and -not $undo.Moved) { return }    # nothing was installed before
        try {
            $venv = Join-Path $uniRoot 'venv'
            Remove-Quietly $venv
            if ($undo.Moved) { Move-Folder $undo.Moved $venv }
            elseif (Test-Path -LiteralPath $undo.Target) { $null = New-Item -ItemType Junction -Path $venv -Value $undo.Target }
            Write-Note 'The previous UNI installation was put back.'
        } catch {
            Write-Note "Could not put the previous UNI installation back: $_"
        }
    }

    function Install-WithOlderInstaller([string]$installerText) {
        Write-Note "This UNI release has an older installer. The current installation is protected around it."
        [void][IO.Directory]::CreateDirectory($uniRoot)
        Suspend-UniEnvironment
        # pip reads these, so the older script gets retries too, and a cache that uninstalling removes.
        $settings = @{ PIP_RETRIES = '10'; PIP_DEFAULT_TIMEOUT = '60'; PIP_CACHE_DIR = (Join-Path $uniRoot 'pip-cache') }
        $before = @{}
        foreach ($name in $settings.Keys) {
            $before[$name] = [Environment]::GetEnvironmentVariable($name)
            Set-Item -LiteralPath "env:$name" -Value $settings[$name]
        }
        try {
            for ($attempt = 1; $attempt -le 3; $attempt++) {
                $venv = Join-Path $uniRoot 'venv'
                Remove-Quietly $venv    # only ever what a failed attempt left: the previous one is aside
                if (Test-Path -LiteralPath $venv) { throw "Could not clear $venv" }
                try {
                    Invoke-Expression $installerText
                    return
                } catch {
                    # Older installers end in an error when only the final system scan failed.
                    if ("$_" -like '*was installed, but the system scan failed*') {
                        Write-Warning "uni is installed, but the system scan failed. Run 'uni scan --write' later."
                        Write-Log 'WARNING: the system scan failed'
                        return
                    }
                    Write-Log "the older UNI installer, attempt $attempt, failed: $_"
                    if ($attempt -eq 3) { throw }
                    Write-Note "UNI's installer failed ($_). Trying again ($attempt of 3)."
                    Start-Sleep -Seconds (5 * $attempt)
                }
            }
        } finally {
            foreach ($name in $before.Keys) { Set-Item -LiteralPath "env:$name" -Value $before[$name] }
        }
    }

    function Get-UniInstaller {
        if ($env:UNI_SOURCE) {
            return Get-Content -Raw -LiteralPath (Join-Path $env:UNI_SOURCE 'install.ps1')
        }
        $url = "https://raw.githubusercontent.com/$uniRepository/$uniRef/install.ps1"
        Invoke-WithRetry "Downloading $url" {
            $text = [string](Invoke-RestMethod -Uri $url -TimeoutSec 60)
            $null = [scriptblock]::Create($text)    # a cut-off or wrong download does not parse
            if ($text -notmatch 'uni installer') { throw 'the downloaded file is not the uni installer' }
            $text
        }
    }

    # VERSION in an app.py; empty when there is none.
    function Get-StoreVersion([string]$file) {
        if ((Test-Path -LiteralPath $file) -and (Get-Content -Raw -LiteralPath $file -Encoding UTF8) -match '(?m)^VERSION\s*=\s*["''](\d+(\.\d+)+)["'']') { return $Matches[1] }
        return ''
    }

    function Assert-NoDowngrade([string]$have, [string]$new) {
        if (-not $have -or -not $new -or $env:SUNSTORE_ALLOW_DOWNGRADE) { return }
        if ((Compare-Release (ConvertTo-Release $have) (ConvertTo-Release $new)) -gt 0) {
            throw "Sunshine Store $have is installed, which is newer than $new. Set `$env:SUNSTORE_ALLOW_DOWNGRADE=1 to go back."
        }
    }

    # Once a day, for this user only (no administrator rights). A missed day is made up for later.
    function Register-UpdateCheck([string]$pythonw) {
        $name = "Sunshine Store update check ($env:USERNAME)"
        $script = Join-Path $app 'updatecheck.py'
        # The choice is remembered, so the store's own "Update" button does not bring the task back.
        $optOut = Join-Path $storeRoot 'no-update-check'
        if ($env:SUNSTORE_NO_UPDATE_CHECK -eq '0') { if (Test-Path -LiteralPath $optOut) { Remove-Item -LiteralPath $optOut -Force } }
        elseif ($env:SUNSTORE_NO_UPDATE_CHECK) { [IO.File]::WriteAllText($optOut, '') }
        if ((Test-Path -LiteralPath $optOut) -or -not (Test-Path -LiteralPath $script)) {
            if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
            return
        }
        $action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`""
        $trigger = New-ScheduledTaskTrigger -Daily -At '12:00'
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries
        $null = Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force
        Write-Note 'The store looks for a newer release once a day and only tells you.'
    }

    function Test-Qt([string]$python) {
        return (Invoke-Native $python @('-I', '-c', 'from PyQt6.QtWidgets import QApplication')).Code -eq 0
    }

    function Test-StoreRuntime([string]$python, [string]$folder) {
        $imports = 'import sys; sys.path.insert(0, sys.argv[1]); from PyQt6.QtWidgets import QApplication; import engine'
        if (Test-Path -LiteralPath (Join-Path $folder 'tui.py')) { $imports += '; import tui' }
        $check = Invoke-Native $python @('-I', '-c',
            $imports,
            $folder)
        if ($check.Code -ne 0) {
            throw "The downloaded store cannot start with this UNI environment: $($check.Lines -join ' ')"
        }
    }

    function Write-Shim([string]$file, [string]$text) {
        Invoke-WithRetry "Writing $file" { [IO.File]::WriteAllText($file, $text, [Text.Encoding]::ASCII) } 3
    }

    function Save-Shortcut([string]$file, [string]$target, [string]$arguments, [string]$folder, [string]$icon) {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($file)
        $link.TargetPath = $target
        $link.Arguments = $arguments
        $link.WorkingDirectory = $folder
        if ($icon) { $link.IconLocation = $icon }
        $link.Description = 'Sunshine Store: winget, the Microsoft Store and Flatpak in one place'
        $link.Save()
    }

    function New-StartMenuEntry([string]$pythonw) {
        # APPDATA is also the portable/test override; the API path can point at the
        # host profile when the installer is running under a temporary user folder.
        $programs = ''
        if ($env:APPDATA -and [IO.Path]::IsPathRooted($env:APPDATA)) {
            $programs = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
        }
        if (-not $programs) { $programs = [Environment]::GetFolderPath('Programs', 'DoNotVerify') }
        [void][IO.Directory]::CreateDirectory($programs)
        $final = Join-Path $programs 'Sunshine Store.lnk'
        $icon = Join-Path $app 'sunshine-store.ico'
        if (-not (Test-Path -LiteralPath $icon)) { $icon = '' }
        try {
            Save-Shortcut $final $pythonw "`"$(Join-Path $app 'app.py')`"" $app $icon
            # It can also succeed and silently turn such characters into question marks.
            $written = (New-Object -ComObject WScript.Shell).CreateShortcut($final)
            if ($written.TargetPath -ne $pythonw -or $written.Arguments -ne "`"$(Join-Path $app 'app.py')`"") { throw 'the shortcut was not saved correctly' }
        } catch {
            # WScript.Shell fails on characters outside the system code page, which a user name
            # can contain. Build it under an ASCII path with %LOCALAPPDATA%, then move it.
            Write-Log "shortcut, first way failed: $_"
            $temporary = Join-Path $env:PUBLIC "sunshine-store-$id.lnk"
            $local = "$env:LOCALAPPDATA".TrimEnd('\')
            $portable = {
                param([string]$path)
                if ($local -and $path.StartsWith("$local\", [StringComparison]::OrdinalIgnoreCase)) { return '%LOCALAPPDATA%' + $path.Substring($local.Length) }
                $path
            }
            try {
                # WScript.Shell rejects the characters themselves, so every field stays ASCII.
                $fallbackIcon = ''
                if ($icon) { $fallbackIcon = & $portable $icon }
                Save-Shortcut $temporary (& $portable $pythonw) 'app.py' (& $portable $app) $fallbackIcon
                $written = (New-Object -ComObject WScript.Shell).CreateShortcut($temporary)
                if ([Environment]::ExpandEnvironmentVariables($written.TargetPath) -ne $pythonw) { throw 'the fallback shortcut was not saved correctly' }
                if (Test-Path -LiteralPath $final) { [IO.File]::Delete($final) }
                [IO.File]::Move($temporary, $final)
            } finally {
                if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
            }
        }
    }

    $savedRef = $env:UNI_REF
    $savedExtras = $env:UNI_EXTRA_PACKAGES
    $savedCheck = $env:UNI_ENGINE_CHECK
    $saved = @{}
    try {
        [void][IO.Directory]::CreateDirectory($storeRoot)
        if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -gt 1MB) { Move-Item -LiteralPath $log -Destination "$log.old" -Force }
        Write-Log "---- Sunshine Store installer, PowerShell $($PSVersionTable.PSVersion), SUNSTORE_REF '$storeRef', UNI_REF '$uniRef'"

        # Settings from other Python projects must not leak into this installation.
        foreach ($name in 'PYTHONHOME', 'PYTHONPATH', 'PYTHONUTF8', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER') {
            $saved[$name] = [Environment]::GetEnvironmentVariable($name)
            Remove-Item -LiteralPath "env:$name" -ErrorAction SilentlyContinue
        }
        $env:PYTHONUTF8 = '1'
        $env:PIP_USER = '0'

        Write-Step 'Checking that Sunshine Store and uni are not running'
        Wait-NothingRunning

        # Everything of the store is fetched and checked before anything installed is changed.
        Write-Step 'Downloading Sunshine Store'
        [void][IO.Directory]::CreateDirectory($work)
        if ($env:SUNSTORE_SOURCE) {
            $source = $env:SUNSTORE_SOURCE
            Test-StoreSource $source
        } else {
            if (-not $storeRef) {
                $storeRef = Resolve-StoreRef
                Write-Note "newest release: $storeRef"
            }
            $source = Get-StoreSource
        }
        Assert-NoDowngrade (Get-StoreVersion (Join-Path $app 'app.py')) (Get-StoreVersion (Join-Path $source 'src\app.py'))
        [void][IO.Directory]::CreateDirectory($staged)
        foreach ($file in @(Get-ChildItem -LiteralPath (Join-Path $source 'src') -Filter '*.py' -File)) {
            Copy-Item -LiteralPath $file.FullName -Destination $staged
        }
        $art = Join-Path $source 'src\art'
        if (Test-Path -LiteralPath $art) { Copy-Item -LiteralPath $art -Destination $staged -Recurse }
        Copy-Item -LiteralPath (Join-Path $source 'data\sunshine-store.png') -Destination $staged
        Copy-Item -LiteralPath (Join-Path $source 'LICENSE') -Destination $staged

        $checker = Join-Path $staged 'enginever.py'
        $minimum = Get-EngineMinimum $checker
        if ($minimum) { Write-Note "this store needs UNI $minimum or newer" }
        else { Write-Note 'this store release does not say which UNI it needs (no enginever.py)' }
        # Reject a damaged Store before changing UNI. This keeps a bad download from
        # replacing a working engine and also makes the later update transactional.
        Write-Step 'Checking the downloaded Store'
        $preflightPython = Join-Path $uniRoot 'venv\Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $preflightPython)) {
            $systemPython = Get-Command python -ErrorAction SilentlyContinue
            if ($systemPython) { $preflightPython = $systemPython.Source } else { $preflightPython = $null }
        }
        if ($preflightPython) {
            $probe = Invoke-Native $preflightPython @('-I', '-c', 'pass')
            if ($probe.Code -eq 0) {
                $check = Invoke-Native $preflightPython @('-m', 'compileall', '-q', $staged)
                if ($check.Code -ne 0) { throw "The downloaded store is damaged: $($check.Lines -join [Environment]::NewLine)" }
            } else {
                Write-Note 'The existing Python is unusable; UNI will repair it before the Store is switched.'
            }
        } else {
            Write-Note 'No Python is available for an early syntax check; UNI will provide one before the Store is switched.'
        }

        $python = Join-Path $uniRoot 'venv\Scripts\python.exe'
        $pythonw = Join-Path $uniRoot 'venv\Scripts\pythonw.exe'
        $needsUni = -not (Test-Path -LiteralPath $python) -or [bool]$env:UNI_SOURCE -or [bool]$env:UNI_REF
        if (-not $needsUni -and -not $env:UNI_SOURCE -and -not $env:UNI_REF) {
            try {
                if ($minimum) { Test-EngineVersion $python $checker $minimum }
                if (-not (Test-Qt $python)) { throw 'PyQt6 is not usable' }
                $textual = Invoke-Native $python @('-I', '-c', 'import textual')
                if ($textual.Code -ne 0) { throw 'Textual is not usable' }
                Write-Note 'The existing UNI environment is usable; keeping it for this Store update.'
            } catch {
                Write-Note "The existing UNI environment needs repair: $_"
                $needsUni = $true
            }
        }
        if ($needsUni) {
            # UNI builds its new environment with PyQt6 in it and switches only when everything works.
            if (-not $env:UNI_SOURCE -and -not $uniRef) {
                Write-Step 'Choosing the UNI release'
                $uniRef = Resolve-UniRef $minimum
                Write-Note "UNI release: $uniRef"
            }
            Write-Step 'Installing UNI, the package manager the store is built on'
            $uniInstaller = Get-UniInstaller
            $env:UNI_EXTRA_PACKAGES = 'PyQt6 textual'    # the window and the terminal interface
            $env:UNI_ENGINE_CHECK = $null
            if ($minimum) { $env:UNI_ENGINE_CHECK = $checker }
            if (-not $env:UNI_SOURCE) { $env:UNI_REF = $uniRef }
            # What the script says it can do decides, not its version number.
            if ($uniInstaller -match '(?m)^# uni-installer-features:[^\r\n]*\bengine-check\b') {
                Invoke-Expression $uniInstaller
            } else {
                Install-WithOlderInstaller $uniInstaller
            }
            if (-not (Test-Path -LiteralPath $python)) { throw 'UNI was not installed, so the store cannot be installed either.' }
        }
        if ($minimum) {
            Write-Step 'Checking the UNI version'
            Test-EngineVersion $python $checker $minimum
        }

        Write-Step 'Checking the interface toolkit (PyQt6)'
        if (-not (Test-Qt $python)) {
            # Only with an older UNI installer, which does not know UNI_EXTRA_PACKAGES.
            Write-Step 'Installing the interface toolkit (PyQt6)'
            Invoke-WithRetry 'Installing PyQt6' {
                $pip = Invoke-Native $python @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--no-input',
                    '--retries', '10', '--timeout', '60', '--prefer-binary', '--only-binary', 'PyQt6,PyQt6-Qt6,PyQt6-sip', '--cache-dir', (Join-Path $uniRoot 'pip-cache'), '--upgrade', 'PyQt6')
                if ($pip.Code -ne 0) { throw "pip could not install PyQt6: $(@($pip.Lines | Select-Object -Last 8) -join ' ')" }
            } 3
            if (-not (Test-Qt $python)) { throw 'PyQt6 was installed but cannot be loaded. Installing the Microsoft Visual C++ Redistributable may help.' }
        }

        Write-Step 'Installing Sunshine Store'
        $check = Invoke-Native $python @('-m', 'compileall', '-q', $staged)
        if ($check.Code -ne 0) { throw "The downloaded store is damaged: $($check.Lines -join [Environment]::NewLine)" }
        $iconCode = "from PyQt6.QtGui import QImage; import sys; sys.exit(0 if QImage(sys.argv[1]).save(sys.argv[2], 'ICO') else 1)"
        $made = Invoke-Native $python @('-c', $iconCode, (Join-Path $staged 'sunshine-store.png'), (Join-Path $staged 'sunshine-store.ico'))
        if ($made.Code -ne 0) { Write-Note 'The icon could not be made; the shortcut will have the Python icon.' }

        Wait-NothingRunning
        $hadApp = Test-Path -LiteralPath $app
        $shimPaths = @(
            (Join-Path $uniRoot 'bin\sunshine-store.cmd'),
            (Join-Path $uniRoot 'bin\sunshine-store-tui.cmd'))
        $oldShims = @{}
        foreach ($shimPath in $shimPaths) {
            if (Test-Path -LiteralPath $shimPath) {
                $oldShims[$shimPath] = [IO.File]::ReadAllBytes($shimPath)
            } else {
                $oldShims[$shimPath] = $null
            }
        }
        function Restore-StoreShims {
            foreach ($shimPath in $shimPaths) {
                try {
                    if ($null -eq $oldShims[$shimPath]) {
                        if (Test-Path -LiteralPath $shimPath) { Remove-Item -LiteralPath $shimPath -Force }
                    } else {
                        [IO.File]::WriteAllBytes($shimPath, $oldShims[$shimPath])
                    }
                } catch { Write-Log "could not restore $shimPath`: $_" }
            }
        }
        if ($hadApp) { Move-Folder $app $previous }
        try {
            Move-Folder $staged $app
            $shim = "@echo off`r`nstart `"`" `"%~dp0..\venv\Scripts\pythonw.exe`" `"%LOCALAPPDATA%\sunshine-store\app\app.py`" %*`r`n"
            Write-Shim $shimPaths[0] $shim
            if (Test-Path -LiteralPath (Join-Path $app 'tui.py')) {
                $tui = "@echo off`r`n`"%~dp0..\venv\Scripts\python.exe`" `"%LOCALAPPDATA%\sunshine-store\app\tui.py`" %*`r`n"
            } else {    # releases up to 0.9: the terminal store was still part of UNI
                $tui = "@echo off`r`n`"%~dp0..\venv\Scripts\uni.exe`" store %*`r`n"
            }
            Write-Shim $shimPaths[1] $tui
            Test-StoreRuntime $python $app
        } catch {
            Restore-StoreShims
            if ($hadApp) {
                if (Test-Path -LiteralPath $app) { Remove-Quietly $app }
                try { Move-Folder $previous $app } catch {
                    Write-Log "could not restore the previous Store: $_"
                    throw "The update failed and the previous Store could not be restored. It remains at $previous. ($_)."
                }
            }
            throw
        }
        $state.Committed = $true
        if ($state.Older) {
            # The environment set aside, or the one the junction pointed to, is not needed now.
            foreach ($old in @(Get-ChildItem -LiteralPath $uniRoot -Directory -Force | Where-Object { $_.Name -match '^v-(old-)?[0-9a-f]{6}$' })) {
                Remove-Quietly $old.FullName
            }
        }

        try {
            New-StartMenuEntry $pythonw
        } catch {
            Write-Warning "The Start menu entry could not be created ($_). Start the store with the command: sunshine-store"
            Write-Log "WARNING: no Start menu entry: $_"
        }

        try {
            Register-UpdateCheck $pythonw
        } catch {
            Write-Warning "The daily update check could not be set up ($_). The store still looks when it starts."
            Write-Log "WARNING: no update check task: $_"
        }

        Write-Host ''
        Write-Host 'In a terminal, the whole store is also:  sunshine-store-tui'
        Write-Host 'Sunshine Store is installed. Open it from the Start menu, or type:  sunshine-store'
        Write-Log 'finished successfully'
        $global:LASTEXITCODE = 0
    } catch {
        $problem = "$($_.Exception.Message)"
        Write-Log "FAILED at step '$($state.Step)': $problem"
        Write-Log "$($_.ScriptStackTrace)"
        $outcome = 'The previously installed store, if there was one, was left in place.'
        if ($state.Committed) { $outcome = 'The new version is installed, but setup did not finish.' }
        throw "Sunshine Store installation failed at step '$($state.Step)': $problem`n$outcome`nLog: $log"
    } finally {
        # Set-Item with an empty value removes the variable.
        foreach ($name in @($saved.Keys)) { Set-Item -LiteralPath "env:$name" -Value $saved[$name] }
        $env:UNI_REF = $savedRef
        $env:UNI_EXTRA_PACKAGES = $savedExtras
        $env:UNI_ENGINE_CHECK = $savedCheck
        # In "finally" so that pressing Ctrl+C also puts the previous installation back.
        if ($state.Older -and -not $state.Committed) { Restore-UniEnvironment $state.Older }
        if (Test-Path -LiteralPath $work) { Remove-Quietly $work }
        if (Test-Path -LiteralPath $staged) { Remove-Quietly $staged }
        # Old copies are removed only while the current one is in place.
        if (Test-Path -LiteralPath (Join-Path $app 'app.py')) {
            foreach ($old in @(Get-ChildItem -LiteralPath $storeRoot -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^app-(old|new)-[0-9a-f]{6}$' })) {
                Remove-Quietly $old.FullName
            }
        }
    }
}
