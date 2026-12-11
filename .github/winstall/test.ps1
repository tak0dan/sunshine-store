# CI tests for the Windows installers and uninstallers. One scenario per fresh runner:
#   .\.github\winstall\test.ps1 -Scenario clean
# Needs UNI_SOURCE and SUNSTORE_SOURCE (local checkouts). The workflow also sets ENGINE_KIND,
# ENGINE_TAG (the UNI release under test) and UNI_RELEASED (the unmodified checkout of the oldest
# release the store accepts, with whatever installer it was released with). It changes the machine,
# so it refuses to run outside GitHub Actions. Every failed assertion throws, which fails the job.
param([Parameter(Mandatory = $true)][string]$Scenario)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'These tests delete and change things; they run only on a GitHub Actions runner.' }

# The matrix must really test the shell it names.
if ($env:EXPECT_SHELL -eq 'powershell' -and $PSVersionTable.PSVersion.Major -ne 5) { throw "expected Windows PowerShell 5.1, got $($PSVersionTable.PSVersion)" }
if ($env:EXPECT_SHELL -eq 'pwsh' -and $PSVersionTable.PSVersion.Major -lt 7) { throw "expected PowerShell 7, got $($PSVersionTable.PSVersion)" }
Write-Host "PowerShell $($PSVersionTable.PSVersion), scenario $Scenario"

$shellExe = (Get-Process -Id $PID).Path
$uniSource = $env:UNI_SOURCE
$storeSource = $env:SUNSTORE_SOURCE
foreach ($folder in $uniSource, $storeSource) { if (-not $folder -or -not (Test-Path -LiteralPath $folder)) { throw "source folder missing: '$folder'" } }
$scripts = @(
    (Join-Path $uniSource 'install.ps1'), (Join-Path $uniSource 'uninstall.ps1'),
    (Join-Path $storeSource 'install.ps1'), (Join-Path $storeSource 'uninstall.ps1'))
$env:NO_COLOR = '1'
$env:UNI_CLOSE_WAIT = '0'

function Set-Paths {
    $script:uniRoot = Join-Path $env:LOCALAPPDATA 'uni'
    $script:venv = Join-Path $uniRoot 'venv'
    $script:bin = Join-Path $uniRoot 'bin'
    $script:storeRoot = Join-Path $env:LOCALAPPDATA 'sunshine-store'
    $script:app = Join-Path $storeRoot 'app'
    $script:uniLog = Join-Path $uniRoot 'install.log'
    $script:storeLog = Join-Path $storeRoot 'install.log'
    $programs = ''
    if ($env:APPDATA -and [IO.Path]::IsPathRooted($env:APPDATA)) {
        $programs = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    }
    if (-not $programs) { $programs = [Environment]::GetFolderPath('Programs', 'DoNotVerify') }
    $script:shortcut = Join-Path $programs 'Sunshine Store.lnk'
}
Set-Paths

function Assert([bool]$ok, [string]$what) {
    if (-not $ok) { throw "ASSERTION FAILED: $what" }
    Write-Host "  ok: $what"
}

function Invoke-Quiet([string]$exe, [string[]]$arguments) {
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = $null
    $out = @(& $exe @arguments 2>&1 | ForEach-Object { "$_" })
    return @{ Code = $global:LASTEXITCODE; Text = ($out -join "`n") }
}

# Runs a script the way users do (its text piped to Invoke-Expression), in a child of this shell.
function Invoke-Child([string]$command) {
    $result = Invoke-Quiet $shellExe @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $command)
    Write-Host $result.Text
    return $result
}
function Get-RunLine([string]$file) { return "Get-Content -Raw -LiteralPath '$($file.Replace("'", "''"))' | Invoke-Expression" }
function Invoke-Script([string]$file) {
    Write-Host "---- running $file"
    return Invoke-Child (Get-RunLine $file)
}
# The scripts come from the real checkouts even when a test points *_SOURCE somewhere broken.
function Install-Uni { return Invoke-Script (Join-Path $uniSource 'install.ps1') }
function Install-Store { return Invoke-Script (Join-Path $storeSource 'install.ps1') }
function Uninstall-Uni { return Invoke-Script (Join-Path $uniSource 'uninstall.ps1') }
function Uninstall-Store { return Invoke-Script (Join-Path $storeSource 'uninstall.ps1') }

function Assert-Succeeds($result, [string]$what) { Assert ($result.Code -eq 0) "$what succeeds (exit $($result.Code))" }
function Assert-Fails($result, [string]$what) { Assert ($result.Code -ne 0) "$what fails (exit $($result.Code))" }

function Read-Log([string]$file) {
    Assert (Test-Path -LiteralPath $file) "log exists: $file"
    return (Get-Content -Raw -LiteralPath $file -Encoding UTF8)
}

function Get-VenvTarget {
    $item = Get-Item -LiteralPath $venv -Force
    Assert ([bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'uni\venv is a junction'
    return ("$($item.Target | Select-Object -First 1)" -replace '^\\\?\?\\', '').TrimEnd('\')
}

function Get-UserPath {
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment')
    $raw = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    $kind = ''
    if (@($key.GetValueNames()) -contains 'Path') { $kind = "$($key.GetValueKind('Path'))" }
    $key.Close()
    return @{ Entries = @($raw -split ';' | Where-Object { $_ }); Kind = $kind }
}

function Get-AppHash {
    return (@(Get-ChildItem -LiteralPath $app -File | Sort-Object Name | ForEach-Object { "$($_.Name)=$((Get-FileHash -LiteralPath $_.FullName).Hash)" }) -join ';')
}

function Get-StoreShimHash {
    return (@('sunshine-store.cmd', 'sunshine-store-tui.cmd' | ForEach-Object {
        $file = Join-Path $bin $_
        if (Test-Path -LiteralPath $file) { "$_=$((Get-FileHash -LiteralPath $file).Hash)" } else { "$_=<missing>" }
    }) -join ';')
}

function Get-EngineVersion {
    $r = Invoke-Quiet (Join-Path $venv 'Scripts\python.exe') @('-I', '-c', 'import uni; print(uni.__version__)')
    Assert ($r.Code -eq 0) "the installed uni reports its version: $($r.Text)"
    return $r.Text.Trim()
}

# Judged by the store's own enginever.py, so no version number is written in the tests.
function Assert-EngineEnough {
    $version = Get-EngineVersion
    $r = Invoke-Quiet (Join-Path $venv 'Scripts\python.exe') @('-I', '-B', "$storeSource\src\enginever.py", 'check', $version)
    Assert ($r.Code -eq 0) "uni $version is new enough for the store"
}

# A copy of the store that asks for another engine version.
function Copy-StoreWithMinimum([string]$minimum) {
    $copy = Join-Path $env:RUNNER_TEMP "store needs $minimum"
    Copy-Source $storeSource $copy
    $file = "$copy\src\enginever.py"
    $text = [IO.File]::ReadAllText($file) -replace '(?m)^MINIMUM = "[^"]*"', "MINIMUM = `"$minimum`""
    [IO.File]::WriteAllText($file, $text)
    Assert ($text.Contains("MINIMUM = `"$minimum`"")) "made a store that needs $minimum"
    return $copy
}

function Test-OlderInstaller([string]$folder) {
    return -not ((Get-Content -Raw -LiteralPath "$folder\install.ps1") -match '(?m)^# uni-installer-features:[^\r\n]*\bengine-check\b')
}

function Assert-UniWorks {
    Assert (Test-Path -LiteralPath (Join-Path $venv 'Scripts\python.exe')) 'venv python exists'
    foreach ($name in 'uni.cmd', 'sunstore.cmd') {
        $r = Invoke-Quiet (Join-Path $bin $name) @('--version')
        Assert ($r.Code -eq 0 -and $r.Text -match 'uni \d') "$name --version runs: $($r.Text)"
    }
}

function Assert-StoreWorks {
    foreach ($file in 'app.py', 'engine.py', 'sunshine-store.png', 'LICENSE') { Assert (Test-Path -LiteralPath (Join-Path $app $file)) "app\$file exists" }
    foreach ($file in 'sunshine-store.cmd', 'sunshine-store-tui.cmd') { Assert (Test-Path -LiteralPath (Join-Path $bin $file)) "bin\$file exists" }
    $r = Invoke-Quiet (Join-Path $venv 'Scripts\python.exe') @('-c', 'import sys; sys.path.insert(0, sys.argv[1]); from PyQt6.QtWidgets import QApplication; import engine', $app)
    Assert ($r.Code -eq 0) "PyQt6 and the app's engine import: $($r.Text)"
    $r = Invoke-Quiet (Join-Path $bin 'sunshine-store-tui.cmd') @('--help')
    Assert ($r.Code -eq 0) "sunshine-store-tui --help runs: $($r.Text)"
}

# -Older: the environment an older installer makes is a plain folder, not a junction.
function Assert-NoLeftovers([switch]$Older) {
    $versions = @(Get-ChildItem -LiteralPath $uniRoot -Directory -Force | Where-Object { $_.Name -like 'v-*' })
    if ($Older) {
        Assert (-not ((Get-Item -LiteralPath $venv -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) 'uni\venv is a plain folder'
        Assert ($versions.Count -eq 0) "no other environment folder is left: $($versions.Name -join ', ')"
    } else {
        $target = Get-VenvTarget
        Assert (Test-Path -LiteralPath $target) "junction target exists: $target"
        Assert ($versions.Count -eq 1) "exactly one environment folder, found: $($versions.Name -join ', ')"
    }
    Assert (-not (Test-Path -LiteralPath (Join-Path $uniRoot 'downloads'))) 'no downloads folder is left'
    if (Test-Path -LiteralPath $storeRoot) {
        $extra = @(Get-ChildItem -LiteralPath $storeRoot -Directory -Force | Where-Object { $_.Name -match '^app-(new|old)-' })
        Assert ($extra.Count -eq 0) "no staged or old app folder is left: $($extra.Name -join ', ')"
    }
}

function Assert-Installed([switch]$Store, [switch]$Older) {
    Assert-UniWorks
    Assert-NoLeftovers -Older:$Older
    $count = @((Get-UserPath).Entries | Where-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') -eq $bin }).Count
    Assert ($count -eq 1) "the user PATH has uni\bin exactly once (found $count)"
    if (-not $Older) { Assert ((Read-Log $uniLog) -match 'finished successfully') 'the uni log ends in success' }
    if ($Store) {
        Assert-EngineEnough
        Assert-StoreWorks
        Assert (Test-Path -LiteralPath $shortcut) 'Start menu shortcut exists'
        # Not WScript.Shell: it cannot read paths outside the system code page.
        $folder = (New-Object -ComObject Shell.Application).NameSpace([string](Split-Path $shortcut))
        $targetPath = [Environment]::ExpandEnvironmentVariables($folder.ParseName((Split-Path $shortcut -Leaf)).GetLink.Path)
        Assert ($targetPath -like '*\pythonw.exe' -and (Test-Path -LiteralPath $targetPath)) "shortcut target exists: $targetPath"
        Assert ((Read-Log $storeLog) -match 'finished successfully') 'the store log ends in success'
    }
}

# After a failed run: the same environment and app as before, and both still work.
function Assert-Unchanged([string]$target, [string]$appHash, [string]$shimHash = '') {
    Assert ((Get-VenvTarget) -eq $target) 'the environment was not replaced'
    Assert ((Get-AppHash) -eq $appHash) 'the app files are unchanged'
    if ($shimHash) { Assert ((Get-StoreShimHash) -eq $shimHash) 'the Store command shims are unchanged' }
    Assert-UniWorks
    Assert-StoreWorks
    Assert-NoLeftovers
}

function Assert-ClearFailure($result, [string]$log, [string]$stepPattern) {
    Assert-Fails $result 'the installer'
    $text = Read-Log $log
    # The log is appended to, so only the latest failure counts.
    $last = "$([regex]::Matches($text, 'FAILED at step [^\r\n]*') | Select-Object -Last 1)"
    Assert ($last -match "FAILED at step '$stepPattern") "the log names the failed step ($stepPattern): $last"
    # PowerShell wraps error text at the console width, so spaces and margins are removed first.
    Assert (($result.Text -replace '[\s|]', '') -match 'failedatstep.*Log:.*install\.log') 'the message names the step and the log file'
}

function Start-Sleeper([string]$exe, [string[]]$arguments, [string]$folder) {
    $options = @{ FilePath = $exe; ArgumentList = $arguments; PassThru = $true; WindowStyle = 'Hidden' }
    if ($folder) { $options.WorkingDirectory = $folder }
    $process = Start-Process @options
    Start-Sleep -Seconds 5
    Assert (-not $process.HasExited) "the helper process $($process.Id) is running"
    return $process
}
function Stop-Tree($process) {
    $null = Invoke-Quiet 'taskkill.exe' @('/PID', "$($process.Id)", '/T', '/F')
    Start-Sleep -Seconds 3
}

function Write-TestFile([string]$file, [string]$text) {
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $file))
    [IO.File]::WriteAllText($file, $text)
}

function Copy-Source([string]$from, [string]$to) {
    Copy-Item -LiteralPath $from -Destination $to -Recurse -Force
}

function Assert-ProgramGone {
    foreach ($path in $uniRoot, $storeRoot, $shortcut,
        (Join-Path $env:USERPROFILE '.cache\uni'), (Join-Path $env:USERPROFILE '.cache\sunshine-store'),
        (Join-Path $env:USERPROFILE '.local\state\uni')) {
        Assert (-not (Test-Path -LiteralPath $path)) "removed: $path"
    }
    $left = @(Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Force | Where-Object { $_.Name -match '^(uni|sunshine-store)(-removing-.*)?$' })
    Assert ($left.Count -eq 0) "nothing of ours is left in LOCALAPPDATA: $($left.Name -join ', ')"
    Assert (@((Get-UserPath).Entries | Where-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') -eq $bin }).Count -eq 0) 'no PATH entry is left'
    $environment = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment')
    Assert (@($environment.GetValueNames()) -notcontains 'UNI_ENV_REFRESH') 'no helper variable is left in the user environment'
    $environment.Close()
    $tasks = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { "$($_.Actions.Execute) $($_.Actions.Arguments)" -match 'sunshine-store|\\uni\\(venv|bin)' })
    Assert ($tasks.Count -eq 0) 'no scheduled task refers to uni'
}

# Makes every Python on this throw-away runner invisible, so that the installer must install it.
function Hide-Python {
    $uninstallKeys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
    # A registered 3.12 would put the python.org installer into "modify" mode.
    foreach ($entry in @(Get-ItemProperty $uninstallKeys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match '^Python 3\.12\.\d+ \((32|64)-bit\)$' -and $_.QuietUninstallString })) {
        Write-Host "uninstalling $($entry.DisplayName)"
        Start-Process -Wait -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList "/s /c `"$($entry.QuietUninstallString)`""
    }
    foreach ($key in 'HKCU:\Software\Python', 'HKLM:\SOFTWARE\Python', 'HKLM:\SOFTWARE\WOW6432Node\Python') {
        if (Test-Path $key) { Remove-Item $key -Recurse -Force }
    }
    $folders = @("$env:LOCALAPPDATA\Programs\Python", "$env:LOCALAPPDATA\Python", 'C:\hostedtoolcache\windows\Python', 'C:\hostedtoolcache\windows\PyPy')
    $folders += @(Get-Item "$env:ProgramFiles\Python3*", "$env:SystemDrive\Python3*" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    foreach ($folder in $folders) {
        if (Test-Path -LiteralPath $folder) { Write-Host "hiding $folder"; [IO.Directory]::Move($folder, "$folder.hidden") }
    }
    foreach ($launcher in "$env:SystemRoot\py.exe", "$env:SystemRoot\pyw.exe") {
        if (Test-Path -LiteralPath $launcher) { Move-Item -LiteralPath $launcher -Destination "$launcher.hidden" -Force }
    }
    $kept = @()
    foreach ($entry in ($env:Path -split ';' | Where-Object { $_ })) {
        $hasPython = $false
        foreach ($name in 'python.exe', 'python3.exe', 'py.exe', 'python.bat') {
            if (Test-Path -LiteralPath "$($entry.Trim('"').TrimEnd('\'))\$name") { $hasPython = $true }
        }
        if (-not $hasPython) { $kept += $entry }
    }
    $env:Path = $kept -join ';'
}

# Defines functions taken from a script, so they can be tested one at a time.
function Get-FunctionText([string]$file, [string[]]$names) {
    $errors = $null; $tokens = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$tokens, [ref]$errors)
    foreach ($name in $names) {
        $found = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true))
        Assert ($found.Count -eq 1) "function $name found in $file"
        $found[0].Extent.Text
    }
}

function Test-Throws([scriptblock]$action) { try { $null = & $action; return $false } catch { Write-Host "    (threw: $_)"; return $true } }

switch ($Scenario) {

    'static' {
        foreach ($file in $scripts) {
            $errors = $null; $tokens = $null
            $ast = [System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$tokens, [ref]$errors)
            foreach ($e in $errors) { Write-Host "line $($e.Extent.StartLineNumber): $($e.Message)" }
            Assert ($errors.Count -eq 0) "$file parses"
            Assert (@($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.ExitStatementAst] }, $true)).Count -eq 0) "$file never calls exit"
            Assert (@([IO.File]::ReadAllBytes($file) | Where-Object { $_ -gt 127 }).Count -eq 0) "$file is pure ASCII (no BOM)"
            $literal = @($tokens | Where-Object { $_.Kind -ne 'Comment' -and $_.Text -match '\bv\d+\.\d+|/main/|^.main.$' })
            Assert ($literal.Count -eq 0) "$file has no release or branch written into its code: $($literal.Text -join ' | ')"
        }
    }

    'units' {
        function Write-Log($text) { }
        function Write-Note($text) { Write-Host "    $text" }
        function Write-Step($text) { Write-Host "==> $text" }
        $installer = Join-Path $uniSource 'install.ps1'
        $pythonNeeds = @{ Minor = 11 }
        $pythonPreferredMinor = 13
        foreach ($text in Get-FunctionText $installer @('Invoke-Native', 'Invoke-WithRetry', 'Test-ZipHas', 'Remove-Tree', 'Test-Python', 'Get-PythonCandidate', 'Find-Python', 'Add-UserPath',
                'ConvertTo-Release', 'Compare-Release', 'Select-Release', 'Get-ApiTag', 'Get-GitTag', 'Resolve-DefaultRef', 'Get-RequiredPython')) {
            . ([scriptblock]::Create($text))
        }

        $script:calls = 0
        $value = Invoke-WithRetry 'test download' { $script:calls++; if ($script:calls -lt 3) { throw 'connection reset' }; 'done' }
        Assert ($value -eq 'done' -and $script:calls -eq 3) 'a transient failure is retried until it works'
        $script:calls = 0
        Assert (Test-Throws { Invoke-WithRetry 'test download' { $script:calls++; throw 'always' } 3 }) 'retries end with an error'
        Assert ($script:calls -eq 3) 'it tried exactly 3 times'

        $r = Invoke-Native "$env:SystemRoot\System32\cmd.exe" @('/c', 'echo oops 1>&2 & exit 0')
        Assert ($r.Code -eq 0 -and ($r.Lines -join '') -match 'oops') 'stderr output alone is not a failure'
        $r = Invoke-Native "$env:SystemRoot\System32\cmd.exe" @('/c', 'echo oops 1>&2 & exit 3')
        Assert ($r.Code -eq 3) 'the exit code is returned'

        $work = Join-Path $env:RUNNER_TEMP "zip-test"
        Write-TestFile "$work\in\top\pyproject.toml" ('x = 1' * 5000)
        Compress-Archive -Path "$work\in\top" -DestinationPath "$work\good.zip"
        Test-ZipHas "$work\good.zip" 'pyproject.toml'
        Assert $true 'a complete archive is accepted'
        $bytes = [IO.File]::ReadAllBytes("$work\good.zip")
        [IO.File]::WriteAllBytes("$work\partial.zip", [byte[]]$bytes[0..([int]($bytes.Length / 2))])
        Assert (Test-Throws { Test-ZipHas "$work\partial.zip" 'pyproject.toml' }) 'a partial archive is rejected'
        Assert (Test-Throws { Test-ZipHas "$work\good.zip" 'setup.py' }) 'an archive without the expected file is rejected'

        $pythons = @(Find-Python)
        Assert ($pythons.Count -ge 1) "Python is found: $($pythons -join ', ')"
        Assert (@($pythons | Where-Object { $_ -like '*\WindowsApps\*' }).Count -eq 0) 'no Microsoft Store Python is chosen'

        Write-TestFile "$work\outside\canary.txt" 'canary'
        Write-TestFile "$work\tree\file.txt" 'x'
        $null = New-Item -ItemType Junction -Path "$work\tree\link" -Value "$work\outside"
        Remove-Tree "$work\tree"
        Assert (-not (Test-Path -LiteralPath "$work\tree")) 'Remove-Tree removes the folder'
        Assert (Test-Path -LiteralPath "$work\outside\canary.txt") 'Remove-Tree does not follow a junction'

        # PATH entries with %VARIABLES% must stay unexpanded.
        $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
        $key.SetValue('Path', '%USERPROFILE%\keep-this', [Microsoft.Win32.RegistryValueKind]::ExpandString)
        $key.Close()
        Add-UserPath "$work\bin"
        Add-UserPath "$work\bin"
        $now = Get-UserPath
        Assert (($now.Entries -join ';') -eq "%USERPROFILE%\keep-this;$work\bin") "PATH is appended once and not expanded: $($now.Entries -join ';')"
        Assert ($now.Kind -eq 'ExpandString') 'PATH stays REG_EXPAND_SZ'

        Write-Host '### the tool installer chooses its release'
        $repository = 'tak0dan/UNI-pkg-manager'
        Assert ((Select-Release @('v0.9.0', 'v0.10.0', 'v0.10.0.1', 'v0.11.0rc1', 'v1.0.0-beta', 'v0.12.0.r3.gabc', 'nightly')) -eq 'v0.10.0.1') 'newest release: numeric order, patch counts, pre-releases ignored'
        Assert (@(Get-GitTag $repository).Count -ge 1) 'the real tag list can be read the way git reads it'
        Assert ((Get-RequiredPython $uniSource) -ge 11) 'the Python requirement is read from the source'
        Write-TestFile "$work\needs\pyproject.toml" "requires-python = `">=3.12`"`n"
        Assert ((Get-RequiredPython "$work\needs") -eq 12) 'a newer Python requirement is picked up'
        # Functions take precedence over cmdlets, so these stand in for the network.
        function Invoke-RestMethod { throw 'no API' }
        function Invoke-WebRequest { return New-Object PSObject -Property @{ Content = [Text.Encoding]::UTF8.GetBytes("aaa refs/tags/v0.9.0`naaa refs/tags/v0.10.0`naaa refs/tags/v0.10.0^{}`n") } }
        Assert ((Resolve-DefaultRef) -eq 'v0.10.0') 'without the API the tags are read the git way'
        function Invoke-WebRequest { throw 'no network' }
        $venv = "$work\no venv"
        $message = ''
        try { $null = Resolve-DefaultRef } catch { $message = "$_" }
        Assert ($message -match 'UNI_REF') 'with no list and nothing installed it says what to set'
        Remove-Item -LiteralPath function:Invoke-RestMethod, function:Invoke-WebRequest

        Write-Host '### the store installer chooses the UNI release'
        foreach ($text in Get-FunctionText (Join-Path $storeSource 'install.ps1') @('ConvertTo-Release', 'Compare-Release', 'Select-Release', 'Get-ApiTag', 'Get-GitTag', 'Get-EngineMinimum', 'Resolve-UniRef')) {
            . ([scriptblock]::Create($text))
        }
        $uniRepository = $repository
        $python = $pythons[0]
        $checker = "$storeSource\src\enginever.py"
        $stated = "$(& $python -I -B $checker minimum)".Trim()
        Assert ((Get-EngineMinimum $checker) -eq $stated) "MINIMUM is read the same way as Python reads it: $stated"
        Assert ((Get-EngineMinimum "$work\absent.py") -eq '') 'a store without enginever.py states no minimum'
        $names = @('v0.4.0', 'v0.5.0', '0.9.0', 'v0.9.9', 'v0.10.0', 'v0.10.1', 'v0.11.0rc1', 'v0.12.0.r3.gabc', 'v2.0.0-beta', 'nightly', 'V3.0', 'v7')
        $source = [IO.File]::ReadAllText($checker)
        foreach ($minimum in '0.5.0', 'v0.5.0', '0.9.9', '0.10', '0.10.1', '0.10.2', '0.10.0rc1', '0.10.0.r20.g61761e8', '99.0') {
            [IO.File]::WriteAllText("$work\enginever_copy.py", ($source -replace '(?m)^MINIMUM = "[^"]*"', "MINIMUM = `"$minimum`""))
            $r = Invoke-Quiet $shellExe @('-NoProfile', '-Command', "'$($names -join ' ')' | & '$python' -I -B '$work\enginever_copy.py' pick 2>`$null")
            $theirs = $r.Text.Trim()
            $ours = "$(Select-Release $names $minimum)"
            Assert ($ours -eq $theirs) "minimum ${minimum}: installer picks '$ours', enginever.py picks '$theirs'"
        }
        function Invoke-RestMethod { throw 'no API' }
        function Invoke-WebRequest { return (New-Object PSObject -Property @{ Content = "aaaa refs/tags/v0.7.2`n bbbb refs/tags/v0.8.0`n cccc refs/tags/v0.8.0^{}`n" }) }
        Assert ((Resolve-UniRef '0.7.2') -eq 'v0.8.0') 'without the API the git listing chooses the newest release'
        function Invoke-WebRequest { throw 'no network' }
        Assert ((Resolve-UniRef '0.7.2') -eq 'v0.7.2') 'an unreadable list falls back to v<MINIMUM>'
        Assert ((Resolve-UniRef 'v0.7.2') -eq 'v0.7.2') 'without doubling the v'
        function Invoke-RestMethod { return , @((New-Object PSObject -Property @{ name = 'v0.9.0' }), (New-Object PSObject -Property @{ name = 'v0.10.0' }), (New-Object PSObject -Property @{ name = 'v0.11.0rc1' })) }
        Assert ((Resolve-UniRef '0.9.1') -eq 'v0.10.0') 'the newest release that is enough is chosen'
        Assert (Test-Throws { Resolve-UniRef '0.10.1' }) 'no release that is new enough is an error'
        Remove-Item -LiteralPath function:Invoke-RestMethod, function:Invoke-WebRequest

        foreach ($uninstaller in (Join-Path $uniSource 'uninstall.ps1'), (Join-Path $storeSource 'uninstall.ps1')) {
            foreach ($text in Get-FunctionText $uninstaller @('Get-FullName', 'Assert-Deletable', 'Test-Inside', 'Remove-Tree')) { . ([scriptblock]::Create($text)) }
            $local = $env:LOCALAPPDATA
            $name = '^(uni|sunshine-store)$'
            Assert-Deletable "$local\uni" @($local) $name
            Assert $true 'the real install folder is accepted'
            foreach ($bad in @(
                    @('', $local), @('C:\', 'C:\'), @('\', $local), @('uni', $local), @('C:\uni', 'C:\'), @("$local", $local),
                    @("$local\other", $local), @('C:\Windows\uni', $local), @("$local\uni\..\..\Roaming", $local), @("$local\uni", ''))) {
                Assert (Test-Throws { Assert-Deletable $bad[0] @($bad[1]) $name }) "refuses '$($bad[0])' with allowed folder '$($bad[1])'"
            }
            Write-TestFile "$work\keeping\config\mine.toml" 'mine'
            Write-TestFile "$work\keeping\junk\x.txt" 'x'
            $null = Remove-Tree "$work\keeping" @("$work\keeping\config")
            Assert (Test-Path -LiteralPath "$work\keeping\config\mine.toml") 'the uninstaller keeps listed folders'
            Assert (-not (Test-Path -LiteralPath "$work\keeping\junk")) 'and removes the rest'
        }
    }

    'clean' {
        Assert (-not (Test-Path -LiteralPath $uniRoot)) 'the runner starts without uni'
        Assert-Succeeds (Install-Store) 'a clean installation'
        Assert-Installed -Store
        $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
        Assert ($link.Arguments -eq "`"$app\app.py`"") "for an ordinary user name the shortcut has full paths: $($link.Arguments)"
    }

    'uni-only' {
        Assert-Succeeds (Install-Uni) 'installing uni alone'
        Assert-Installed
        Assert (-not (Test-Path -LiteralPath $storeRoot)) 'the store was not installed'
        Assert-Succeeds (Uninstall-Uni) 'uninstalling uni'
        Assert-ProgramGone
        Assert (Test-Path -LiteralPath "$env:USERPROFILE\.config\uni\config.toml") 'configuration is kept'
        Assert-Succeeds (Uninstall-Uni) 'uninstalling uni a second time'
    }

    'second-install' {
        Assert-Succeeds (Install-Store) 'the first installation'
        $config = "$env:USERPROFILE\.config\uni\config.toml"
        Add-Content -LiteralPath $config -Value '# keep-me'
        $first = Get-VenvTarget
        Assert-Succeeds (Install-Store) 'a second installation over the first'
        Assert-Installed -Store
        Assert ((Get-VenvTarget) -ne $first) 'a new environment is in use'
        Assert ((Get-Content -Raw -LiteralPath $config) -match '# keep-me') 'the configuration survived'
        Assert-Succeeds (Install-Uni) 'updating only uni while the store is installed'
        Assert-Installed -Store
    }

    'broken-venv' {
        Write-Host '### an old-style environment whose Python no longer exists'
        Write-TestFile "$venv\Scripts\python.exe" 'this is not a program'
        Write-TestFile "$venv\pyvenv.cfg" "home = C:\no\such\python`r`n"
        Assert-Succeeds (Install-Store) 'installing over a broken environment'
        Assert-Installed -Store

        Write-Host '### the base Python of the environment was removed or upgraded'
        $cfg = Join-Path (Get-VenvTarget) 'pyvenv.cfg'
        (Get-Content -LiteralPath $cfg) -replace '^home\s*=.*', 'home = C:\no\such\python' | Set-Content -LiteralPath $cfg
        Assert ((Invoke-Quiet "$venv\Scripts\python.exe" @('-c', 'pass')).Code -ne 0) 'the environment is now broken'
        Assert-Succeeds (Install-Store) 'repairing it'
        Assert-Installed -Store

        Write-Host '### pip is missing (an interrupted installation)'
        Remove-Item -LiteralPath (Join-Path (Get-VenvTarget) 'Lib\site-packages\pip') -Recurse -Force
        Assert-Succeeds (Install-Store) 'repairing it'
        Assert-Installed -Store

        Write-Host '### the junction points to a folder that is gone'
        [IO.Directory]::Delete((Get-VenvTarget), $true)
        Assert-Succeeds (Install-Store) 'repairing it'
        Assert-Installed -Store

        Write-Host '### a healthy old-style environment (what the previous installer made) is replaced'
        [IO.Directory]::Delete($venv, $false)
        $python = (Get-Command python).Source
        Assert ((Invoke-Quiet $python @('-m', 'venv', $venv)).Code -eq 0) 'made an old-style environment'
        Assert-Succeeds (Install-Store) 'upgrading it'
        Assert-Installed -Store
    }

    'running' {
        Assert-Succeeds (Install-Store) 'the first installation'
        $target = Get-VenvTarget
        $hash = Get-AppHash
        $sleeper = Start-Sleeper "$venv\Scripts\python.exe" @('-c', '"import time; time.sleep(900)"') ''
        $env:UNI_NO_FORCE_CLOSE = '1'          # the refusal: nothing is closed for the person
        try {
            $r = Install-Store
            Assert-ClearFailure $r $storeLog 'Checking that'
            Assert ((Read-Log $storeLog) -match "Close these programs.*process $($sleeper.Id)\b") 'it says which program to close'
            Assert-Unchanged $target $hash
            Assert-Fails (Install-Uni) 'installing uni while its Python is running'
            Assert-Unchanged $target $hash
            Assert-Fails (Uninstall-Store) 'uninstalling while it is running'
            Assert-Unchanged $target $hash
            Assert (Test-Path -LiteralPath $shortcut) 'the shortcut is still there'
        } finally {
            Stop-Tree $sleeper
            Remove-Item Env:\UNI_NO_FORCE_CLOSE -ErrorAction SilentlyContinue
        }
        Assert-Succeeds (Install-Store) 'installing after the program was closed'
        Assert-Installed -Store

        Write-Host '### the installer waits when asked to, and continues once the program closes'
        $env:UNI_CLOSE_WAIT = '300'
        $sleeper = Start-Sleeper "$venv\Scripts\python.exe" @('-c', '"import time; time.sleep(30)"') ''
        Assert-Succeeds (Install-Store) 'installing while waiting for the program to close'
        Assert ((Read-Log $storeLog) -match 'Please close:') 'it asked to close the program'
        Assert-Installed -Store

        Write-Host '### after the wait, the installer closes our own program itself'
        $env:UNI_CLOSE_WAIT = '0'
        $sleeper = Start-Sleeper "$venv\Scripts\python.exe" @('-c', '"import time; time.sleep(900)"') ''
        try {
            Assert-Succeeds (Install-Store) 'installing while the program keeps running'
            Assert ((Read-Log $storeLog) -match "Closing:.*process $($sleeper.Id)\b") 'it says which program it closed'
            Assert $sleeper.HasExited 'the program was closed'
            Assert-Installed -Store
        } finally {
            Stop-Tree $sleeper
        }
    }

    'locked-folder' {
        # No uni process at all, only another program standing in the app folder.
        Assert-Succeeds (Install-Store) 'the first installation'
        $hash = Get-AppHash
        $holder = Start-Sleeper $shellExe @('-NoProfile', '-Command', '"Start-Sleep -Seconds 900"') $app
        try {
            Assert-ClearFailure (Install-Store) $storeLog 'Installing Sunshine Store'
            Assert ((Get-AppHash) -eq $hash) 'the old app is complete'
            Assert-UniWorks
            Assert-StoreWorks
            Assert-NoLeftovers
            Assert-Fails (Uninstall-Store) 'uninstalling with a folder in use'
            Assert ((Get-AppHash) -eq $hash) 'the uninstaller removed nothing from the app'
            Assert-UniWorks
            Assert-StoreWorks
        } finally {
            Stop-Tree $holder
        }
        Assert-Succeeds (Uninstall-Store) 'uninstalling afterwards'
        Assert-ProgramGone
    }

    'failed-update' {
        Assert-Succeeds (Install-Store) 'the first installation'
        $target = Get-VenvTarget
        $hash = Get-AppHash
        $shimHash = Get-StoreShimHash

        Write-Host '### pip fails'
        $broken = Join-Path $env:RUNNER_TEMP 'broken uni'
        Copy-Source $uniSource $broken
        [IO.File]::WriteAllText("$broken\pyproject.toml", 'this is not [ toml')
        $env:UNI_SOURCE = $broken
        Assert-ClearFailure (Install-Store) $storeLog 'Installing UNI'
        Assert ((Read-Log $uniLog) -match "FAILED at step 'Installing uni into") 'the uni log names its step'
        Assert-Unchanged $target $hash $shimHash

        Write-Host '### a failing installer must not close the window it runs in'
        $r = Invoke-Child "try { $(Get-RunLine "$broken\install.ps1") } catch { 'CAUGHT' }; 'WINDOW-STILL-OPEN'"
        Assert ($r.Text -match 'CAUGHT' -and $r.Text -match 'WINDOW-STILL-OPEN') 'irm | iex failure leaves the session running'
        Assert-Unchanged $target $hash $shimHash
        $env:UNI_SOURCE = $uniSource

        Write-Host '### the store source is wrong'
        $empty = Join-Path $env:RUNNER_TEMP 'empty store'
        [void][IO.Directory]::CreateDirectory($empty)
        $env:SUNSTORE_SOURCE = $empty
        Assert-ClearFailure (Install-Store) $storeLog 'Downloading Sunshine Store'
        Assert-Unchanged $target $hash $shimHash

        Write-Host '### the download does not exist'
        $env:SUNSTORE_SOURCE = $null
        $env:SUNSTORE_REF = 'no-such-ref-for-this-test'
        Assert-ClearFailure (Install-Store) $storeLog 'Downloading Sunshine Store'
        Assert-Unchanged $target $hash $shimHash
        $env:SUNSTORE_REF = $null
        $env:SUNSTORE_SOURCE = $storeSource
        $env:UNI_SOURCE = $null
        $env:UNI_REF = 'no-such-ref-for-this-test'
        Assert-ClearFailure (Invoke-Script "$uniSource\install.ps1") $uniLog 'Downloading uni'
        Assert-Unchanged $target $hash $shimHash
        $env:UNI_REF = $null
        $env:UNI_SOURCE = $uniSource

        Write-Host '### the store download is damaged (rejected before uni is updated)'
        $damaged = Join-Path $env:RUNNER_TEMP 'damaged store'
        Copy-Source $storeSource $damaged
        Add-Content -LiteralPath "$damaged\src\app.py" -Value 'def broken(:'
        $env:SUNSTORE_SOURCE = $damaged
        Assert-ClearFailure (Install-Store) $storeLog 'Checking the downloaded Store'
        Assert ((Get-AppHash) -eq $hash) 'the old app is still in place'
        Assert ((Get-StoreShimHash) -eq $shimHash) 'the old Store command shims are still in place'
        Assert-UniWorks
        Assert-StoreWorks
        Assert-NoLeftovers
        $env:SUNSTORE_SOURCE = $storeSource
    }

    'scan-fails' {
        # uni refuses to scan with a settings file it cannot read: a real failing scan.
        $config = "$env:USERPROFILE\.config\uni\config.toml"
        Write-TestFile $config 'this is [ not toml'
        $r = Invoke-Child "$(Get-RunLine "$storeSource\install.ps1"); 'LASTEXIT=' + `$LASTEXITCODE"
        Assert-Succeeds $r 'installing when the scan fails'
        Assert ($r.Text -match 'LASTEXIT=0') 'no failing exit code is left behind'
        Assert ((Read-Log $uniLog) -match 'WARNING: the system scan failed') 'it is reported as a warning'
        Assert ((Get-Content -Raw -LiteralPath $config) -eq 'this is [ not toml') "the user's settings file is untouched"
        # Most uni commands need readable settings, so the broken file goes before the other checks.
        Remove-Item -LiteralPath $config
        Assert-Installed -Store
    }

    'uninstall' {
        $pathBefore = Get-UserPath
        Assert-Succeeds (Install-Store) 'the installation'
        $null = Invoke-Quiet "$bin\uni.cmd" @('detect')

        Assert-Fails (Uninstall-Uni) 'removing only uni while the store needs it'
        Assert-Installed -Store

        $kept = @(
            "$env:USERPROFILE\.config\uni\config.toml", "$env:USERPROFILE\.config\uni\packages.toml",
            "$env:USERPROFILE\.config\sunshine-store\config.json", "$env:USERPROFILE\.config\sunshine-store\profiles\mine.json",
            "$env:USERPROFILE\.local\share\sunshine-store\addons.json", "$env:USERPROFILE\Pictures\Sunshine Wallpapers\mine\a.png")
        foreach ($file in $kept) { if (-not (Test-Path -LiteralPath $file)) { Write-TestFile $file "user data $file" } }
        $before = @{}
        foreach ($file in $kept) { $before[$file] = (Get-FileHash -LiteralPath $file).Hash }
        foreach ($file in "$env:USERPROFILE\.cache\uni\repology\a.json", "$env:USERPROFILE\.cache\sunshine-store\index.db",
            "$env:USERPROFILE\.local\state\uni\queue.json", "$uniRoot\pip-cache\x") { Write-TestFile $file 'cache' }
        $oldTemp = Join-Path ([IO.Path]::GetTempPath()) ('sunshine-store-' + ('a' * 32))
        Write-TestFile "$oldTemp\store.zip" 'left by the old installer'
        # Things next to ours, and junctions pointing out of our folders, must survive.
        $neighbour = "$env:LOCALAPPDATA\uni-neighbour\file.txt"
        Write-TestFile $neighbour 'not ours'
        $outside = "$env:RUNNER_TEMP\outside\canary.txt"
        Write-TestFile $outside 'canary'
        $null = New-Item -ItemType Junction -Path "$uniRoot\link-out" -Value (Split-Path -Parent $outside)
        $null = New-Item -ItemType Junction -Path "$env:USERPROFILE\.cache\uni\link-out" -Value (Split-Path -Parent $outside)

        Assert-Succeeds (Uninstall-Store) 'uninstalling'
        Assert-ProgramGone
        Assert (-not (Test-Path -LiteralPath $oldTemp)) 'old temporary folders are removed'
        foreach ($file in $kept) { Assert ((Test-Path -LiteralPath $file) -and (Get-FileHash -LiteralPath $file).Hash -eq $before[$file]) "kept unchanged: $file" }
        Assert (Test-Path -LiteralPath $neighbour) 'a neighbouring folder is untouched'
        Assert (Test-Path -LiteralPath $outside) 'junctions were not followed'
        $pathAfter = Get-UserPath
        Assert (($pathAfter.Entries -join ';') -eq ($pathBefore.Entries -join ';')) 'the user PATH has the same entries as before'
        if ($pathBefore.Kind) { Assert ($pathAfter.Kind -eq $pathBefore.Kind) 'the PATH registry type is unchanged' }

        Assert-Succeeds (Uninstall-Store) 'uninstalling twice'
        Assert-Succeeds (Uninstall-Uni) "then uni's uninstaller"
        Assert-ProgramGone
        foreach ($file in $kept) { Assert (Test-Path -LiteralPath $file) "still kept: $file" }
    }

    'uninstall-partial' {
        Assert-Succeeds (Uninstall-Store) 'uninstalling when nothing is installed'
        Write-TestFile "$uniRoot\v-abc123\half\file" 'x'
        Write-TestFile "$uniRoot\bin\uni.cmd" 'x'
        $null = New-Item -ItemType Junction -Path $venv -Value "$uniRoot\v-abc123"
        [IO.Directory]::Delete("$uniRoot\v-abc123", $true)
        Assert-Succeeds (Uninstall-Uni) 'uninstalling a partial installation with a dangling junction'
        Assert-ProgramGone
        Write-TestFile "$storeRoot\app-new-abc123\app.py" 'x'
        Write-TestFile "$env:LOCALAPPDATA\uni-removing-abc123\file" 'x'
        Assert-Succeeds (Uninstall-Store) 'uninstalling leftovers of interrupted runs'
        Assert-ProgramGone

        Write-Host '### it refuses to work with unsafe folder variables'
        $real = $env:LOCALAPPDATA
        $rootCanary = "$env:SystemDrive\uni\canary.txt"
        Write-TestFile $rootCanary 'canary'
        foreach ($value in '', "$env:SystemDrive\", 'relative\folder') {
            $env:LOCALAPPDATA = $value
            Assert-Fails (Uninstall-Store) "uninstalling with LOCALAPPDATA='$value'"
            $env:LOCALAPPDATA = $real
            Assert (Test-Path -LiteralPath $rootCanary) 'nothing at the drive root was deleted'
        }
    }

    'nonascii' {
        # A user folder with spaces, Cyrillic (outside the usual Windows code page) and an umlaut.
        $name = 'Test User ' + [char]0x041C + [char]0x0438 + [char]0x043A + ' ' + [char]0x00FC
        $userFolder = Join-Path $env:RUNNER_TEMP $name
        $sources = Join-Path $userFolder 'my sources'
        [void][IO.Directory]::CreateDirectory($sources)
        Copy-Source $uniSource "$sources\uni src"
        Copy-Source $storeSource "$sources\store src"
        $env:USERPROFILE = $userFolder
        $env:LOCALAPPDATA = "$userFolder\AppData\Local"
        $env:APPDATA = "$userFolder\AppData\Roaming"
        $env:TEMP = "$userFolder\AppData\Local\Temp"
        $env:TMP = $env:TEMP
        foreach ($folder in $env:LOCALAPPDATA, $env:APPDATA, $env:TEMP) { [void][IO.Directory]::CreateDirectory($folder) }
        $env:UNI_SOURCE = "$sources\uni src"
        $env:SUNSTORE_SOURCE = "$sources\store src"
        $uniSource = $env:UNI_SOURCE
        $storeSource = $env:SUNSTORE_SOURCE
        Set-Paths
        Assert-Succeeds (Install-Store) 'installing under a non-ASCII user folder'
        Assert-Installed -Store
        Assert-Succeeds (Install-Store) 'installing again'
        Assert-Installed -Store
        Assert-Succeeds (Uninstall-Store) 'uninstalling'
        Assert-ProgramGone
    }

    'winget-fails' {
        $fake = Join-Path $env:RUNNER_TEMP 'fake winget'
        $calls = Join-Path $fake 'calls.txt'
        Write-TestFile "$fake\winget.cmd" "@echo off`r`necho %*>>`"%~dp0calls.txt`"`r`necho fake winget failure 1>&2`r`nexit /b 1`r`n"
        Hide-Python
        $env:Path = "$fake;$env:Path"
        Assert ((Get-Command winget).Source -eq "$fake\winget.cmd") 'the fake winget is first on PATH'
        Assert-Succeeds (Install-Store) 'installing with a failing winget and no Python'
        Assert (Test-Path -LiteralPath $calls) 'winget was called'
        $made = @(Get-Content -LiteralPath $calls)
        Assert (@($made | Where-Object { $_ -match '^install ' }).Count -eq 2) "winget install was tried twice: $($made -join ' / ')"
        Assert (@($made | Where-Object { $_ -match '^source update' }).Count -eq 1) 'its sources were updated in between'
        $log = Read-Log $uniLog
        Assert ($log -match 'winget failed again \(exit code 1\)') 'the exit code was checked'
        Assert ($log -match '==> Installing Python from python\.org') 'it fell back to python.org'
        Assert (Test-Path -LiteralPath "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe") 'Python 3.12 was installed for this user'
        Assert-Installed -Store
    }

    'engine' {
        # ENGINE_KIND is "minimum" or "newest"; UNI_SOURCE is that release with the installers under test.
        Assert ([bool]$env:ENGINE_TAG) "engine under test: $env:ENGINE_KIND, $env:ENGINE_TAG"
        Assert-Succeeds (Install-Store) 'installing with this engine from local sources'
        Assert-Installed -Store
        $declared = [regex]::Match((Get-Content -Raw -LiteralPath "$uniSource\uni\__init__.py"), '__version__ = "([^"]+)"').Groups[1].Value
        Assert ((Get-EngineVersion) -eq $declared) "the installed engine is the one under test ($declared)"
        $wanted = $env:ENGINE_TAG -replace '^v', ''

        Write-Host '### UNI_REF: the real download of that release, with the installer it was released with'
        $env:UNI_SOURCE = $null
        $env:UNI_REF = $env:ENGINE_TAG
        $r = Install-Store
        Assert-Succeeds $r "installing release $env:ENGINE_TAG"
        $older = -not ((Get-Item -LiteralPath $venv -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)
        if ($older) { Assert ((Read-Log $storeLog) -match 'has an older installer') 'the older installer was recognised' }
        Assert-Installed -Store -Older:$older
        Assert ((Get-EngineVersion) -eq $wanted) "UNI_REF won: version $wanted is installed"
        $env:UNI_REF = $null

        Write-Host '### no UNI_REF and no UNI_SOURCE: the store chooses'
        Assert-Succeeds (Install-Store) 'letting the store choose'
        $chosen = [regex]::Matches((Read-Log $storeLog), 'UNI release: (\S+)') | Select-Object -Last 1
        if (@($chosen).Count -eq 0) {
            Assert ((Read-Log $storeLog) -match 'keeping it for this Store update') 'it kept the usable existing UNI environment'
        } else {
            Assert ($chosen.Groups[1].Value) "it chose $($chosen.Groups[1].Value)"
        }
        $older = -not ((Get-Item -LiteralPath $venv -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)
        Assert-Installed -Store -Older:$older

        if ($env:ENGINE_KIND -eq 'newest') {
            Write-Host '### the tool installer alone, with nothing chosen'
            Assert-Succeeds (Invoke-Script "$uniSource\install.ps1") 'installing the newest uni'
            Assert ((Read-Log $uniLog) -match '==> Downloading uni v?\d') 'it found a release by itself'
            Assert-Installed -Store
        }
    }

    'engine-too-old' {
        Assert-Succeeds (Install-Store) 'the first installation'
        $target = Get-VenvTarget
        $hash = Get-AppHash
        $demanding = Copy-StoreWithMinimum '999.0.0'

        Write-Host '### local engine older than the store needs'
        $env:SUNSTORE_SOURCE = $demanding
        Assert-ClearFailure (Invoke-Script "$demanding\install.ps1") $storeLog 'Installing UNI'
        Assert ((Read-Log $uniLog) -match 'too old for Sunshine Store, which needs 999\.0\.0 or newer') 'the message says which version is needed'
        Assert-Unchanged $target $hash

        Write-Host '### no release is new enough'
        $env:UNI_SOURCE = $null
        Assert-Fails (Invoke-Script "$demanding\install.ps1") 'installing a store that is ahead of every release'
        Assert-Unchanged $target $hash
        $env:UNI_SOURCE = $uniSource

        Write-Host '### the store lags behind the engine: that must keep working'
        $modest = Copy-StoreWithMinimum '0.0.1'
        $env:SUNSTORE_SOURCE = $modest
        Assert-Succeeds (Invoke-Script "$modest\install.ps1") 'installing a store that asks for less'
        $env:SUNSTORE_SOURCE = $storeSource
        Assert-Installed -Store

        Write-Host '### installing uni alone must respect the installed store'
        $installed = "$app\enginever.py"
        [IO.File]::WriteAllText($installed, ([IO.File]::ReadAllText($installed) -replace '(?m)^MINIMUM = "[^"]*"', 'MINIMUM = "999.0.0"'))
        $target = Get-VenvTarget
        Assert-Fails (Install-Uni) 'installing a uni that is too old for the installed store'
        Assert ((Get-VenvTarget) -eq $target) 'the environment was not replaced'
        Assert-UniWorks
    }

    'older-installer' {
        Assert ([bool]$env:UNI_RELEASED) 'UNI_RELEASED is set'
        if (-not (Test-OlderInstaller $env:UNI_RELEASED)) {
            Write-Host '::notice::the oldest accepted UNI release already has the current installer; nothing to test'
            break
        }
        Assert-Succeeds (Install-Store) 'installing with the current installer'
        $target = Get-VenvTarget
        $hash = Get-AppHash

        Write-Host '### older installer, engine too old: everything is put back'
        $demanding = Copy-StoreWithMinimum '999.0.0'
        $env:UNI_SOURCE = $env:UNI_RELEASED
        $env:SUNSTORE_SOURCE = $demanding
        Assert-ClearFailure (Invoke-Script "$demanding\install.ps1") $storeLog 'Checking the UNI version'
        $env:SUNSTORE_SOURCE = $storeSource
        Assert-Unchanged $target $hash

        Write-Host '### older installer fails: everything is put back'
        $broken = Join-Path $env:RUNNER_TEMP 'broken released uni'
        Copy-Source $env:UNI_RELEASED $broken
        [IO.File]::WriteAllText("$broken\pyproject.toml", 'this is not [ toml')
        $env:UNI_SOURCE = $broken
        Assert-ClearFailure (Install-Store) $storeLog 'Installing UNI'
        Assert-Unchanged $target $hash

        Write-Host '### older installer succeeds'
        $env:UNI_SOURCE = $env:UNI_RELEASED
        Assert-Succeeds (Install-Store) 'installing with the older installer'
        Assert-Installed -Store -Older

        Write-Host '### failure over an environment the older installer made'
        $env:SUNSTORE_SOURCE = $demanding
        Assert-Fails (Invoke-Script "$demanding\install.ps1") 'a store that needs a newer engine'
        $env:SUNSTORE_SOURCE = $storeSource
        Assert ((Get-AppHash) -eq $hash) 'the app files are unchanged'
        Assert-UniWorks
        Assert-StoreWorks
        Assert-NoLeftovers -Older

        Write-Host '### older installer with a failing scan: only a warning'
        $config = "$env:USERPROFILE\.config\uni\config.toml"
        Write-TestFile $config 'this is [ not toml'
        Assert-Succeeds (Install-Store) 'installing when the scan fails'
        Assert ((Read-Log $storeLog) -match 'WARNING: the system scan failed') 'it is reported as a warning'
        Remove-Item -LiteralPath $config
        Assert-Installed -Store -Older

        Write-Host '### back to the current installer'
        $env:UNI_SOURCE = $uniSource
        Assert-Succeeds (Install-Store) 'installing with the current installer again'
        Assert-Installed -Store
        Assert-Succeeds (Uninstall-Store) 'uninstalling'
        Assert-ProgramGone
    }

    default { throw "unknown scenario '$Scenario'" }
}

Write-Host "PASSED: $Scenario"
$global:LASTEXITCODE = 0
