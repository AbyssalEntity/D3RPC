$ErrorActionPreference = "Stop"

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$installPs1 = Join-Path $root "tools\install.ps1"
$relVersion = ([IO.File]::ReadAllText((Join-Path $root "VERSION"))).Trim()
$relBase = $relVersion -replace '-[^-]+$', ''
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:Checks = 0
$work = $null
$exitCode = 0

function Ok([string]$Message) {
    $script:Checks++
    Write-Host "ok    $Message"
}

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

function Write-Text([string]$Path, [string]$Text) {
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    [IO.File]::WriteAllText($Path, $Text, $script:Utf8NoBom)
}

function Read-Text([string]$Path) {
    return [IO.File]::ReadAllText($Path)
}

function Get-TrimmedText([string]$Path) {
    return (Read-Text $Path).TrimEnd([char[]]@("`r", "`n"))
}

function Copy-File([string]$From, [string]$To) {
    $parent = Split-Path -Parent $To
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $bytes = [IO.File]::ReadAllBytes($From)
    if ([Array]::IndexOf($bytes, [byte]0) -lt 0) {
        $text = [Text.Encoding]::UTF8.GetString($bytes).Replace("`r`n", "`n")
        $bytes = [Text.Encoding]::UTF8.GetBytes($text)
    }
    [IO.File]::WriteAllBytes($To, $bytes)
}

function Copy-Tree([string]$From, [string]$To) {
    $base = (Get-Item -LiteralPath $From).FullName.TrimEnd([char[]]@('\', '/'))
    foreach ($f in (Get-ChildItem -LiteralPath $From -Recurse -File | Sort-Object FullName)) {
        $rel = $f.FullName.Substring($base.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        Copy-File $f.FullName (Join-Path $To ($rel -replace '/', '\'))
    }
}

function Get-Sha256([string]$Path) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant()
}

function Get-Lines([string]$Path) {
    return @(Get-Content -LiteralPath $Path)
}

function Has-Line([string]$Path, [string]$Want) {
    return ((Get-Lines $Path) -contains $Want)
}

function Get-TreeHashes([string]$Dir) {
    $base = (Get-Item -LiteralPath $Dir).FullName.TrimEnd([char[]]@('\', '/'))
    $lines = @()
    foreach ($f in (Get-ChildItem -LiteralPath $Dir -Recurse -File | Sort-Object FullName)) {
        $rel = $f.FullName.Substring($base.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        $lines += ($rel + " " + (Get-Sha256 $f.FullName))
    }
    return ($lines -join "`n")
}

function Get-PythonExe {
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    throw "Python is needed to build the test release fixture"
}

function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments)
    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $Exe @Arguments 2>&1 | Out-String
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldPref
    }
    return @{ Code = $code; Output = $output }
}

$script:PowerShellExe = (Get-Command "powershell.exe" -ErrorAction Stop).Source

function Invoke-Installer {
    param([string[]]$InstallerArgs)
    $allArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $installPs1) + $InstallerArgs
    return Invoke-Native -Exe $script:PowerShellExe -Arguments $allArgs
}

function New-Recomp {
    param([string]$Dir, [string]$Version)
    Write-Text (Join-Path $Dir "release.txt") ("NSD3Recomp v$Version`nNSD3Recomp deadbeef`n")
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $root "PATCHES.json") | ConvertFrom-Json
    $byPath = @{}
    foreach ($anchor in @($manifest.anchor)) {
        $rel = [string]$anchor.path
        if (-not $byPath.ContainsKey($rel)) {
            $byPath[$rel] = New-Object System.Collections.Generic.List[string]
        }
        foreach ($line in @($anchor.context_before)) {
            if ($null -ne $line) { $byPath[$rel].Add([string]$line) }
        }
        foreach ($line in @($anchor.target)) {
            $byPath[$rel].Add([string]$line)
        }
        foreach ($line in @($anchor.context_after)) {
            if ($null -ne $line) { $byPath[$rel].Add([string]$line) }
        }
        $byPath[$rel].Add("// fixture separator")
    }
    foreach ($rel in $byPath.Keys) {
        $path = Join-Path $Dir ($rel -replace '/', '\')
        Write-Text $path ((($byPath[$rel] -join "`n")) + "`n")
    }
    $rows = Join-Path $Dir "src\recomp\src\mods\mod_rows.h"
    Write-Text $rows ("// local mod row line`n" + (Read-Text $rows))
    $options = Join-Path $Dir "src\recomp\src\mods\options_page.inc"
    Write-Text $options ("// local mod options line`n" + (Read-Text $options))
    $cmake = Join-Path $Dir "src\recomp\CMakeLists.txt"
    Write-Text $cmake ((Read-Text $cmake) + "upstream cmake`n")
}

function New-Data {
    param([string]$Dir)
    $modsLines = @(
        "# my settings",
        "discord = 0",
        "discord_image = act1",
        "sheet_key = test-not-real-key",
        "custom = keep me"
    )
    Write-Text (Join-Path $Dir "saves\mods.txt") (($modsLines -join "`n") + "`n")
    Write-Text (Join-Path $Dir "saves\character.dat") "save-bytes"
    New-Item -ItemType Directory -Force -Path (Join-Path $Dir "logs") | Out-Null
}

function New-ZipFromTree {
    param([string]$Source, [string]$ZipPath)
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
    $base = (Get-Item -LiteralPath $Source).FullName.TrimEnd([char[]]@('\', '/'))
    $zip = [IO.Compression.ZipFile]::Open($ZipPath, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($f in (Get-ChildItem -LiteralPath $Source -Recurse -File | Sort-Object FullName)) {
            $rel = $f.FullName.Substring($base.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
            $entry = $zip.CreateEntry($rel)
            $out = $entry.Open()
            try {
                $in = [IO.File]::OpenRead($f.FullName)
                try { $in.CopyTo($out) } finally { $in.Dispose() }
            } finally {
                $out.Dispose()
            }
        }
    } finally {
        $zip.Dispose()
    }
}

function New-ReleaseFixture {
    param([string]$Dist, [string]$Version = $relVersion)
    $python = Get-PythonExe
    $stage = Join-Path $work ("stage-" + [IO.Path]::GetFileName($Dist) + "-" + [Guid]::NewGuid().ToString("N"))
    $drop = Join-Path $stage "D3RPC"
    Copy-File (Join-Path $root "docs\quick-start.md") (Join-Path $drop "README.txt")
    foreach ($name in @("LICENSE", "NOTICE.txt")) {
        Copy-File (Join-Path $root $name) (Join-Path $drop $name)
    }
    Write-Text (Join-Path $drop "VERSION") ($Version + "`n")
    Copy-File (Join-Path $root "settings\mods.txt") (Join-Path $drop "settings\mods.txt")
    $filesDir = Join-Path $drop "files"
    Copy-Tree (Join-Path $root "src\recomp") $filesDir
    Copy-File (Join-Path $root "src\windows\host\discord.cpp") (Join-Path $filesDir "src\host\d3rpc_discord.inc")
    $blocksDir = Join-Path $drop "blocks"
    Copy-Tree (Join-Path $root "blocks") $blocksDir
    foreach ($name in @("d3rpc.py", "d3_data.py", "check.sh", "find-data.sh", "settings.sh", "doctor.sh", "install.sh", "install.ps1", "install.cmd", "overlay.py")) {
        Copy-File (Join-Path $root ("tools\" + $name)) (Join-Path $drop ("tools\" + $name))
    }
    foreach ($f in (Get-ChildItem -LiteralPath (Join-Path $root "tools\windows") -Filter "*.cmd" -File)) {
        Copy-File $f.FullName (Join-Path $drop ("tools\" + $f.Name))
    }
    $res = Invoke-Native -Exe $python -Arguments @(
        (Join-Path $root "tools\make_manifest.py"),
        "--files", $filesDir, "--blocks", $blocksDir,
        "--release", $Version, "--out", (Join-Path $drop "PATCHES.json"))
    if ($res.Code -ne 0) { throw ("make_manifest.py failed: " + $res.Output.Trim()) }

    $dropAbs = (Get-Item -LiteralPath $drop).FullName.TrimEnd([char[]]@('\', '/'))
    $manifest = New-Object 'System.Collections.Generic.List[string]'
    $manifest.Add("D3RPC for NSD3Recomp")
    $manifest.Add("")
    $manifest.Add("This add-only overlay is for Windows: files/src/host/d3rpc_discord.inc is the Windows Discord code.")
    $manifest.Add("")
    $manifest.Add(("{0,-46} {1,9}  {2}" -f "path", "bytes", "sha256 (first 16)"))
    foreach ($f in (Get-ChildItem -LiteralPath $drop -Recurse -File | Sort-Object FullName)) {
        if ($f.Name -eq "MANIFEST.txt") { continue }
        $rel = $f.FullName.Substring($dropAbs.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        $short = (Get-Sha256 $f.FullName).Substring(0, 16)
        $manifest.Add(("{0,-46} {1,9}  {2}" -f $rel, $f.Length, $short))
    }
    Write-Text (Join-Path $drop "MANIFEST.txt") (($manifest -join "`n") + "`n")

    $zipPath = Join-Path $Dist "D3RPC-windows.zip"
    New-ZipFromTree -Source $stage -ZipPath $zipPath
    $zipSha = Get-Sha256 $zipPath
    Write-Text (Join-Path $Dist "SHA256SUMS.txt") ("$zipSha  D3RPC-windows.zip`n")
    return $drop
}

function Assert-InstalledDrop {
    param([string]$Recomp, [string]$Drop)
    $filesDir = Join-Path $Drop "files"
    $base = (Get-Item -LiteralPath $filesDir).FullName.TrimEnd([char[]]@('\', '/'))
    foreach ($f in (Get-ChildItem -LiteralPath $filesDir -Recurse -File)) {
        $rel = $f.FullName.Substring($base.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        $dest = Join-Path $Recomp ("src\recomp\" + ($rel -replace '/', '\'))
        Assert-True (Test-Path -LiteralPath $dest -PathType Leaf) ("installed file missing: " + $rel)
        Assert-True ((Get-Sha256 $dest) -eq (Get-Sha256 $f.FullName)) ("installed file does not match the release: " + $rel)
    }
    $rows = Read-Text (Join-Path $Recomp "src\recomp\src\mods\mod_rows.h")
    Assert-True ($rows.Contains("D3RPC-BEGIN:menu-rows-include")) "mod_rows.h has no D3RPC block"
    Assert-True ($rows.Contains("// local mod row line")) "mod_rows.h lost the local mod line"
    $options = Read-Text (Join-Path $Recomp "src\recomp\src\mods\options_page.inc")
    Assert-True ($options.Contains("D3RPC-BEGIN:page-entry")) "options_page.inc has no D3RPC block"
    Assert-True ($options.Contains("// local mod options line")) "options_page.inc lost the local mod line"
    $discord = Read-Text (Join-Path $Recomp "src\recomp\src\host\discord.cpp")
    Assert-True ($discord.Contains("D3RPC-BEGIN:discord-disable")) "discord.cpp has no D3RPC block"
    $presence = Read-Text (Join-Path $Recomp "src\recomp\src\mods\presence.cpp")
    Assert-True ($presence.Contains("D3RPC-BEGIN:presence-d3rpc")) "presence.cpp has no D3RPC block"
    Assert-True ($presence.Contains('#include "d3rpc_presence.inc"')) "presence.cpp does not include d3rpc_presence.inc"
    $cmake = Read-Text (Join-Path $Recomp "src\recomp\cmake\DecompSources.cmake")
    Assert-True ($cmake.Contains("D3RPC-BEGIN:host-session-cmake")) "DecompSources.cmake has no host session block"
    Assert-True ($cmake.Contains('src/mods/host_session.cpp')) "DecompSources.cmake does not compile host_session.cpp"
}

try {
    $work = Join-Path ([IO.Path]::GetTempPath()) ("d3rpc-win-test-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    $dist = Join-Path $work "dist"
    New-Item -ItemType Directory -Force -Path $dist | Out-Null
    $drop = New-ReleaseFixture $dist
    $zipPath = Join-Path $dist "D3RPC-windows.zip"
    Assert-True (Test-Path -LiteralPath $zipPath -PathType Leaf) "fixture D3RPC-windows.zip was not built"

    $recomp = Join-Path $work "game\NSD3Recomp"
    $data = Join-Path $work "game\data"
    New-Recomp $recomp $relBase
    New-Data $data
    $mods = Join-Path $data "saves\mods.txt"
    $save = Join-Path $data "saves\character.dat"
    $saveHash = Get-Sha256 $save
    $recompBefore = Get-TreeHashes $recomp
    $origDiscordHash = Get-Sha256 (Join-Path $recomp "src\recomp\src\host\discord.cpp")

    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $dist, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("install failed: " + $res.Output.Trim())
    Assert-InstalledDrop $recomp $drop
    Assert-True ((Get-Sha256 (Join-Path $data "d3rpc-installer\backup\src\recomp\src\host\discord.cpp")) -eq $origDiscordHash) "original discord.cpp was not backed up"
    Assert-True (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer\drop\LICENSE") -PathType Leaf) "LICENSE was not kept"
    Assert-True (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer\drop\NOTICE.txt") -PathType Leaf) "NOTICE.txt was not kept"
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\drop\VERSION")) -eq $relVersion) "kept VERSION is wrong"
    Assert-True (Has-Line $mods "discord = 0") "existing discord setting was changed"
    Assert-True (Has-Line $mods "discord_image = act1") "existing discord_image was changed"
    Assert-True (Has-Line $mods "discord_app = 962491557716566056") "discord_app was not added"
    Assert-True (Has-Line $mods "discord_act_images = 0") "discord_act_images was not added"
    Assert-True (Has-Line $mods "sheet_key = test-not-real-key") "existing sheet_key line was lost"
    Assert-True (Has-Line $mods "custom = keep me") "unrelated mods.txt line was lost"
    $discordLines = @(Get-Lines $mods | Where-Object { $_ -match '^discord\s*=' })
    Assert-True ($discordLines.Count -eq 1) "discord line was duplicated"
    Assert-True ((Get-Sha256 $save) -eq $saveHash) "a save file was changed"
    $state = Get-Content -Raw -LiteralPath (Join-Path $data "d3rpc-installer\state.json") | ConvertFrom-Json
    Assert-True ($state.release -eq $relVersion) "state.json has the wrong release"
    $stateRecomp = (Resolve-Path -LiteralPath ([string]$state.recomp)).Path
    $wantRecomp = (Resolve-Path -LiteralPath $recomp).Path
    Assert-True ($stateRecomp -eq $wantRecomp) "state.json has the wrong recomp folder"
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $root "PATCHES.json") | ConvertFrom-Json
    $wantAdded = (@($manifest.add | ForEach-Object { $_.path }) | Sort-Object) -join "`n"
    $gotAdded = (@($state.added.PSObject.Properties.Name) | Sort-Object) -join "`n"
    Assert-True ($gotAdded -eq $wantAdded) "state.json added files are wrong"
    $wantBlocks = (@($manifest.block | ForEach-Object { $_.id }) | Sort-Object) -join "`n"
    $gotBlocks = (@($state.blocks.PSObject.Properties.Name) | Sort-Object) -join "`n"
    Assert-True ($gotBlocks -eq $wantBlocks) "state.json block files are wrong"
    $wantSettings = (@("discord_act_images", "discord_app") | Sort-Object) -join "`n"
    $gotSettings = (@($state.settings | ForEach-Object { $_.key }) | Sort-Object) -join "`n"
    Assert-True ($gotSettings -eq $wantSettings) "state.json settings are wrong"
    $tmpDirs = @(Get-ChildItem -LiteralPath $data -Filter ".d3rpc-install-tmp-*" -ErrorAction SilentlyContinue)
    Assert-True ($tmpDirs.Count -eq 0) "temp folder left behind"
    Ok "install applies the add-only overlay, keeps originals and merges settings"

    $modsHash = Get-Sha256 $mods
    $installedHash = Get-TreeHashes $recomp
    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $dist, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("second install failed: " + $res.Output.Trim())
    Assert-True ((Get-Sha256 $mods) -eq $modsHash) "re-run changed mods.txt"
    Assert-True ((Get-TreeHashes $recomp) -eq $installedHash) "re-run changed a source file"
    $appLines = @(Get-Lines $mods | Where-Object { $_ -match '^discord_app\s*=' })
    Assert-True ($appLines.Count -eq 1) "re-run duplicated a setting"
    Ok "re-run is safe and idempotent"

    $upVersion = $relBase + "-" + ([int]($relVersion -replace '^.*-', '') + 1)
    $upDist = Join-Path $work "dist-up"
    New-Item -ItemType Directory -Force -Path $upDist | Out-Null
    $upDrop = New-ReleaseFixture $upDist $upVersion
    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $upDist, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("upgrade install failed: " + $res.Output.Trim())
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\drop\VERSION")) -eq $upVersion) "upgrade kept the wrong VERSION"
    $state = Get-Content -Raw -LiteralPath (Join-Path $data "d3rpc-installer\state.json") | ConvertFrom-Json
    Assert-True ($state.release -eq $upVersion) "upgrade wrote the wrong state version"
    Assert-True ($res.Output.Contains("D3RPC $upVersion applied")) "upgrade message has the wrong version"
    Assert-True ((Get-Sha256 $mods) -eq $modsHash) "upgrade changed mods.txt"
    Assert-True ((Get-TreeHashes $recomp) -eq $installedHash) "upgrade changed a source file"
    Ok "upgrade records the new release version in overlay state"

    $badRecomp = Join-Path $work "bad\NSD3Recomp"
    $badData = Join-Path $work "bad\data"
    New-Recomp $badRecomp $relBase
    New-Data $badData
    $badRows = Join-Path $badRecomp "src\recomp\src\mods\mod_rows.h"
    $kept = @(Get-Lines $badRows | Where-Object { $_ -notmatch 'return strncmp\(tRow\.szName, "filter_"' })
    Write-Text $badRows (($kept -join "`n") + "`n")
    $badBefore = Get-TreeHashes $badRecomp
    $badMods = Get-Sha256 (Join-Path $badData "saves\mods.txt")
    $res = Invoke-Installer @("install", "-Recomp", $badRecomp, "-Data", $badData, "-ReleaseDir", $dist, "-NoBuild")
    Assert-True ($res.Code -ne 0) "install passed with a missing anchor"
    Assert-True ($res.Output.Contains("CONFLICT")) "missing anchor gave the wrong error"
    Assert-True ((Get-TreeHashes $badRecomp) -eq $badBefore) "failed install changed an existing source file"
    Assert-True ((Get-Sha256 (Join-Path $badData "saves\mods.txt")) -eq $badMods) "failed install changed mods.txt"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $badRecomp "src\recomp\src\host\d3rpc_discord.inc"))) "failed install added a file"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $badData "d3rpc-installer"))) "failed install wrote installer state"
    Ok "missing anchor stops before changing anything"

    Remove-Item -LiteralPath (Join-Path $recomp "src\recomp\src\host\presence_activity.h") -Force
    $modsText = Read-Text $mods
    $modsText = [regex]::Replace($modsText, '(?m)^discord_act_images\s*=.*\r?\n', '')
    Write-Text $mods $modsText
    $res = Invoke-Installer @("repair", "-Recomp", $recomp, "-Data", $data, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("repair failed: " + $res.Output.Trim())
    Assert-InstalledDrop $recomp $drop
    Assert-True (Has-Line $mods "discord_act_images = 0") "repair did not restore the missing setting"
    Assert-True ((Get-Sha256 $mods) -eq $modsHash) "repair changed mods.txt"
    Assert-True ((Get-Sha256 $save) -eq $saveHash) "repair changed a save file"
    Ok "repair restores missing added files and settings from the saved drop"

    $tools = Join-Path $upDrop "tools"
    $pythonExe = Get-PythonExe
    $oldPython = $env:D3RPC_PYTHON
    $oldData = $env:D3_DATA
    try {
        $env:D3RPC_PYTHON = $pythonExe
        $env:D3_DATA = $data

        $w = Invoke-Native -Exe (Join-Path $tools "find-data.cmd") -Arguments @()
        Assert-True ($w.Code -eq 0) ("find-data.cmd failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Trim() -eq $data) ("find-data.cmd returned the wrong folder: " + $w.Output.Trim())

        $w = Invoke-Native -Exe (Join-Path $tools "settings.cmd") -Arguments @($data, "get", "discord")
        Assert-True ($w.Code -eq 0) ("settings.cmd get failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Trim() -eq "0") ("settings.cmd get returned the wrong value: " + $w.Output.Trim())

        $w = Invoke-Native -Exe (Join-Path $tools "check.cmd") -Arguments @($data, $recomp)
        Assert-True ($w.Code -eq 0) ("check.cmd failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Contains("RESULT: discord off (0).")) "check.cmd result line is missing"
        Assert-True ($w.Output.Contains("src/host/discord.cpp")) "check.cmd drop list is missing the shared files"
    } finally {
        $env:D3RPC_PYTHON = $oldPython
        $env:D3_DATA = $oldData
    }
    Ok "the Windows .cmd wrappers work with the drop"

    $modsText = Read-Text $mods
    $modsText = [regex]::Replace($modsText, '(?m)^discord_app\s*=.*$', 'discord_app = 12345')
    Write-Text $mods $modsText
    $res = Invoke-Installer @("uninstall", "-Data", $data, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("uninstall failed: " + $res.Output.Trim())
    Assert-True ((Get-TreeHashes $recomp) -eq $recompBefore) "uninstall did not restore the original source files"
    Assert-True ((Read-Text (Join-Path $recomp "src\recomp\src\mods\mod_rows.h")).Contains("// local mod row line")) "mod_rows.h local mod line was not restored"
    Assert-True (-not (Read-Text (Join-Path $recomp "src\recomp\src\mods\mod_rows.h")).Contains("D3RPC-BEGIN")) "mod_rows.h kept a D3RPC block after uninstall"
    Assert-True (-not (Read-Text (Join-Path $recomp "src\recomp\src\mods\options_page.inc")).Contains("D3RPC-BEGIN")) "options_page.inc kept a D3RPC block after uninstall"
    foreach ($rel in @(
        "src\host\presence_activity.h",
        "src\host\d3rpc_discord.inc",
        "src\host\d3rpc_mod_settings.inc",
        "src\mods\d3rpc_presence.inc"
    )) {
        Assert-True (-not (Test-Path -LiteralPath (Join-Path $recomp ("src\recomp\" + $rel)))) "added file was not removed: $rel"
    }
    Assert-True (Has-Line $mods "discord_app = 12345") "uninstall removed a user-edited setting"
    Assert-True (-not (Has-Line $mods "discord_act_images = 0")) "uninstall kept an untouched added setting"
    Assert-True (Has-Line $mods "discord = 0") "uninstall changed an original setting"
    Assert-True (Has-Line $mods "sheet_key = test-not-real-key") "uninstall lost sheet_key"
    Assert-True (Has-Line $mods "custom = keep me") "uninstall lost an unrelated line"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer"))) "installer state folder was not removed"
    Assert-True ((Get-Sha256 $save) -eq $saveHash) "uninstall changed a save file"
    Ok "uninstall removes added files and blocks, and keeps user edits"

    $swRecomp = Join-Path $work "switch\NSD3Recomp"
    $swData = Join-Path $swRecomp "recompdata"
    New-Recomp $swRecomp $relBase
    Write-Text (Join-Path $swData "build\CMakeCache.txt") "CMAKE_BUILD_TYPE:STRING=Release`n"
    Write-Text (Join-Path $swData "build\d3.exe") ""
    $res = Invoke-Installer @("install", "-Recomp", $swRecomp, "-ReleaseDir", $dist, "-DryRun", "-NoBuild")
    Assert-True ($res.Code -eq 0) ("dry-run without saves failed: " + $res.Output.Trim())
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $swData "saves"))) "dry-run created the saves folder"
    $res = Invoke-Installer @("install", "-Recomp", $swRecomp, "-ReleaseDir", $dist, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("install without saves failed: " + $res.Output.Trim())
    Assert-True (Test-Path -LiteralPath (Join-Path $swData "saves") -PathType Container) "installer did not create the saves folder"
    Assert-True (Has-Line (Join-Path $swData "saves\mods.txt") "discord_app = 962491557716566056") "new saves/mods.txt has no D3RPC settings"
    Assert-True ($res.Output.Contains("Created the saves folder:")) "saves folder message is missing"
    Ok "a finished setup without saves gets a saves folder"

    $swbRecomp = Join-Path $work "switchbin\NSD3Recomp"
    $swbData = Join-Path $work "switchbin\other\recompdata"
    New-Recomp $swbRecomp $relBase
    Write-Text (Join-Path $swbData "build\d3.exe") ""
    $res = Invoke-Installer @("install", "-Recomp", $swbRecomp, "-ReleaseDir", $dist)
    Assert-True ($res.Code -eq 0) ("build-only install failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("no CMakeCache.txt")) "build-only install did not explain the missing build tree"
    Assert-True (-not $res.Output.Contains("No build folder found")) "build-only install gave the wrong build message"
    Assert-True (Test-Path -LiteralPath (Join-Path $swbData "saves") -PathType Container) "installer did not find the build-only setup or make saves"
    Assert-True (Has-Line (Join-Path $swbData "saves\mods.txt") "discord_app = 962491557716566056") "new saves/mods.txt has no D3RPC settings"
    Remove-Item -LiteralPath (Join-Path $swbData "saves") -Recurse -Force
    $res = Invoke-Installer @("uninstall", "-Data", $swbData)
    Assert-True ($res.Code -eq 0) ("uninstall without saves failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("no CMakeCache.txt")) "build-only uninstall did not explain the missing build tree"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $swbData "saves"))) "uninstall created the saves folder"
    Ok "a build-only setup is found, gets saves, and uninstall does not make saves"

    $srvBase = Join-Path $work "server auto"
    $srvRecomp = Join-Path $srvBase "NSD3Recomp"
    $srvData = Join-Path $srvBase "data folder"
    New-Recomp $srvRecomp $relBase
    New-Data $srvData
    Write-Text (Join-Path $srvData "build\CMakeCache.txt") "CMAKE_BUILD_TYPE:STRING=Release`n"
    Write-Text (Join-Path $srvData "build\build.ninja") ""
    Write-Text (Join-Path $srvData "build\d3.exe") ""
    Write-Text (Join-Path $srvData "built.txt") "test build stamp`n"
    New-Item -ItemType Directory -Force -Path (Join-Path $srvRecomp "toolchain\cmake\bin") | Out-Null
    $fakeCmakeSource = @'
using System;
using System.IO;
class FakeD3rpcCmake {
    static int Main(string[] args) {
        string log = Environment.GetEnvironmentVariable("D3RPC_TEST_CMAKE_LOG");
        if (log != null && log.Length > 0) File.AppendAllText(log, string.Join(" ", args) + "\n");
        if (args.Length >= 2 && args[0] == "--build" && !File.Exists(Path.Combine(args[1], "build.ninja"))) {
            Console.Error.WriteLine("ninja: error: loading 'build.ninja': The system cannot find the file specified.");
            return 1;
        }
        return 0;
    }
}
'@
    Add-Type -TypeDefinition $fakeCmakeSource -OutputType ConsoleApplication -OutputAssembly (Join-Path $srvRecomp "toolchain\cmake\bin\cmake.exe")
    $fakeLauncherSource = @'
using System;
using System.IO;
class FakeD3rpcServerLauncher {
    static int Main(string[] args) {
        string log = Environment.GetEnvironmentVariable("D3RPC_TEST_SERVER_LOG");
        if (log != null && log.Length > 0) File.WriteAllLines(log, args);
        string data = null;
        foreach (string a in args) {
            if (a.StartsWith("--data=")) data = a.Substring(7);
        }
        if (data != null) {
            Directory.CreateDirectory(Path.Combine(data, "build-server"));
            Directory.CreateDirectory(Path.Combine(data, "server-save"));
            File.WriteAllText(Path.Combine(data, "build-server", "d3.exe"), "");
            File.WriteAllText(Path.Combine(data, "build-server", "build.ninja"), "");
            File.WriteAllText(Path.Combine(data, "built-server.txt"), "");
        }
        return 0;
    }
}
'@
    Add-Type -TypeDefinition $fakeLauncherSource -OutputType ConsoleApplication -OutputAssembly (Join-Path $srvRecomp "NSD3Recomp.exe")
    $res = Invoke-Installer @("install", "-Recomp", $srvRecomp, "-Data", $srvData, "-ReleaseDir", $dist)
    Assert-True ($res.Code -eq 0) ("install without a hero save failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("Cannot set up the online server without a hero save")) "install without a hero did not explain the server setup"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $srvData "build-server"))) "install made build-server without a hero save"
    $srvProfile = Join-Path $srvData "saves\44330000000000000000000000000001"
    Write-Text (Join-Path $srvProfile "prefs.dat") ""
    Write-Text (Join-Path $srvProfile "heroes\hero.dat") ""
    $srvLog = Join-Path $work "server-setup.args"
    $srvDataAbs = (Resolve-Path -LiteralPath $srvData).Path
    $oldLog = $env:D3RPC_TEST_SERVER_LOG
    try {
        $env:D3RPC_TEST_SERVER_LOG = $srvLog
        $res = Invoke-Installer @("repair", "-Recomp", $srvRecomp, "-Data", $srvData)
    } finally {
        $env:D3RPC_TEST_SERVER_LOG = $oldLog
    }
    Assert-True ($res.Code -eq 0) ("repair with a hero save failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("Online host/join server setup is ready.")) "repair did not report the server setup ready"
    Assert-True (Test-Path -LiteralPath $srvLog -PathType Leaf) "repair did not run NSD3Recomp.exe"
    $srvArgs = @(Get-Lines $srvLog)
    Assert-True ($srvArgs -contains "--prepare") "server setup is missing --prepare"
    Assert-True ($srvArgs -contains "--server") "server setup is missing --server"
    Assert-True ($srvArgs -contains ("--data=" + $srvDataAbs)) "server setup got the wrong data folder"
    Assert-True (Test-Path -LiteralPath (Join-Path $srvData "build-server\d3.exe") -PathType Leaf) "server setup did not make build-server/d3.exe"
    Assert-True (Test-Path -LiteralPath (Join-Path $srvData "build-server\build.ninja") -PathType Leaf) "server setup did not make build-server/build.ninja"
    Assert-True (Test-Path -LiteralPath (Join-Path $srvData "built-server.txt") -PathType Leaf) "server setup did not make built-server.txt"
    Assert-True (Test-Path -LiteralPath (Join-Path $srvData "server-save") -PathType Container) "server setup did not make server-save"
    Ok "installer runs NSD3Recomp --prepare --server when a hero save exists"

    Remove-Item -LiteralPath (Join-Path $srvData "build-server") -Recurse -Force
    New-Item -ItemType Directory -Force -Path (Join-Path $srvData "build-server") | Out-Null
    Write-Text (Join-Path $srvData "build-server\CMakeCache.txt") "CMAKE_BUILD_TYPE:STRING=Release`n"
    $cmakeLog = Join-Path $work "server-partial-cmake.log"
    $partialSetupLog = Join-Path $work "server-partial-setup.args"
    $oldCmakeLog = $env:D3RPC_TEST_CMAKE_LOG
    $oldSetupLog = $env:D3RPC_TEST_SERVER_LOG
    try {
        $env:D3RPC_TEST_CMAKE_LOG = $cmakeLog
        $env:D3RPC_TEST_SERVER_LOG = $partialSetupLog
        $res = Invoke-Installer @("repair", "-Recomp", $srvRecomp, "-Data", $srvData)
    } finally {
        $env:D3RPC_TEST_CMAKE_LOG = $oldCmakeLog
        $env:D3RPC_TEST_SERVER_LOG = $oldSetupLog
    }
    Assert-True ($res.Code -eq 0) ("repair with a half-made server build failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("has CMakeCache.txt but no build.ninja")) "half-made server build did not explain the missing build.ninja"
    Assert-True (-not $res.Output.Contains("cmake --build failed")) "installer tried to build the half-made server tree"
    Assert-True (Test-Path -LiteralPath $cmakeLog -PathType Leaf) "repair did not run cmake"
    $cmakeLines = @(Get-Lines $cmakeLog)
    Assert-True (@($cmakeLines | Where-Object { $_ -like ("*" + $srvDataAbs + "\build *") }).Count -ge 1) "repair did not rebuild the game build"
    Assert-True (@($cmakeLines | Where-Object { $_ -like "*build-server*" }).Count -eq 0) "repair ran cmake on the half-made server build"
    Assert-True (Test-Path -LiteralPath $partialSetupLog -PathType Leaf) "repair did not run NSD3Recomp.exe for the half-made server build"
    Assert-True (Test-Path -LiteralPath (Join-Path $srvData "build-server\build.ninja") -PathType Leaf) "server setup did not make build.ninja"
    Assert-True ($res.Output.Contains("Online host/join server setup is ready.")) "repair did not report the server setup ready"
    Ok "a half-made server build is skipped and fixed by NSD3Recomp --prepare --server"

    Remove-Item -LiteralPath (Join-Path $srvData "build-server\build.ninja") -Force
    $res = Invoke-Installer @("repair", "-Recomp", $srvRecomp, "-Data", $srvData)
    Assert-True ($res.Code -ne 0) "repair passed with a complete server build missing build.ninja"
    Assert-True ($res.Output.Contains("has CMakeCache.txt but no build.ninja")) "a complete server build without build.ninja gave the wrong error"
    Ok "a complete server build without build.ninja stops with a clear error"

    $autoBase = Join-Path $work "autofind"
    $autoRecomp = Join-Path $autoBase "mygames\NSD3Recomp"
    $autoData = Join-Path $autoBase "mygames\data"
    New-Recomp $autoRecomp $relBase
    New-Data $autoData
    Push-Location $autoBase
    try {
        $res = Invoke-Installer @("install", "-Data", $autoData, "-ReleaseDir", $dist, "-NoBuild")
    } finally {
        Pop-Location
    }
    Assert-True ($res.Code -eq 0) ("auto-find install failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("Found NSD3Recomp:")) "auto-find did not print the folder it found"
    Assert-True ($res.Output.Contains("Result: D3RPC $relVersion is installed")) "auto-find install did not print the final result"
    Assert-InstalledDrop $autoRecomp $drop

    Push-Location (Join-Path $autoRecomp "src\recomp")
    try {
        $res = Invoke-Installer @("install", "-Data", $autoData, "-ReleaseDir", $dist, "-DryRun", "-NoBuild")
    } finally {
        Pop-Location
    }
    Assert-True ($res.Code -eq 0) ("auto-find from inside NSD3Recomp failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("Found NSD3Recomp:")) "auto-find upward did not print the folder it found"
    Assert-True ($res.Output.Contains("Result: dry run complete")) "dry run did not print the final result"
    Ok "install finds NSD3Recomp from a parent folder and from inside it without -Recomp"

    $multiBase = Join-Path $work "multiple"
    New-Recomp (Join-Path $multiBase "one\NSD3Recomp") $relBase
    New-Recomp (Join-Path $multiBase "two\NSD3Recomp") $relBase
    $multiData = Join-Path $multiBase "data"
    New-Data $multiData
    Push-Location $multiBase
    try {
        $res = Invoke-Installer @("install", "-Data", $multiData, "-ReleaseDir", $dist, "-NoBuild")
    } finally {
        Pop-Location
    }
    Assert-True ($res.Code -ne 0) "install passed with several NSD3Recomp folders"
    Assert-True ($res.Output.Contains("several NSD3Recomp folders found")) "several folders gave the wrong error"
    Assert-True ($res.Output.Contains("-Recomp 'C:\path\to\NSD3Recomp'")) "several folders gave no -Recomp hint"
    Assert-True (-not $res.Output.Contains("At line:")) "several folders printed a raw PowerShell error record"
    Ok "several NSD3Recomp folders give a clear choice hint"

    $noneBase = Join-Path $work "norecomp"
    New-Item -ItemType Directory -Force -Path $noneBase | Out-Null
    $oldProfile = $env:USERPROFILE
    $oldLocalAppData = $env:LOCALAPPDATA
    try {
        $env:USERPROFILE = $noneBase
        $env:LOCALAPPDATA = Join-Path $noneBase "local"
        Push-Location $noneBase
        try {
            $res = Invoke-Installer @("install", "-ReleaseDir", $dist, "-NoBuild")
            $oldPs1 = $env:D3RPC_TEST_INSTALL_PS1
            try {
                $env:D3RPC_TEST_INSTALL_PS1 = $installPs1
                $iexScript = '$code = [IO.File]::ReadAllText($env:D3RPC_TEST_INSTALL_PS1); $code | Invoke-Expression; Write-Output "D3RPC_SESSION_STILL_OPEN"'
                $resIex = Invoke-Native -Exe $script:PowerShellExe -Arguments @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $iexScript)
            } finally {
                $env:D3RPC_TEST_INSTALL_PS1 = $oldPs1
            }
        } finally {
            Pop-Location
        }
    } finally {
        $env:USERPROFILE = $oldProfile
        $env:LOCALAPPDATA = $oldLocalAppData
    }
    Assert-True ($res.Code -ne 0) "install passed with no NSD3Recomp folder"
    Assert-True ($res.Output.Contains("no NSD3Recomp folder found")) "no folder gave the wrong error"
    Assert-True ($res.Output.Contains("-Recomp 'C:\path\to\NSD3Recomp'")) "no folder gave no -Recomp hint"
    Assert-True (-not $res.Output.Contains("At line:")) "no folder printed a raw PowerShell error record"
    Assert-True ($resIex.Code -eq 0) ("an iex failure closed PowerShell: " + $resIex.Output.Trim())
    Assert-True ($resIex.Output.Contains("D3RPC_SESSION_STILL_OPEN")) "an iex failure closed the PowerShell session"
    Assert-True ($resIex.Output.Contains("no NSD3Recomp folder found")) "an iex failure gave the wrong error"
    Assert-True (-not $resIex.Output.Contains("At line:")) "an iex failure printed a raw PowerShell error record"
    Ok "a missing NSD3Recomp folder gives a clear hint and an iex failure keeps the session open"

    $rlRecomp = Join-Path $work "reclauncher\NSD3Recomp"
    $rlRoot = Join-Path $rlRecomp "recompdata"
    $rlData = Join-Path $rlRoot "ps4"
    $rlSwitch = Join-Path $rlRoot "switch"
    New-Recomp $rlRecomp $relBase
    New-Item -ItemType Directory -Force -Path (Join-Path $rlData "build") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $rlSwitch "build") | Out-Null
    Write-Text (Join-Path $rlData "build\CMakeCache.txt") "CMAKE_BUILD_TYPE:STRING=Release`n"
    Write-Text (Join-Path $rlData "build\d3.exe") ""
    Write-Text (Join-Path $rlSwitch "build\d3.exe") ""
    $rlMods = Join-Path $rlRoot "mods.txt"
    $rlModsText = "# RecompLauncher settings`ndiscord = 1`nrender_size = 1920x1080`n"
    Write-Text $rlMods $rlModsText
    Write-Text (Join-Path $rlRoot "games.txt") ("ps4`nswitch`n")
    $res = Invoke-Installer @("install", "-Recomp", $rlRecomp, "-ReleaseDir", $dist, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("RecompLauncher install failed: " + $res.Output.Trim())
    Assert-InstalledDrop $rlRecomp $drop
    Assert-True ($res.Output.Contains("settings file: " + $rlMods)) "RecompLauncher settings path was not shown"
    Assert-True (Has-Line $rlMods "discord_app = 962491557716566056") "RecompLauncher shared mods.txt has no discord_app"
    Assert-True (Has-Line $rlMods "discord_act_images = 0") "RecompLauncher shared mods.txt has no discord_act_images"
    Assert-True (Has-Line $rlMods "render_size = 1920x1080") "RecompLauncher shared mods.txt lost its launcher line"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $rlData "saves\mods.txt"))) "RecompLauncher install wrote saves/mods.txt"
    Assert-True (Test-Path -LiteralPath (Join-Path $rlData "d3rpc-installer\state.json") -PathType Leaf) "RecompLauncher install state is not in the ps4 data folder"
    $res = Invoke-Installer @("uninstall", "-Recomp", $rlRecomp, "-NoBuild")
    Assert-True ($res.Code -eq 0) ("RecompLauncher uninstall failed: " + $res.Output.Trim())
    Assert-True ((Read-Text $rlMods) -eq $rlModsText) "RecompLauncher uninstall did not restore the shared mods.txt"
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $rlData "d3rpc-installer"))) "RecompLauncher uninstall left state behind"
    Ok "RecompLauncher install uses the shared mods.txt and finds the ps4 data folder"

    $cmdBase = Join-Path $work "install cmd test"
    $cmdRecomp = Join-Path $cmdBase "Games\NSD3Recomp"
    $cmdData = Join-Path $cmdBase "Games\data folder"
    New-Recomp $cmdRecomp $relBase
    New-Data $cmdData
    $cmdPath = Join-Path $root "tools\install.cmd"
    Assert-True (Test-Path -LiteralPath $cmdPath -PathType Leaf) "tools\install.cmd is missing"
    Push-Location $cmdBase
    try {
        $res = Invoke-Native -Exe $cmdPath -Arguments @("install", "-Data", $cmdData, "-ReleaseDir", $dist, "-NoBuild")
    } finally {
        Pop-Location
    }
    Assert-True ($res.Code -eq 0) ("install.cmd failed: " + $res.Output.Trim())
    Assert-True ($res.Output.Contains("Result: D3RPC $relVersion is installed")) "install.cmd did not print the final result"
    Assert-InstalledDrop $cmdRecomp $drop
    $cmdTmp = @(Get-ChildItem -LiteralPath $cmdData -Filter ".d3rpc-install-tmp-*" -ErrorAction SilentlyContinue)
    Assert-True ($cmdTmp.Count -eq 0) "install.cmd left a temp folder"
    Ok "install.cmd runs from another folder, passes arguments and finds NSD3Recomp"
} catch {
    Write-Host ("FAIL: " + $_.Exception.Message)
    $exitCode = 1
} finally {
    if ($work -and (Test-Path -LiteralPath $work)) {
        Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($exitCode -eq 0) {
    Write-Host "install windows test: ok, $($script:Checks) checks"
}
exit $exitCode
