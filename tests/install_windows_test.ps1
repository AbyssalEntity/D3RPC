# Test tools/install.ps1 and the Windows .cmd wrappers on a Windows runner.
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
    Copy-Item -LiteralPath $From -Destination $To -Force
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

$script:PowerShellExe = (Get-Command powershell.exe -ErrorAction Stop).Source

function Invoke-Installer {
    param([string[]]$InstallerArgs)
    $allArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $installPs1) + $InstallerArgs
    return Invoke-Native -Exe $script:PowerShellExe -Arguments $allArgs
}

function New-Recomp {
    param([string]$Dir, [string]$Version)
    Write-Text (Join-Path $Dir "release.txt") ("NSD3Recomp v$Version`nNSD3Recomp deadbeef`n")
    Write-Text (Join-Path $Dir "src\recomp\CMakeLists.txt") "upstream cmake`n"
    Write-Text (Join-Path $Dir "src\recomp\src\mods\dev.cpp") "upstream dev`n"
    Write-Text (Join-Path $Dir "src\recomp\src\host\discord.cpp") "upstream discord`n"
    Write-Text (Join-Path $Dir "src\recomp\src\host\mod_settings.cpp") "upstream mod_settings`n"
    Write-Text (Join-Path $Dir "src\recomp\src\mods\presence.cpp") "upstream presence`n"
    Write-Text (Join-Path $Dir "src\recomp\src\compat\d3_mod_settings.h") "upstream compat`n"
    $rows = @(
        "namespace D3ModRows {",
        "// local mod row line",
        "}  // namespace D3ModRows"
    )
    Write-Text (Join-Path $Dir "src\recomp\src\mods\mod_rows.h") (($rows -join "`n") + "`n")
    $options = @(
        '// local mod options line',
        'const ModPage sgarModPages[] = {',
        '    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),',
        '};',
        '#undef D3_MOD_PAGE',
        'const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));',
        'void sAddRestart(SelectionArray & tList, int32 nPage)',
        '{',
        '    if (nPage == PAGE_LOOT) return;',
        '}',
        'CRefString D3ModOptionsTooltip(const Selection & tSelection)',
        '{',
        '    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)',
        '    {',
        '        return CRefString("local mod page");',
        '    }',
        '    return StringListFetch(tSelection.m_sToolTip);',
        '}'
    )
    Write-Text (Join-Path $Dir "src\recomp\src\mods\options_page.inc") (($options -join "`n") + "`n")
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
    $stage = Join-Path $work ("stage-" + [IO.Path]::GetFileName($Dist))
    $drop = Join-Path $stage "D3RPC"
    foreach ($name in @("README.txt", "LICENSE", "NOTICE.txt")) {
        Copy-File (Join-Path $root $name) (Join-Path $drop $name)
    }
    Write-Text (Join-Path $drop "VERSION") ($Version + "`n")
    Copy-File (Join-Path $root "settings\mods.txt") (Join-Path $drop "settings\mods.txt")

    $srcRecomp = (Get-Item -LiteralPath (Join-Path $root "src\recomp")).FullName
    foreach ($f in (Get-ChildItem -LiteralPath $srcRecomp -Recurse -File)) {
        $rel = $f.FullName.Substring($srcRecomp.Length).TrimStart([char[]]@('\', '/'))
        Copy-File $f.FullName (Join-Path $drop ("src\recomp\" + $rel))
    }
    Copy-File (Join-Path $root "src\windows\host\discord.cpp") (Join-Path $drop "src\recomp\src\host\discord.cpp")

    foreach ($name in @("d3rpc.py", "check.sh", "find-data.sh", "settings.sh", "doctor.sh", "install.sh", "install.ps1")) {
        Copy-File (Join-Path $root ("tools\" + $name)) (Join-Path $drop ("tools\" + $name))
    }
    foreach ($f in (Get-ChildItem -LiteralPath (Join-Path $root "tools\windows") -Filter "*.cmd" -File)) {
        Copy-File $f.FullName (Join-Path $drop ("tools\" + $f.Name))
    }

    $dropAbs = (Get-Item -LiteralPath $drop).FullName.TrimEnd([char[]]@('\', '/'))
    $manifest = New-Object 'System.Collections.Generic.List[string]'
    $manifest.Add("path bytes sha256")
    foreach ($f in (Get-ChildItem -LiteralPath $drop -Recurse -File | Sort-Object FullName)) {
        $rel = $f.FullName.Substring($dropAbs.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        $short = (Get-Sha256 $f.FullName).Substring(0, 16)
        $manifest.Add("$rel $($f.Length) $short")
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
    foreach ($rel in @(
        "src\host\discord.cpp",
        "src\host\mod_settings.cpp",
        "src\host\presence_activity.h",
        "src\host\sheet_json.h",
        "src\host\sheet_post.h",
        "src\mods\presence.cpp",
        "src\mods\d3rpc_options.h",
        "src\compat\d3_mod_settings.h"
    )) {
        $got = Join-Path $Recomp ("src\recomp\" + $rel)
        $want = Join-Path $Drop ("src\recomp\" + $rel)
        Assert-True (Test-Path -LiteralPath $got -PathType Leaf) "missing installed file: $rel"
        Assert-True ((Get-Sha256 $got) -eq (Get-Sha256 $want)) "installed $rel does not match the release zip"
    }
    $rows = Read-Text (Join-Path $Recomp "src\recomp\src\mods\mod_rows.h")
    Assert-True ($rows.Contains('#include "d3rpc_options.h"')) "mod_rows.h does not include d3rpc_options.h"
    Assert-True ($rows.Contains("// local mod row line")) "mod_rows.h lost the local mod line"
    $opts = Read-Text (Join-Path $Recomp "src\recomp\src\mods\options_page.inc")
    Assert-True ($opts.Contains('D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC')) "options_page.inc has no Mods: D3RPC page entry"
    Assert-True ($opts.Contains("if (nPage == PAGE_D3RPC) return;")) "options_page.inc does not skip Restart now for D3RPC"
    Assert-True ($opts.Contains("// local mod options line")) "options_page.inc lost the local mod line"
}

try {
    $work = Join-Path ([IO.Path]::GetTempPath()) ("d3rpc-win-test-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $work | Out-Null

    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($installPs1, [ref]$tokens, [ref]$parseErrors)
    Assert-True (-not $parseErrors -or $parseErrors.Count -eq 0) ("install.ps1 does not parse: " + (($parseErrors | ForEach-Object { $_.Message }) -join "; "))
    Ok "install.ps1 parses in Windows PowerShell $($PSVersionTable.PSVersion)"

    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $pythonCommand) { $pythonCommand = Get-Command python -ErrorAction SilentlyContinue }
    Assert-True ($null -ne $pythonCommand) "python was not found on PATH"
    $pythonExe = $pythonCommand.Source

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

    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $dist)
    Assert-True ($res.Code -eq 0) ("install failed: " + $res.Output.Trim())
    Assert-InstalledDrop $recomp $drop
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\backup\src\host\discord.cpp")) -eq "upstream discord") "original discord.cpp was not backed up"
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\backup\src\mods\presence.cpp")) -eq "upstream presence") "original presence.cpp was not backed up"
    Assert-True (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer\drop\LICENSE") -PathType Leaf) "LICENSE was not kept"
    Assert-True (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer\drop\NOTICE.txt") -PathType Leaf) "NOTICE.txt was not kept"
    Assert-True (Test-Path -LiteralPath (Join-Path $data "d3rpc-installer\drop\VERSION") -PathType Leaf) "VERSION was not kept"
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
    $tmpDirs = @(Get-ChildItem -LiteralPath $data -Filter ".d3rpc-install-tmp-*" -ErrorAction SilentlyContinue)
    Assert-True ($tmpDirs.Count -eq 0) "temp folder left behind"
    Ok "install copies the drop, backs up originals, merges settings and keeps saves"

    $modsHash = Get-Sha256 $mods
    $dropHash = Get-Sha256 (Join-Path $recomp "src\recomp\src\host\discord.cpp")
    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $dist)
    Assert-True ($res.Code -eq 0) ("second install failed: " + $res.Output.Trim())
    Assert-True ((Get-Sha256 $mods) -eq $modsHash) "re-run changed mods.txt"
    Assert-True ((Get-Sha256 (Join-Path $recomp "src\recomp\src\host\discord.cpp")) -eq $dropHash) "re-run changed a drop file"
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\backup\src\host\discord.cpp")) -eq "upstream discord") "re-run overwrote the original backup"
    $appLines = @(Get-Lines $mods | Where-Object { $_ -match '^discord_app\s*=' })
    Assert-True ($appLines.Count -eq 1) "re-run duplicated a setting"
    Ok "re-run is safe and idempotent"

    $upVersion = $relBase + "-" + ([int]($relVersion -replace '^.*-', '') + 1)
    $upDist = Join-Path $work "dist-up"
    New-Item -ItemType Directory -Force -Path $upDist | Out-Null
    $upDrop = New-ReleaseFixture $upDist $upVersion
    $res = Invoke-Installer @("install", "-Recomp", $recomp, "-Data", $data, "-ReleaseDir", $upDist)
    Assert-True ($res.Code -eq 0) ("upgrade install failed: " + $res.Output.Trim())
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\drop\VERSION")) -eq $upVersion) "upgrade kept the wrong VERSION"
    $stateLines = Get-Lines (Join-Path $data "d3rpc-installer\state")
    $stateVersion = @($stateLines | Where-Object { $_.StartsWith("version`t") } | Select-Object -First 1)
    Assert-True ($stateVersion.Count -eq 1 -and $stateVersion[0] -eq ("version`t" + $upVersion)) "upgrade wrote the wrong state version: $stateVersion"
    Assert-True ($res.Output.Contains("D3RPC $upVersion installed")) "upgrade message has the wrong version"
    Assert-True ((Get-Sha256 $mods) -eq $modsHash) "upgrade changed mods.txt"
    Assert-True ((Get-TrimmedText (Join-Path $data "d3rpc-installer\backup\src\host\discord.cpp")) -eq "upstream discord") "upgrade overwrote the original backup"
    Ok "upgrade records the new release version in installer state"

    $tools = Join-Path $drop "tools"
    $oldPython = $env:D3RPC_PYTHON
    $oldData = $env:D3_DATA
    try {
        $env:D3RPC_PYTHON = $pythonExe
        $env:D3_DATA = $data

        $w = Invoke-Native -Exe (Join-Path $tools "find-data.cmd") -Arguments @()
        Assert-True ($w.Code -eq 0) ("find-data.cmd failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Trim() -eq $data) ("find-data.cmd returned the wrong folder: " + $w.Output.Trim())

        $w = Invoke-Native -Exe (Join-Path $tools "settings.cmd") -Arguments @($data, "list")
        Assert-True ($w.Code -eq 0) ("settings.cmd list failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Contains("discord = 0")) "settings.cmd list missed discord"
        Assert-True ($w.Output.Contains("discord_app = 962491557716566056")) "settings.cmd list missed discord_app"

        $w = Invoke-Native -Exe (Join-Path $tools "settings.cmd") -Arguments @($data, "get", "discord")
        Assert-True ($w.Code -eq 0) ("settings.cmd get failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Trim() -eq "0") ("settings.cmd get returned the wrong value: " + $w.Output.Trim())

        $w = Invoke-Native -Exe (Join-Path $tools "check.cmd") -Arguments @($data, $recomp)
        Assert-True ($w.Code -eq 0) ("check.cmd failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Contains("RESULT: discord off (0).")) "check.cmd result line is missing"
        Assert-True ($w.Output.Contains("src/host/discord.cpp")) "check.cmd did not list the drop files"

        $w = Invoke-Native -Exe (Join-Path $tools "doctor.cmd") -Arguments @($data, $recomp)
        Assert-True ($w.Code -eq 0) ("doctor.cmd failed: " + $w.Output.Trim())
        Assert-True ($w.Output.Contains("D3RPC doctor report")) "doctor.cmd report is missing"
        Assert-True ($w.Output.Contains("drop files complete")) "doctor.cmd did not see the complete drop"
    } finally {
        if ($null -eq $oldPython) { Remove-Item Env:D3RPC_PYTHON -ErrorAction SilentlyContinue } else { $env:D3RPC_PYTHON = $oldPython }
        if ($null -eq $oldData) { Remove-Item Env:D3_DATA -ErrorAction SilentlyContinue } else { $env:D3_DATA = $oldData }
    }
    Ok "the .cmd wrappers run find-data, settings, check and doctor"

    Write-Text (Join-Path $recomp "src\recomp\src\host\discord.cpp") "broken`n"
    Remove-Item -LiteralPath (Join-Path $recomp "src\recomp\src\host\presence_activity.h") -Force
    $kept = @(Get-Lines $mods | Where-Object { $_ -notmatch '^discord_act_images\s*=' })
    Write-Text $mods (($kept -join "`n") + "`n")
    $res = Invoke-Installer @("repair", "-Recomp", $recomp, "-Data", $data)
    Assert-True ($res.Code -eq 0) ("repair failed: " + $res.Output.Trim())
    Assert-InstalledDrop $recomp $drop
    Assert-True (Has-Line $mods "discord_act_images = 0") "repair did not restore the missing setting"
    Assert-True ((Get-Sha256 $save) -eq $saveHash) "repair changed a save file"
    Ok "repair restores damaged or missing drop files and settings offline"

    $modsText = Read-Text $mods
    $modsText = [regex]::Replace($modsText, '(?m)^discord_app\s*=.*$', 'discord_app = 12345')
    Write-Text $mods $modsText
    $res = Invoke-Installer @("uninstall", "-Data", $data)
    Assert-True ($res.Code -eq 0) ("uninstall failed: " + $res.Output.Trim())
    Assert-True ((Get-TrimmedText (Join-Path $recomp "src\recomp\src\host\discord.cpp")) -eq "upstream discord") "discord.cpp was not restored"
    Assert-True ((Get-TrimmedText (Join-Path $recomp "src\recomp\src\host\mod_settings.cpp")) -eq "upstream mod_settings") "mod_settings.cpp was not restored"
    Assert-True ((Get-TrimmedText (Join-Path $recomp "src\recomp\src\mods\presence.cpp")) -eq "upstream presence") "presence.cpp was not restored"
    Assert-True ((Get-TrimmedText (Join-Path $recomp "src\recomp\src\compat\d3_mod_settings.h")) -eq "upstream compat") "d3_mod_settings.h was not restored"
    $rows = Read-Text (Join-Path $recomp "src\recomp\src\mods\mod_rows.h")
    Assert-True ($rows.Contains("// local mod row line")) "mod_rows.h local mod line was not restored"
    Assert-True (-not $rows.Contains('#include "d3rpc_options.h"')) "mod_rows.h kept the D3RPC include after uninstall"
    $opts = Read-Text (Join-Path $recomp "src\recomp\src\mods\options_page.inc")
    Assert-True ($opts.Contains("// local mod options line")) "options_page.inc local mod line was not restored"
    Assert-True (-not $opts.Contains("Mods: D3RPC")) "options_page.inc kept the D3RPC page after uninstall"
    foreach ($rel in @(
        "src\host\presence_activity.h",
        "src\host\sheet_json.h",
        "src\host\sheet_post.h",
        "src\mods\d3rpc_options.h"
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
    Ok "uninstall restores originals, removes added files and keeps user edits"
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
