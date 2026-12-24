[CmdletBinding()]
param(
    [Parameter(Position = 0)][string]$Action = "install",
    [string]$Recomp = "",
    [string]$Data = "",
    [string]$Zip = "",
    [string]$ReleaseDir = "",
    [string]$Version = "latest",
    [string]$System = "",
    [switch]$SkipVersionCheck,
    [switch]$DryRun,
    [switch]$NoBuild
)

$ErrorActionPreference = "Stop"
$Prog = "install.ps1"
$RepoSlug = if ($env:D3RPC_REPO) { $env:D3RPC_REPO } else { "AbyssalEntity/D3RPC" }
$BaseUrl = if ($env:D3RPC_RELEASE_BASE_URL) { $env:D3RPC_RELEASE_BASE_URL } else { "https://github.com/$RepoSlug/releases" }
$script:SystemGiven = $PSBoundParameters.ContainsKey("System")
$script:VersionGiven = $PSBoundParameters.ContainsKey("Version")
$script:DataModule = ""
$script:DataModuleTemp = ""
$script:ZipSumVerified = $false
# -File sets $PSCommandPath. The one-line installer (irm ... | iex) does not: a
# failure there must return to the prompt, not close the whole PowerShell window.
$script:AsFile = -not [string]::IsNullOrEmpty($PSCommandPath)

trap {
    [Console]::Error.WriteLine("${Prog}: $($_.Exception.Message)")
    if ($script:AsFile) { exit 1 }
    return
}

function Fail([string]$Message) {
    throw $Message
}

function Say([string]$Message) {
    Write-Output $Message
}

function Warn([string]$Message) {
    [Console]::Error.WriteLine("${Prog}: warning: $Message")
}

function Get-Abs([string]$Path) {
    return [IO.Path]::GetFullPath($Path)
}

function Test-RecompFolder([string]$Dir) {
    if (-not (Test-Path -LiteralPath (Join-Path $Dir "src\recomp") -PathType Container)) { return $false }
    return ((Test-Path -LiteralPath (Join-Path $Dir "src\recomp\CMakeLists.txt")) -or
            (Test-Path -LiteralPath (Join-Path $Dir "src\recomp\src\mods\dev.cpp")))
}

function Test-RecompRelease([string]$Dir) {
    $rel = Join-Path $Dir "release.txt"
    if (-not (Test-Path -LiteralPath $rel -PathType Leaf)) { return $false }
    $first = Get-Content -LiteralPath $rel -TotalCount 1 -ErrorAction SilentlyContinue
    return ($first -match '^NSD3Recomp\s')
}

function Add-SearchRoot {
    param(
        [System.Collections.Generic.List[object]]$Roots,
        [System.Collections.Generic.List[string]]$Seen,
        [string]$Dir,
        [int]$Depth
    )
    if (-not $Dir) { return }
    if (-not (Test-Path -LiteralPath $Dir -PathType Container)) { return }
    $abs = $Dir
    try { $abs = (Resolve-Path -LiteralPath $Dir).Path } catch { return }
    $key = $abs.ToLowerInvariant()
    if ($Seen.Contains($key)) { return }
    [void]$Seen.Add($key)
    [void]$Roots.Add(@{ Path = $abs; Depth = $Depth })
}

function Add-RecompResult {
    param(
        [System.Collections.Generic.List[string]]$Found,
        [hashtable]$Seen,
        [string]$Dir
    )
    if (-not $Dir) { return }
    if (-not (Test-Path -LiteralPath $Dir -PathType Container)) { return }
    if (-not (Test-RecompFolder $Dir)) { return }
    if (-not (Test-RecompRelease $Dir)) { return }
    $abs = (Resolve-Path -LiteralPath $Dir).Path
    $key = $abs.ToLowerInvariant()
    if (-not $Seen.ContainsKey($key)) {
        $Seen[$key] = $true
        [void]$Found.Add($abs)
    }
}

function Get-SteamCommonRoots {
    $common = New-Object System.Collections.Generic.List[string]
    $seen = New-Object System.Collections.Generic.List[string]
    $bases = New-Object System.Collections.Generic.List[string]
    foreach ($key in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "HKLM:\SOFTWARE\Valve\Steam")) {
        $item = $null
        try { $item = Get-ItemProperty -Path $key -ErrorAction SilentlyContinue } catch { $item = $null }
        if ($item) {
            foreach ($name in @("SteamPath", "InstallPath")) {
                $value = $item.$name
                if ($value) {
                    $text = [string]$value
                    if (-not $seen.Contains($text.ToLowerInvariant())) {
                        [void]$seen.Add($text.ToLowerInvariant())
                        [void]$bases.Add($text)
                    }
                }
            }
        }
    }
    foreach ($base in @("C:\Program Files (x86)\Steam", "C:\Program Files\Steam")) {
        if (-not $seen.Contains($base.ToLowerInvariant())) {
            [void]$seen.Add($base.ToLowerInvariant())
            [void]$bases.Add($base)
        }
    }
    $seenLib = @{}
    foreach ($base in $bases) {
        if (-not $base) { continue }
        $folders = @($base)
        $vdf = Join-Path $base "steamapps\libraryfolders.vdf"
        if (Test-Path -LiteralPath $vdf -PathType Leaf) {
            try {
                foreach ($line in @(Get-Content -LiteralPath $vdf -ErrorAction SilentlyContinue)) {
                    if ($line -match '^\s*"path"\s+"([^"]+)"') {
                        $lib = $Matches[1].Replace('\\', '\')
                        if ($lib) { $folders += $lib }
                    }
                }
            } catch { }
        }
        foreach ($folder in $folders) {
            $dir = Join-Path $folder "steamapps\common"
            if (-not $dir) { continue }
            $key = $dir.ToLowerInvariant()
            if (-not $seenLib.ContainsKey($key)) {
                $seenLib[$key] = $true
                [void]$common.Add($dir)
            }
        }
    }
    return @($common)
}

function Find-Recomp {
    if ($Recomp) {
        if (-not (Test-Path -LiteralPath $Recomp -PathType Container)) { Fail "NSD3Recomp folder not found: $Recomp`nGive the folder that holds release.txt and src\recomp, for example -Recomp 'C:\path\to\NSD3Recomp'." }
        $script:Recomp = (Resolve-Path -LiteralPath $Recomp).Path
        if (-not (Test-RecompFolder $script:Recomp)) {
            Fail "not an NSD3Recomp folder (no src\recomp\CMakeLists.txt): $($script:Recomp)`nGive the direct NSD3Recomp folder with -Recomp 'C:\path\to\NSD3Recomp'."
        }
        Say "Using NSD3Recomp: $($script:Recomp)"
        return
    }
    Say "Finding NSD3Recomp..."
    $found = New-Object System.Collections.Generic.List[string]
    $foundSeen = @{}
    $here = ""
    if ($PWD) { $here = $PWD.Path }

    # The current folder and each parent: it is one of the likely places.
    $cur = $here
    for ($step = 0; $step -lt 12 -and $cur; $step++) {
        Add-RecompResult $found $foundSeen $cur
        $child = Join-Path $cur "NSD3Recomp"
        Add-RecompResult $found $foundSeen $child
        $parent = Split-Path -Parent $cur
        if (-not $parent -or $parent -eq $cur) { break }
        $cur = $parent
    }

    $roots = New-Object System.Collections.Generic.List[object]
    $seenRoots = New-Object System.Collections.Generic.List[string]
    if ($here) {
        $trimmed = $here.TrimEnd([char[]]@('\', '/'))
        $homeTrimmed = ""
        if ($HOME) { $homeTrimmed = ([string]$HOME).TrimEnd([char[]]@('\', '/')) }
        if ($trimmed -ieq $homeTrimmed) {
            # Do not scan an entire user profile. Look in likely folders below.
            Add-SearchRoot $roots $seenRoots $here 1
        } else {
            Add-SearchRoot $roots $seenRoots $here 4
        }
    }
    if ($HOME) {
        foreach ($name in @("Games", "games", "Desktop", "Documents", "Downloads")) {
            Add-SearchRoot $roots $seenRoots (Join-Path $HOME $name) 4
        }
    }
    if ($env:USERPROFILE) {
        foreach ($name in @("Games", "games")) {
            Add-SearchRoot $roots $seenRoots (Join-Path $env:USERPROFILE $name) 4
        }
    }
    if ($env:LOCALAPPDATA) {
        Add-SearchRoot $roots $seenRoots (Join-Path $env:LOCALAPPDATA "NSD3Recomp") 2
    }
    foreach ($steam in @(Get-SteamCommonRoots)) {
        Add-SearchRoot $roots $seenRoots $steam 4
    }
    foreach ($drive in @(Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue)) {
        if ($drive.Root) {
            Add-SearchRoot $roots $seenRoots (Join-Path $drive.Root "Games") 3
            Add-SearchRoot $roots $seenRoots (Join-Path $drive.Root "Recomp Library") 2
            Add-SearchRoot $roots $seenRoots (Join-Path $drive.Root "NSD3Recomp") 0
        }
    }

    foreach ($root in $roots) {
        try {
            $files = @(Get-ChildItem -LiteralPath $root.Path -Filter "release.txt" -Recurse -Depth $root.Depth -File -ErrorAction SilentlyContinue)
        } catch { $files = @() }
        foreach ($f in $files) {
            Add-RecompResult $found $foundSeen $f.DirectoryName
        }
    }
    if ($found.Count -eq 0) {
        Fail ("no NSD3Recomp folder found.`nRun this from the NSD3Recomp folder, or give it with -Recomp 'C:\path\to\NSD3Recomp'.`nLooked in the current folder and its parents, Games folders, Recomp Library, Desktop, Documents, Downloads and Steam folders.")
    }
    if ($found.Count -gt 1) {
        $list = ($found -join "`n  ")
        Fail ("several NSD3Recomp folders found:`n  $list`nChoose one with -Recomp 'C:\path\to\NSD3Recomp'.")
    }
    $script:Recomp = $found[0]
    Say "Found NSD3Recomp: $($script:Recomp)"
}

function Find-Python {
    if ($script:Recomp) {
        $bundled = Join-Path $script:Recomp "toolchain\python\python.exe"
        if (Test-Path -LiteralPath $bundled -PathType Leaf) { return $bundled }
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    $py = Get-Command "py" -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    return ""
}

function Get-LocalDataModule {
    if ($script:DataModule -and (Test-Path -LiteralPath $script:DataModule -PathType Leaf)) {
        return $script:DataModule
    }
    $candidates = @()
    if ($env:D3RPC_TOOLS_DIR) { $candidates += (Join-Path $env:D3RPC_TOOLS_DIR "d3_data.py") }
    if ($PSScriptRoot) { $candidates += (Join-Path $PSScriptRoot "d3_data.py") }
    if ($PWD) { $candidates += (Join-Path $PWD.Path "tools\d3_data.py") }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            $script:DataModule = $candidate
            return $candidate
        }
    }
    return ""
}

function Get-ModuleFromZip([string]$ZipPath) {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("d3rpc-data-" + [Guid]::NewGuid().ToString("N") + ".py")
    try {
        Add-Type -AssemblyName System.IO.Compression
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($ZipPath)
        try {
            $entry = $zip.GetEntry("D3RPC/tools/d3_data.py")
            if (-not $entry) { return "" }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $tmp, $true)
        } finally {
            $zip.Dispose()
        }
        return $tmp
    } catch {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
        return ""
    }
}

function Get-DataModule {
    $local = Get-LocalDataModule
    if ($local) { return $local }
    if ($script:ZipSumVerified -and $script:ZipPath) {
        $fromZip = Get-ModuleFromZip $script:ZipPath
        if ($fromZip) {
            $script:DataModule = $fromZip
            $script:DataModuleTemp = $fromZip
            return $fromZip
        }
    }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("d3rpc-data-" + [Guid]::NewGuid().ToString("N") + ".py")
    Fetch-Url ("https://raw.githubusercontent.com/$RepoSlug/main/tools/d3_data.py") $tmp
    $script:DataModule = $tmp
    $script:DataModuleTemp = $tmp
    return $tmp
}

function Test-DataFolder([string]$Dir) {
    if (Test-Path -LiteralPath (Join-Path $Dir "saves") -PathType Container) { return $true }
    return ((Test-Path -LiteralPath (Join-Path $Dir "build\CMakeCache.txt") -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path $Dir "build\d3") -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path $Dir "build\d3.exe") -PathType Leaf))
}

function Find-Data {
    if ($Data) {
        if (-not (Test-Path -LiteralPath $Data -PathType Container)) { Fail "data folder not found: $Data" }
        $resolved = (Resolve-Path -LiteralPath $Data).Path
        if (-not (Test-DataFolder $resolved)) {
            Fail "not a game data folder (no saves/ or setup build in it): $resolved"
        }
        $script:Data = $resolved
        return
    }
    $python = Find-Python
    if (-not $python) { Fail "Python 3 is needed to find the game data folder" }
    $module = Get-DataModule
    $argList = @()
    if ([IO.Path]::GetFileNameWithoutExtension($python) -eq "py") { $argList += "-3" }
    $argList += @($module, "find")
    if ($script:Recomp) { $argList += @("--recomp", $script:Recomp) }
    $argList += @("--action", $Action, "--data-flag=-Data", "--hint", "C:\path\to\data")
    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $python @argList 2>&1 | Out-String
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldPref
    }
    Clear-DataModuleTemp
    if ($code -ne 0) { Fail $out.Trim() }
    $script:Data = $out.Trim()
}

function Ensure-DataSaves([switch]$Report) {
    $saves = Join-Path $Data "saves"
    $made = $false
    if (-not (Test-Path -LiteralPath $saves -PathType Container)) {
        New-Item -ItemType Directory -Force -Path $saves | Out-Null
        $made = $true
    }
    if ($Report -or $made) { Say "Created the saves folder: $saves" }
}

function Fetch-Url([string]$Url, [string]$Out) {
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing -TimeoutSec 120
    } catch {
        if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Force -ErrorAction SilentlyContinue }
        Fail "download failed: $Url (is the repository public yet?)"
    }
}

function Clear-DataModuleTemp {
    if ($script:DataModuleTemp) {
        Remove-Item -LiteralPath $script:DataModuleTemp -Force -ErrorAction SilentlyContinue
        $script:DataModuleTemp = ""
        $script:DataModule = ""
    }
}

function Invoke-Support([string[]]$SupportArgs) {
    $python = Find-Python
    if (-not $python) { return @{ Code = 1; Output = "Python 3 is needed to check the release files" } }
    $module = Get-DataModule
    $argList = @()
    if ([IO.Path]::GetFileNameWithoutExtension($python) -eq "py") { $argList += "-3" }
    $argList += $module
    $argList += $SupportArgs
    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $python @argList 2>&1 | Out-String
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldPref
    }
    Clear-DataModuleTemp
    return @{ Code = $code; Output = $out.Trim() }
}

function Verify-ZipSum([string]$ZipPath, [string]$SumsPath) {
    $local = Get-LocalDataModule
    if ($local) {
        $res = Invoke-Support -SupportArgs @("verify-sums", "--zip", $ZipPath, "--sums", $SumsPath)
        if ($res.Code -ne 0) { Fail $res.Output }
        Say $res.Output
    } else {
        if (-not (Test-Path -LiteralPath $SumsPath -PathType Leaf)) { Fail "no checksum file: $SumsPath" }
        $base = Split-Path -Leaf $ZipPath
        $want = ""
        foreach ($line in @(Get-Content -LiteralPath $SumsPath)) {
            $parts = $line.Trim() -split '\s+', 2
            if ($parts.Count -lt 2) { continue }
            $name = $parts[1].Trim()
            if ($name.StartsWith("*")) { $name = $name.Substring(1) }
            if ($name -eq $base) { $want = $parts[0].ToLowerInvariant() }
        }
        if (-not $want) { Fail "$SumsPath has no checksum for $base" }
        $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $ZipPath).Hash.ToLowerInvariant()
        if ($got -ne $want) {
            Fail "checksum mismatch for ${base}: the file is not the published release (expected $want, got $got)"
        }
        Say "checksum ok: $base"
    }
    $script:ZipSumVerified = $true
}

function Expand-ReleaseZip([string]$ZipPath, [string]$Dest) {
    $res = Invoke-Support -SupportArgs @("extract-zip", "--zip", $ZipPath, "--dest", $Dest)
    if ($res.Code -ne 0) { Fail $res.Output }
}

function Verify-Manifest([string]$Drop) {
    $res = Invoke-Support -SupportArgs @("verify-manifest", "--drop", $Drop)
    if ($res.Code -ne 0) { Fail $res.Output }
}

function Get-RecompBase([string]$Dir) {
    $relFile = Join-Path $Dir "release.txt"
    if (-not (Test-Path -LiteralPath $relFile -PathType Leaf)) { return "" }
    $first = (Get-Content -LiteralPath $relFile -TotalCount 1)
    if ($first -match '^NSD3Recomp\s+v?(\d+\.\d+\.\d+)') { return $Matches[1] }
    return ""
}

function Get-MatchingReleaseTag([string]$Have) {
    $data = $null
    if ($env:D3RPC_RELEASES_JSON -and (Test-Path -LiteralPath $env:D3RPC_RELEASES_JSON -PathType Leaf)) {
        try { $data = Get-Content -Raw -LiteralPath $env:D3RPC_RELEASES_JSON | ConvertFrom-Json } catch { $data = $null }
    } else {
        try {
            $data = Invoke-RestMethod -Uri "https://api.github.com/repos/$RepoSlug/releases?per_page=100" -UseBasicParsing -TimeoutSec 30 -Headers @{ "User-Agent" = "D3RPC-installer"; "Accept" = "application/vnd.github+json" }
        } catch { return "" }
    }
    if ($null -eq $data) { return "" }
    $best = -1
    $tag = ""
    foreach ($item in @($data)) {
        if (-not $item -or $item.draft -or $item.prerelease) { continue }
        $name = [string]$item.tag_name
        if ($name -match '^v?(\d+\.\d+\.\d+)-(\d+)$') {
            if ($Matches[1] -eq $Have) {
                $n = [int]$Matches[2]
                if ($n -gt $best) { $best = $n; $tag = $name }
            }
        }
    }
    return $tag
}

function Check-RecompVersion([string]$Dir, [string]$RelVersion) {
    $base = $RelVersion -replace '-[^-]+$', ''
    $relFile = Join-Path $Dir "release.txt"
    if (-not (Test-Path -LiteralPath $relFile -PathType Leaf)) {
        if ($SkipVersionCheck) {
            Warn "cannot check the NSD3Recomp version: $relFile is missing; continuing because -SkipVersionCheck"
            return
        }
        Fail "cannot check the NSD3Recomp version: $relFile is missing (use -SkipVersionCheck to ignore)"
    }
    $first = (Get-Content -LiteralPath $relFile -TotalCount 1)
    $have = ""
    if ($first -match '^NSD3Recomp\s+v?(\d+\.\d+\.\d+)') { $have = $Matches[1] }
    if (-not $have) {
        if ($SkipVersionCheck) {
            Warn "cannot read the NSD3Recomp version from $relFile; continuing because -SkipVersionCheck"
            return
        }
        Fail "cannot read the NSD3Recomp version from $relFile (first line: $first); use -SkipVersionCheck to ignore"
    }
    if ($have -ne $base) {
        if ($SkipVersionCheck) {
            Warn "D3RPC $RelVersion is for NSD3Recomp v$base, but $Dir has v$have; continuing because -SkipVersionCheck"
            return
        }
        Fail "D3RPC $RelVersion is for NSD3Recomp v$base, but $Dir has NSD3Recomp v$have. Use the matching D3RPC release for v$have, or update NSD3Recomp first."
    }
    Say "NSD3Recomp v$have matches D3RPC $RelVersion"
}

function Resolve-Release([string]$TempDir) {
    $wantZip = "D3RPC-$System.zip"
    if ($Zip) {
        if (-not (Test-Path -LiteralPath $Zip -PathType Leaf)) { Fail "zip file not found: $Zip" }
        $script:ZipPath = (Resolve-Path -LiteralPath $Zip).Path
        $base = Split-Path -Leaf $script:ZipPath
        if ($base -ne "D3RPC-linux.zip" -and $base -ne "D3RPC-windows.zip") {
            Fail "expected D3RPC-linux.zip or D3RPC-windows.zip, got: $base"
        }
        if ($script:SystemGiven -and $base -ne $wantZip) {
            Fail "-System $System needs $wantZip, got: $base"
        }
        if ($ReleaseDir -and (Test-Path -LiteralPath (Join-Path $ReleaseDir "SHA256SUMS.txt") -PathType Leaf)) {
            $script:SumsPath = Join-Path $ReleaseDir "SHA256SUMS.txt"
        } else {
            $script:SumsPath = Join-Path (Split-Path -Parent $script:ZipPath) "SHA256SUMS.txt"
        }
        if (-not (Test-Path -LiteralPath $script:SumsPath -PathType Leaf)) {
            Fail "no SHA256SUMS.txt found beside $($script:ZipPath); pass -ReleaseDir or put it beside the zip"
        }
        return
    }
    if ($ReleaseDir) {
        if (-not (Test-Path -LiteralPath $ReleaseDir -PathType Container)) { Fail "release folder not found: $ReleaseDir" }
        $script:ReleaseDir = (Resolve-Path -LiteralPath $ReleaseDir).Path
        $script:ZipPath = Join-Path $script:ReleaseDir $wantZip
        $script:SumsPath = Join-Path $script:ReleaseDir "SHA256SUMS.txt"
        if (-not (Test-Path -LiteralPath $script:ZipPath -PathType Leaf)) { Fail "no $wantZip in $($script:ReleaseDir)" }
        if (-not (Test-Path -LiteralPath $script:SumsPath -PathType Leaf)) { Fail "no SHA256SUMS.txt in $($script:ReleaseDir)" }
        return
    }
    if ($Version -ne "latest" -and -not $Version.StartsWith("v")) { $Version = "v$Version" }
    $downloadBase = if ($Version -eq "latest") { "$BaseUrl/latest/download" } else { "$BaseUrl/download/$Version" }
    $script:SumsPath = Join-Path $TempDir "SHA256SUMS.txt"
    $script:ZipPath = Join-Path $TempDir $wantZip
    Say "Downloading D3RPC release files ($Version)..."
    Fetch-Url "$downloadBase/SHA256SUMS.txt" $script:SumsPath
    Fetch-Url "$downloadBase/$wantZip" $script:ZipPath
}

function Invoke-Overlay([string]$Drop, [string]$Mode) {
    $python = Find-Python
    if (-not $python) { Fail "Python 3 is needed to apply the D3RPC overlay" }
    $overlay = Join-Path $Drop "tools\overlay.py"
    if (-not (Test-Path -LiteralPath $overlay -PathType Leaf)) {
        if ($PSScriptRoot) {
            $overlay = Join-Path $PSScriptRoot "overlay.py"
        }
    }
    if (-not (Test-Path -LiteralPath $overlay -PathType Leaf)) { Fail "overlay.py was not found; cannot change the overlay safely" }
    $argList = @()
    if ([IO.Path]::GetFileNameWithoutExtension($python) -eq "py") { $argList += "-3" }
    if ($Mode -eq "apply") {
        $argList += @($overlay, "apply", "--recomp", $Recomp, "--data", $Data,
                   "--manifest", (Join-Path $Drop "PATCHES.json"), "--drop", $Drop)
    } else {
        $argList += @($overlay, "uninstall", "--recomp", $Recomp, "--data", $Data)
    }
    if ($DryRun) { $argList += "--dry-run" }
    & $python @argList
    if ($LASTEXITCODE -ne 0) { Fail "overlay $Mode failed" }
}

function Find-CMake {
    $bundled = Join-Path $script:Recomp "toolchain\cmake\bin\cmake.exe"
    if (Test-Path -LiteralPath $bundled -PathType Leaf) { return $bundled }
    $cmd = Get-Command "cmake" -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return ""
}

function Test-ServerSetupComplete {
    $serverBuild = Join-Path $Data "build-server"
    $serverSave = Join-Path $Data "server-save"
    $serverStamp = Join-Path $Data "built-server.txt"
    $serverExe = Join-Path $serverBuild "d3.exe"
    $serverExeUnix = Join-Path $serverBuild "d3"
    return (((Test-Path -LiteralPath $serverExe -PathType Leaf) -or
             (Test-Path -LiteralPath $serverExeUnix -PathType Leaf)) -and
            (Test-Path -LiteralPath $serverStamp -PathType Leaf) -and
            (Test-Path -LiteralPath $serverSave -PathType Container))
}

function Test-SavedHero {
    $profile = Join-Path $Data "saves\44330000000000000000000000000001"
    if (-not (Test-Path -LiteralPath (Join-Path $profile "prefs.dat") -PathType Leaf)) { return $false }
    $heroes = Join-Path $profile "heroes"
    if (-not (Test-Path -LiteralPath $heroes -PathType Container)) { return $false }
    $hero = @(Get-ChildItem -LiteralPath $heroes -Filter "*.dat" -File -ErrorAction SilentlyContinue | Select-Object -First 1)
    return ($hero.Count -gt 0)
}

function Show-ServerSetupNote {
    $serverBuild = Join-Path $Data "build-server"
    $serverSave = Join-Path $Data "server-save"
    $serverStamp = Join-Path $Data "built-server.txt"
    if (Test-ServerSetupComplete) { return }
    Say "Online host/join server setup is incomplete: $serverBuild/d3 (or d3.exe), $serverStamp and $serverSave are needed."
    if (-not (Test-SavedHero)) {
        Say "  Cannot set up the online server without a hero save in $(Join-Path $Data 'saves')."
        Say "  Start the game, make a hero, close the game, then run this installer repair again."
        return
    }
    if ($NoBuild) {
        Say "  Skipped the server setup because -NoBuild was given. Run NSD3Recomp's --prepare --server setup, then run this installer repair."
        return
    }
    $gameBuilt = Test-Path -LiteralPath (Join-Path $Data "built.txt") -PathType Leaf
    $gameCache = Test-Path -LiteralPath (Join-Path $Data "build\CMakeCache.txt") -PathType Leaf
    $gameExe = ((Test-Path -LiteralPath (Join-Path $Data "build\d3.exe") -PathType Leaf) -or
                (Test-Path -LiteralPath (Join-Path $Data "build\d3") -PathType Leaf))
    if (-not ($gameBuilt -and $gameCache -and $gameExe)) {
        Say "  Cannot set up the online server automatically: the game setup build in $(Join-Path $Data 'build') is not ready."
        Say "  Finish the NSD3Recomp setup first, then run this installer repair."
        return
    }
    $launcher = Join-Path $Recomp "NSD3Recomp.exe"
    if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
        Say "  Cannot find NSD3Recomp.exe in $Recomp to run the server setup automatically."
        Say "  Run NSD3Recomp's --prepare --server setup from its folder, then run this installer repair."
        return
    }
    Say "Building the online host/join server with NSD3Recomp (--prepare --server)..."
    $dataArg = $Data.TrimEnd([char[]]@('\', '/'))
    $code = 1
    try {
        & $launcher --prepare --server ("--data=" + $dataArg) | Out-Host
        if ($null -ne $LASTEXITCODE) { $code = $LASTEXITCODE }
    } catch {
        Fail "could not run NSD3Recomp server setup: $($_.Exception.Message). Run NSD3Recomp's --prepare --server setup, then run this installer repair."
    }
    if (Test-ServerSetupComplete) {
        Say "Online host/join server setup is ready."
    } else {
        Fail "NSD3Recomp server setup did not finish (exit code $code). The lines above show why. Run NSD3Recomp's --prepare --server setup, then run this installer repair."
    }
}

function Rebuild-AfterChange {
    if ($NoBuild) {
        Say "Skipped the build (-NoBuild). Build target d3 in the game build and, when present, the server build before you start the game."
        return
    }
    $builds = @()
    $res = Invoke-Support -SupportArgs @("build-dirs", "--data", $Data)
    if ($res.Code -eq 0 -and $res.Output) {
        $builds = @($res.Output -split '\r?\n' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    }
    if ($builds.Count -eq 0) { $builds = @(Join-Path $Data "build") }
    foreach ($build in $builds) {
        if (-not (Test-Path -LiteralPath (Join-Path $build "CMakeCache.txt") -PathType Leaf)) {
            if ((Test-Path -LiteralPath (Join-Path $build "d3") -PathType Leaf) -or
                (Test-Path -LiteralPath (Join-Path $build "d3.exe") -PathType Leaf)) {
                Say "The build folder $build has d3 but no CMakeCache.txt. Rebuild target d3 with the NSD3Recomp toolchain, or run its setup again."
            } else {
                Say "No build folder found in $build. Finish the NSD3Recomp setup first; it makes the build tree before any game start."
            }
            continue
        }
        if (-not (Test-Path -LiteralPath (Join-Path $build "build.ninja") -PathType Leaf)) {
            if ((Test-Path -LiteralPath (Join-Path $build "d3") -PathType Leaf) -or
                (Test-Path -LiteralPath (Join-Path $build "d3.exe") -PathType Leaf)) {
                if ([IO.Path]::GetFileName($build) -ieq "build-server") {
                    Fail "The build folder $build has CMakeCache.txt but no build.ninja. Rebuild the server with NSD3Recomp's --prepare --server setup (delete $(Join-Path $Data 'built-server.txt') first if setup says it is already built), then run repair again."
                }
                Say "The build folder $build has CMakeCache.txt but no build.ninja. Rebuild target d3 with the NSD3Recomp setup, or run its setup again."
            } else {
                if ([IO.Path]::GetFileName($build) -ieq "build-server") {
                    Say "The build folder $build has CMakeCache.txt but no build.ninja; the installer will try the server setup to make the build tree."
                } else {
                    Say "The build folder $build has CMakeCache.txt but no build.ninja. Finish the NSD3Recomp setup first; it makes the build tree. Then run repair again."
                }
            }
            continue
        }
        $cmake = Find-CMake
        if (-not $cmake) {
            Warn "cmake is not on PATH and no bundled cmake was found in $($script:Recomp)\toolchain; rebuild target d3 with CMake from the NSD3Recomp toolchain"
            return
        }
        $oldPath = $env:PATH
        $toolDirs = @()
        foreach ($rel in @("llvm-mingw\bin", "llvm\bin", "cmake\bin", "ninja", "python", "python\Scripts", "python\bin", "glslang\bin", "ffmpeg\bin", "protoc\bin")) {
            $dir = Join-Path $script:Recomp ("toolchain\" + $rel)
            if (Test-Path -LiteralPath $dir -PathType Container) { $toolDirs += $dir }
        }
        if ($toolDirs.Count -gt 0) { $env:PATH = ($toolDirs -join ";") + ";" + $oldPath }
        Say "Building only changed files in $build ..."
        try {
            & $cmake --build $build --target d3
        } finally {
            $env:PATH = $oldPath
        }
        if ($LASTEXITCODE -ne 0) {
            Fail "cmake --build failed in $build; the files are changed but the build did not finish. See the build output above, close the game and any online server, then run repair again."
        }
        Say "Rebuild finished."
    }
}

function Apply-Drop([string]$Drop) {
    $stateDir = Join-Path $Data "d3rpc-installer"
    $dropModule = Join-Path $Drop "tools\d3_data.py"
    if (Test-Path -LiteralPath $dropModule -PathType Leaf) { $script:DataModule = $dropModule }
    Say "Checking D3RPC release files..."
    Verify-Manifest $Drop
    $releaseVersion = ([IO.File]::ReadAllText((Join-Path $Drop "VERSION"))).Trim()
    if (-not $releaseVersion) { Fail "release is incomplete: VERSION is empty" }
    Check-RecompVersion $Recomp $releaseVersion
    if (-not (Test-Path -LiteralPath (Join-Path $Drop "PATCHES.json") -PathType Leaf)) {
        Fail "release is incomplete: PATCHES.json is missing"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Drop "tools\overlay.py") -PathType Leaf)) {
        Fail "release is incomplete: tools\overlay.py is missing"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Drop "tools\d3_data.py") -PathType Leaf)) {
        Fail "release is incomplete: tools\d3_data.py is missing"
    }
    $hadSaves = Test-Path -LiteralPath (Join-Path $Data "saves") -PathType Container
    Say "Applying D3RPC $releaseVersion to $Recomp..."
    Invoke-Overlay $Drop "apply"
    if ($DryRun) {
        Say "Dry run: no files were changed."
        Say "Result: dry run complete; no files changed."
        return
    }
    if (-not $hadSaves) { Ensure-DataSaves -Report }
    $stateDrop = Join-Path $stateDir "drop"
    if ((Get-Abs $Drop) -ne (Get-Abs $stateDrop)) {
        if (Test-Path -LiteralPath $stateDrop) { Remove-Item -LiteralPath $stateDrop -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
        Copy-Item -LiteralPath $Drop -Destination $stateDrop -Recurse -Force
    }
    Say "D3RPC $releaseVersion applied as an add-only overlay in $Recomp"
    Say "  added files and marked blocks are recorded in $stateDir\state.json"
    $modsFile = Join-Path $Data "saves\mods.txt"
    $modsRes = Invoke-Support -SupportArgs @("mods-file", "--data", $Data)
    if ($modsRes.Code -eq 0 -and $modsRes.Output) { $modsFile = $modsRes.Output.Trim() }
    Say "  settings file: $modsFile"
    Rebuild-AfterChange
    Show-ServerSetupNote
    Say "To undo: $Prog uninstall -Data `"$Data`""
    Say "Result: D3RPC $releaseVersion is installed in $Recomp."
}

function Do-Uninstall {
    $stateDir = Join-Path $Data "d3rpc-installer"
    $stateFile = Join-Path $stateDir "state.json"
    if (-not (Test-Path -LiteralPath $stateFile -PathType Leaf)) {
        Fail "D3RPC is not installed by this installer (no $stateFile)"
    }
    $stateModule = Join-Path $stateDir "drop\tools\d3_data.py"
    if (Test-Path -LiteralPath $stateModule -PathType Leaf) { $script:DataModule = $stateModule }
    if (-not $script:Recomp) {
        $stateRecomp = ""
        try {
            $st = Get-Content -Raw -LiteralPath $stateFile | ConvertFrom-Json
            if ($st.recomp) { $stateRecomp = [string]$st.recomp }
        } catch { }
        if ($stateRecomp -and (Test-Path -LiteralPath $stateRecomp -PathType Container)) {
            $script:Recomp = (Resolve-Path -LiteralPath $stateRecomp).Path
        } elseif ($stateRecomp) {
            Fail "NSD3Recomp folder not found: $stateRecomp"
        } else {
            Find-Recomp
        }
    }
    $Recomp = $script:Recomp
    $Data = $script:Data
    Say "Removing D3RPC from $Recomp..."
    Invoke-Overlay (Join-Path $stateDir "drop") "uninstall"
    if ($DryRun) {
        Say "Dry run: no files were changed."
        Say "Result: dry run complete; no files changed."
        return
    }
    if (Test-Path -LiteralPath $stateDir) { Remove-Item -LiteralPath $stateDir -Recurse -Force }
    Rebuild-AfterChange
    Say "Result: D3RPC was removed from $Recomp."
}

$Action = $Action.ToLowerInvariant()
if ($Action -ne "install" -and $Action -ne "repair" -and $Action -ne "uninstall") {
    Fail "action must be install, repair or uninstall"
}
if (-not $System) { $System = "windows" }
$System = $System.ToLowerInvariant()
if ($System -ne "linux" -and $System -ne "windows") { Fail "-System must be linux or windows" }
Say "D3RPC installer: $Action"

if ($Action -eq "uninstall") {
    if ($Recomp) {
        if (-not (Test-Path -LiteralPath $Recomp -PathType Container)) { Fail "NSD3Recomp folder not found: $Recomp" }
        $script:Recomp = (Resolve-Path -LiteralPath $Recomp).Path
    }
    Find-Data
    $Data = $script:Data
    Do-Uninstall
    return
}

Find-Recomp
$Recomp = $script:Recomp

if ($Action -eq "repair" -and -not $Zip -and -not $ReleaseDir -and -not $script:VersionGiven) {
    Find-Data
    $Data = $script:Data
    $stateDir = Join-Path $Data "d3rpc-installer"
    $stateDrop = Join-Path $stateDir "drop"
    $stateJson = Join-Path $stateDir "state.json"
    if ((Test-Path -LiteralPath $stateJson -PathType Leaf) -and
        (Test-Path -LiteralPath $stateDrop -PathType Container)) {
        $savedModule = Join-Path $stateDrop "tools\d3_data.py"
        if (Test-Path -LiteralPath $savedModule -PathType Leaf) { $script:DataModule = $savedModule }
        Apply-Drop $stateDrop
        return
    }
    if (-not (Test-Path -LiteralPath $stateJson -PathType Leaf)) {
        Fail "D3RPC has no installer state in $Data; run install first, or give -Zip FILE / -ReleaseDir DIR"
    }
}

$tempDir = Join-Path ([IO.Path]::GetTempPath()) ("d3rpc-install-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
try {
    Resolve-Release $tempDir
    Say "Checking release checksum..."
    Verify-ZipSum $ZipPath $SumsPath
    Say "Unpacking release files..."
    $unpack = Join-Path $tempDir "unpack"
    Expand-ReleaseZip $ZipPath $unpack
    $drop = Join-Path $unpack "D3RPC"
    if (-not (Test-Path -LiteralPath $drop -PathType Container)) { Fail "release zip has no D3RPC folder" }
    if (-not $Zip -and -not $ReleaseDir -and -not $SkipVersionCheck) {
        $releaseVersion = ([IO.File]::ReadAllText((Join-Path $drop "VERSION"))).Trim()
        $haveBase = Get-RecompBase $Recomp
        if ($releaseVersion -and $haveBase) {
            $releaseBase = $releaseVersion -replace '-[^-]+$', ''
            if ($releaseBase -ne $haveBase) {
                $matchingTag = Get-MatchingReleaseTag $haveBase
                if (-not $matchingTag) {
                    if ($script:VersionGiven) {
                        Fail "D3RPC $releaseVersion is for NSD3Recomp v$releaseBase, but $Recomp has NSD3Recomp v$haveBase, and no matching D3RPC release tag was found for v$haveBase; update NSD3Recomp first."
                    }
                    Fail "D3RPC $releaseVersion is for NSD3Recomp v$releaseBase, but $Recomp has NSD3Recomp v$haveBase. No matching D3RPC release tag was found for v$haveBase; update NSD3Recomp first."
                }
                if ($script:VersionGiven) {
                    Fail "D3RPC $releaseVersion is for NSD3Recomp v$releaseBase, but $Recomp has NSD3Recomp v$haveBase. Use -Version $matchingTag or update NSD3Recomp first."
                }
                Say "D3RPC $releaseVersion is for NSD3Recomp v$releaseBase; downloading D3RPC $matchingTag for NSD3Recomp v$haveBase..."
                $Version = $matchingTag
                if (Test-Path -LiteralPath $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue }
                New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
                $script:ZipSumVerified = $false
                $script:DataModule = ""
                Resolve-Release $tempDir
                Say "Checking release checksum..."
                Verify-ZipSum $script:ZipPath $script:SumsPath
                Say "Unpacking release files..."
                $unpack = Join-Path $tempDir "unpack"
                Expand-ReleaseZip $script:ZipPath $unpack
                $drop = Join-Path $unpack "D3RPC"
                if (-not (Test-Path -LiteralPath $drop -PathType Container)) { Fail "release zip has no D3RPC folder" }
            }
        }
    }
    $dropModule = Join-Path $drop "tools\d3_data.py"
    if (Test-Path -LiteralPath $dropModule -PathType Leaf) { $script:DataModule = $dropModule }
    Find-Data
    $Data = $script:Data
    Apply-Drop $drop
} finally {
    Clear-DataModuleTemp
    if (Test-Path -LiteralPath $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue }
}
