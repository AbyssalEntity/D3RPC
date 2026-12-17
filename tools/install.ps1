# D3RPC installer. Usage: install.ps1 [install|repair|uninstall] [options]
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

function Fail([string]$Message) {
    [Console]::Error.WriteLine("${Prog}: $Message")
    exit 1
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

function Get-Sha256([string]$Path) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant()
}

function Test-SafeRel([string]$Rel) {
    if ([string]::IsNullOrEmpty($Rel)) { return $false }
    if ($Rel.Contains("\")) { return $false }
    if ($Rel.StartsWith("/") -or $Rel -match '^[A-Za-z]:') { return $false }
    $parts = $Rel.Split("/")
    foreach ($p in $parts) {
        if ($p -eq "..") { return $false }
    }
    return $true
}

function Test-DataFolder([string]$Dir) {
    if (-not (Test-Path -LiteralPath (Join-Path $Dir "saves") -PathType Container)) { return $false }
    return ((Test-Path -LiteralPath (Join-Path $Dir "saves\mods.txt")) -or
            (Test-Path -LiteralPath (Join-Path $Dir "logs\d3.log")) -or
            (Test-Path -LiteralPath (Join-Path $Dir "build\d3.exe")) -or
            (Test-Path -LiteralPath (Join-Path $Dir "build\d3")))
}

function Test-RecompFolder([string]$Dir) {
    if (-not (Test-Path -LiteralPath (Join-Path $Dir "src\recomp") -PathType Container)) { return $false }
    return ((Test-Path -LiteralPath (Join-Path $Dir "src\recomp\CMakeLists.txt")) -or
            (Test-Path -LiteralPath (Join-Path $Dir "src\recomp\src\mods\dev.cpp")))
}

function Find-Recomp {
    if ($Recomp) {
        if (-not (Test-Path -LiteralPath $Recomp -PathType Container)) { Fail "NSD3Recomp folder not found: $Recomp" }
        $script:Recomp = (Resolve-Path -LiteralPath $Recomp).Path
        if (-not (Test-RecompFolder $script:Recomp)) {
            Fail "not an NSD3Recomp folder (no src\recomp\CMakeLists.txt): $($script:Recomp)"
        }
        return
    }
    $roots = @()
    if ($PWD) { $roots += $PWD.Path }
    $roots += (Join-Path $HOME "Games")
    $roots += (Join-Path $HOME "games")
    if ($env:LOCALAPPDATA) { $roots += (Join-Path $env:LOCALAPPDATA "NSD3Recomp") }
    $roots += "C:\Program Files (x86)\Steam\steamapps\common"
    $roots += "C:\Program Files\Steam\steamapps\common"
    $found = @()
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        $files = Get-ChildItem -LiteralPath $root -Filter "release.txt" -Recurse -Depth 5 -File -ErrorAction SilentlyContinue
        foreach ($f in $files) {
            $dir = $f.DirectoryName
            if (-not (Test-RecompFolder $dir)) { continue }
            $first = (Get-Content -LiteralPath $f.FullName -TotalCount 1 -ErrorAction SilentlyContinue)
            if ($first -notmatch '^NSD3Recomp\s') { continue }
            $abs = (Resolve-Path -LiteralPath $dir).Path
            if ($found -notcontains $abs) { $found += $abs }
        }
    }
    if ($found.Count -eq 0) { Fail "no NSD3Recomp folder found. Run from the NSD3Recomp folder itself, or give it with -Recomp C:\path\to\NSD3Recomp" }
    if ($found.Count -gt 1) { Fail ("several NSD3Recomp folders found: " + ($found -join ", ") + ". Choose one with -Recomp") }
    $script:Recomp = $found[0]
}

function Find-Data {
    if ($Data) {
        if (-not (Test-Path -LiteralPath $Data -PathType Container)) { Fail "data folder not found: $Data" }
        $script:Data = (Resolve-Path -LiteralPath $Data).Path
        if (-not (Test-Path -LiteralPath (Join-Path $script:Data "saves") -PathType Container)) {
            Fail "not a game data folder (no saves\ in it): $($script:Data)"
        }
        return
    }
    if ($env:D3_DATA) {
        if (Test-DataFolder $env:D3_DATA) {
            $script:Data = (Resolve-Path -LiteralPath $env:D3_DATA).Path
            return
        }
        Fail "D3_DATA=$($env:D3_DATA) is not a data folder (no saves\ in it)"
    }
    $found = @()
    if ($script:Recomp) {
        $parent = Split-Path -Parent $script:Recomp
        $candidates = @((Join-Path $script:Recomp "recompdata"), (Join-Path $parent "recompdata"), (Join-Path $parent "data"))
        if ($PWD) { $candidates += (Join-Path $PWD.Path "recompdata") }
        foreach ($c in $candidates) {
            if ((Test-Path -LiteralPath $c -PathType Container) -and (Test-DataFolder $c)) {
                $abs = (Resolve-Path -LiteralPath $c).Path
                if ($found -notcontains $abs) { $found += $abs }
            }
        }
        if ($found.Count -eq 0 -and (Test-Path -LiteralPath $parent -PathType Container)) {
            $saves = Get-ChildItem -LiteralPath $parent -Filter "saves" -Recurse -Depth 4 -Directory -ErrorAction SilentlyContinue
            foreach ($s in $saves) {
                $dir = Split-Path -Parent $s.FullName
                if (Test-DataFolder $dir) {
                    $abs = (Resolve-Path -LiteralPath $dir).Path
                    if ($found -notcontains $abs) { $found += $abs }
                }
            }
        }
    } else {
        $roots = @()
        if ($PWD) { $roots += $PWD.Path }
        $roots += (Join-Path $HOME "Games")
        $roots += (Join-Path $HOME "games")
        if ($env:LOCALAPPDATA) { $roots += (Join-Path $env:LOCALAPPDATA "NSD3Recomp") }
        foreach ($root in $roots) {
            if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
            $saves = Get-ChildItem -LiteralPath $root -Filter "saves" -Recurse -Depth 5 -Directory -ErrorAction SilentlyContinue
            foreach ($s in $saves) {
                $dir = Split-Path -Parent $s.FullName
                if (Test-DataFolder $dir) {
                    $abs = (Resolve-Path -LiteralPath $dir).Path
                    if ($found -notcontains $abs) { $found += $abs }
                }
            }
        }
    }
    if ($found.Count -eq 0) {
        Fail "no game data folder found. Start NSD3Recomp once, or give it with -Data C:\path\to\data"
    }
    if ($found.Count -gt 1) {
        $picked = ""
        foreach ($hit in $found) {
            if ((Test-Path -LiteralPath (Join-Path $hit "d3rpc-installer\state")) -or
                (Test-Path -LiteralPath (Join-Path $hit "d3rpc-installer\state.json"))) { $picked = $hit; break }
        }
        if (-not $picked -and $Action -ne "uninstall") {
            $withSettings = @()
            foreach ($hit in $found) {
                $mods = Join-Path $hit "saves\mods.txt"
                if ((Test-Path -LiteralPath $mods) -and ((Get-Content -Raw -LiteralPath $mods -ErrorAction SilentlyContinue) -match '(?im)^\s*discord_app\b')) {
                    $withSettings += $hit
                }
            }
            if ($withSettings.Count -eq 1) { $picked = $withSettings[0] }
        }
        if (-not $picked) { Fail ("several game data folders found: " + ($found -join ", ") + ". Choose one with -Data") }
        $script:Data = $picked
    } else {
        $script:Data = $found[0]
    }
}

function Fetch-Url([string]$Url, [string]$Out) {
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing
    } catch {
        Fail "download failed: $Url (is the repository public yet?)"
    }
}

function Verify-ZipSum([string]$ZipPath, [string]$SumsPath) {
    if (-not (Test-Path -LiteralPath $SumsPath -PathType Leaf)) { Fail "no checksum file: $SumsPath" }
    $base = Split-Path -Leaf $ZipPath
    $want = ""
    foreach ($line in (Get-Content -LiteralPath $SumsPath)) {
        $t = $line.Trim()
        if (-not $t) { continue }
        $parts = $t -split '\s+', 2
        if ($parts.Count -lt 2) { continue }
        $name = $parts[1].Trim()
        if ($name.StartsWith("*")) { $name = $name.Substring(1) }
        if ($name -eq $base) { $want = $parts[0].ToLowerInvariant() }
    }
    if (-not $want) { Fail "$SumsPath has no checksum for $base" }
    $got = Get-Sha256 $ZipPath
    if ($want -ne $got) {
        Fail "checksum mismatch for ${base}: the file is not the published release (expected $want, got $got)"
    }
    Say "checksum ok: $base"
}

function Expand-ReleaseZip([string]$ZipPath, [string]$Dest) {
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $z = [IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        foreach ($e in $z.Entries) {
            $name = $e.FullName
            $norm = $name.Replace("\", "/")
            if ($norm.StartsWith("/") -or $norm -match '^[A-Za-z]:' -or ($norm.Split("/") -contains "..")) {
                Fail "unsafe path in zip: $name"
            }
        }
    } finally {
        $z.Dispose()
    }
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $Dest -Force
}

function Verify-Manifest([string]$Drop) {
    $manifest = Join-Path $Drop "MANIFEST.txt"
    if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) { Fail "release is incomplete: MANIFEST.txt is missing" }
    foreach ($need in @("VERSION", "LICENSE", "NOTICE.txt")) {
        if (-not (Test-Path -LiteralPath (Join-Path $Drop $need) -PathType Leaf)) {
            Fail "release is incomplete: $need is missing"
        }
    }
    $legacy = Test-Path -LiteralPath (Join-Path $Drop "src\recomp") -PathType Container
    $overlay = (Test-Path -LiteralPath (Join-Path $Drop "files") -PathType Container) -and
               (Test-Path -LiteralPath (Join-Path $Drop "PATCHES.json") -PathType Leaf) -and
               (Test-Path -LiteralPath (Join-Path $Drop "tools\overlay.py") -PathType Leaf)
    if (-not $legacy -and -not $overlay) {
        Fail "release is incomplete: src\recomp or overlay files are missing"
    }
    $count = 0
    $inEntries = $false
    $listed = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($line in (Get-Content -LiteralPath $manifest)) {
        $t = $line.TrimEnd("`r")
        if ($t -match '^path\s+bytes\s+sha256') { $inEntries = $true; continue }
        if ($t -match '^(\S+)\s+(\d+)\s+([0-9a-f]{16})$') {
            $rel = $Matches[1]
            $size = [int64]$Matches[2]
            $short = $Matches[3]
            if (-not (Test-SafeRel $rel)) { Fail "MANIFEST.txt has an unsafe path: $rel" }
            $file = Join-Path $Drop ($rel.Replace("/", "\"))
            if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
                Fail "release is incomplete: MANIFEST.txt lists a missing file: $rel"
            }
            $actualSize = (Get-Item -LiteralPath $file).Length
            if ($actualSize -ne $size) { Fail "release file has the wrong size: $rel" }
            $actualShort = (Get-Sha256 $file).Substring(0, 16)
            if ($actualShort -ne $short) { Fail "release file has the wrong checksum: $rel" }
            [void]$listed.Add($rel)
            $count++
        } elseif ($inEntries -and $t.Trim()) {
            Fail "MANIFEST.txt has a malformed line: $t"
        }
    }
    if ($count -eq 0) { Fail "MANIFEST.txt has no file entries" }
    $dropAbs = (Get-Abs $Drop)
    foreach ($f in (Get-ChildItem -LiteralPath $Drop -Recurse -File)) {
        $rel = $f.FullName.Substring($dropAbs.Length).TrimStart([char[]]@("\", "/")).Replace("\", "/")
        if ($rel -eq "MANIFEST.txt") { continue }
        if (-not $listed.Contains($rel)) { Fail "MANIFEST.txt does not list $rel" }
    }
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

$script:StateVersion = ""
$script:StateRecomp = ""
$script:StateData = ""
$script:OrigExists = @()
$script:OrigMissing = @()
$script:Installed = @()
$script:AddedSettingKeys = @()
$script:AddedSettingValues = @()

function Load-State([string]$StateFile) {
    $pendingKey = ""
    foreach ($line in (Get-Content -LiteralPath $StateFile)) {
        $parts = $line -split "`t", 2
        $kind = $parts[0]
        $value = if ($parts.Count -gt 1) { $parts[1] } else { "" }
        switch ($kind) {
            "version" { $script:StateVersion = $value }
            "recomp" { $script:StateRecomp = $value }
            "data" { $script:StateData = $value }
            "orig_exists" { $script:OrigExists += $value }
            "orig_missing" { $script:OrigMissing += $value }
            "installed" { $script:Installed += $value }
            "added_setting_key" { $pendingKey = $value }
            "added_setting_value" {
                $script:AddedSettingKeys += $pendingKey
                $script:AddedSettingValues += $value
                $pendingKey = ""
            }
        }
    }
}

function Write-State([string]$StateFile) {
    $lines = @()
    $lines += "version`t$($script:StateVersion)"
    $lines += "recomp`t$($script:StateRecomp)"
    $lines += "data`t$($script:StateData)"
    foreach ($rel in $script:OrigExists) { $lines += "orig_exists`t$rel" }
    foreach ($rel in $script:OrigMissing) { $lines += "orig_missing`t$rel" }
    foreach ($rel in $script:Installed) { $lines += "installed`t$rel" }
    for ($i = 0; $i -lt $script:AddedSettingKeys.Count; $i++) {
        $lines += "added_setting_key`t$($script:AddedSettingKeys[$i])"
        $lines += "added_setting_value`t$($script:AddedSettingValues[$i])"
    }
    $tmp = "$StateFile.tmp"
    [IO.File]::WriteAllText($tmp, (($lines -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $StateFile -Force
}

function Test-ModsKey([string]$Text, [string]$Name) {
    foreach ($line in ($Text -split "`n")) {
        $t = $line.TrimEnd("`r").TrimStart([char]0xFEFF).TrimStart()
        if (-not $t) { continue }
        $c = $t.Substring(0, 1)
        if ($c -eq "#" -or $c -eq ";" -or $c -eq "[") { continue }
        $kv = $t -split '[ \t=]+'
        if ($kv[0] -eq $Name) { return $true }
    }
    return $false
}

function Merge-Settings([string]$SettingsPath) {
    $modsFile = Join-Path $Data "saves\mods.txt"
    if (-not (Test-Path -LiteralPath $SettingsPath -PathType Leaf)) { Fail "release is incomplete: settings\mods.txt is missing" }
    if (-not (Test-Path -LiteralPath (Join-Path $Data "saves") -PathType Container)) {
        Fail "not a game data folder (no saves\ in it): $Data"
    }
    $text = ""
    if (Test-Path -LiteralPath $modsFile -PathType Leaf) {
        $text = [IO.File]::ReadAllText($modsFile)
        if ($null -eq $text) { $text = "" }
        if ($text.Length -gt 0 -and $text[0] -eq [char]0xFEFF) { $text = $text.Substring(1) }
    }
    $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $changed = $false
    foreach ($line in (Get-Content -LiteralPath $SettingsPath)) {
        $t = $line.TrimEnd("`r")
        if (-not $t) { continue }
        $c = $t.Substring(0, 1)
        if ($c -eq "#" -or $c -eq ";" -or $c -eq "[") { continue }
        if ($t -notmatch '=') { continue }
        $idx = $t.IndexOf("=")
        $key = $t.Substring(0, $idx).Trim()
        $value = $t.Substring($idx + 1).Trim()
        if (-not $key) { continue }
        if (Test-ModsKey $text $key) { continue }
        if ($text.Length -gt 0 -and -not $text.EndsWith("`n")) { $text += $nl }
        $text += "$key = $value$nl"
        $changed = $true
        if ($script:AddedSettingKeys -notcontains $key) {
            $script:AddedSettingKeys += $key
            $script:AddedSettingValues += $value
        }
        Say "settings: added $key = $value to $modsFile"
    }
    if ($changed -or -not (Test-Path -LiteralPath $modsFile -PathType Leaf)) {
        $tmp = "$modsFile.d3rpc-tmp"
        [IO.File]::WriteAllText($tmp, $text, (New-Object System.Text.UTF8Encoding($false)))
        Move-Item -LiteralPath $tmp -Destination $modsFile -Force
    }
}

function Remove-AddedSettings {
    $modsFile = Join-Path $Data "saves\mods.txt"
    if (-not (Test-Path -LiteralPath $modsFile -PathType Leaf)) { return }
    $text = [IO.File]::ReadAllText($modsFile)
    if ($null -eq $text) { return }
    if ($text.Length -gt 0 -and $text[0] -eq [char]0xFEFF) { $text = $text.Substring(1) }
    $lines = $text -split "`n"
    $kept = @()
    foreach ($line in $lines) {
        $drop = $false
        $t = $line.TrimEnd("`r")
        $trimmed = $t.TrimStart()
        if ($trimmed) {
            $c = $trimmed.Substring(0, 1)
            if ($c -ne "#" -and $c -ne ";" -and $c -ne "[") {
                $kv = $trimmed -split '[ \t=]+'
                $key = $kv[0]
                $pos = [Array]::IndexOf($script:AddedSettingKeys, $key)
                if ($pos -ge 0) {
                    $cur = $trimmed
                    $cur = $cur -replace '^[^ \t=]+[ \t]*=?[ \t]*', ''
                    $cur = $cur.TrimEnd()
                    if ($cur -eq $script:AddedSettingValues[$pos]) { $drop = $true }
                }
            }
        }
        if (-not $drop) { $kept += $line }
    }
    $newText = $kept -join "`n"
    if ($newText -ne $text) {
        $tmp = "$modsFile.d3rpc-tmp"
        [IO.File]::WriteAllText($tmp, $newText, (New-Object System.Text.UTF8Encoding($false)))
        Move-Item -LiteralPath $tmp -Destination $modsFile -Force
    }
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

function Get-PatchedMenuRows([string]$Path) {
    $text = [IO.File]::ReadAllText($Path)
    if ($text.Contains('#include "d3rpc_options.h"')) { return $text }
    $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $marker = "}  // namespace D3ModRows"
    $idx = $text.LastIndexOf($marker)
    if ($idx -lt 0) { Fail "cannot add the Mods > D3RPC rows to $Path (is mod_rows.h changed?)" }
    $lineStart = $text.LastIndexOf("`n", $idx)
    if ($lineStart -lt 0) { $lineStart = 0 } else { $lineStart += 1 }
    $block = "// D3RPC: the rows of the in-game Mods > D3RPC page." + $nl +
             '#include "d3rpc_options.h"' + $nl + $nl
    $text = $text.Substring(0, $lineStart) + $block + $text.Substring($lineStart)
    return $text
}

function Patch-MenuRows([string]$Path) {
    $before = [IO.File]::ReadAllText($Path)
    $after = Get-PatchedMenuRows $Path
    if ($after -ne $before) {
        [IO.File]::WriteAllText($Path, $after, (New-Object System.Text.UTF8Encoding($false)))
    }
}

function Get-PatchedMenuOptions([string]$Path) {
    $text = [IO.File]::ReadAllText($Path)
    $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
    if (-not $text.Contains('const int32 PAGE_D3RPC = cnModPages - 1;')) {
        if ($text.Contains('PAGE_D3RPC')) { Fail "cannot add PAGE_D3RPC to ${Path}: its name is already used" }
        $anchor = 'const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));'
        $idx = $text.IndexOf($anchor)
        if ($idx -lt 0) { Fail "cannot add PAGE_D3RPC to $Path (is cnModPages changed?)" }
        $at = $idx + $anchor.Length
        $line = 'const int32 PAGE_D3RPC = cnModPages - 1;  // D3RPC: its page is always added last'
        $text = $text.Substring(0, $at) + $nl + $line + $text.Substring($at)
    }
    if (-not $text.Contains('D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),')) {
        if ($text.Contains('Mods: D3RPC')) { Fail "cannot add the Mods > D3RPC page to ${Path}: its name is already used" }
        $start = $text.IndexOf('const ModPage sgarModPages[] = {' + $nl)
        if ($start -lt 0) { Fail "cannot add the Mods > D3RPC page to $Path (is sgarModPages changed?)" }
        $close = $text.IndexOf($nl + '};', $start)
        if ($close -lt 0) { Fail "cannot add the Mods > D3RPC page to $Path (is sgarModPages changed?)" }
        $entry = '    D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC'
        $text = $text.Substring(0, $close) + $nl + $entry + $text.Substring($close)
    }
    if (-not $text.Contains('if (nPage == PAGE_D3RPC) return;')) {
        $anchor = 'void sAddRestart(SelectionArray & tList, int32 nPage)' + $nl + '{' + $nl
        $idx = $text.IndexOf($anchor)
        if ($idx -lt 0) { Fail "cannot skip Restart now for the D3RPC page in $Path (is sAddRestart changed?)" }
        $at = $idx + $anchor.Length
        $line = '    if (nPage == PAGE_D3RPC) return;  // D3RPC: its rows need no restart' + $nl
        $text = $text.Substring(0, $at) + $line + $text.Substring($at)
    }
    if (-not $text.Contains('tSelection.m_eOptionID == MOD_TAB + PAGE_D3RPC')) {
        $anchor = '    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)' + $nl
        $idx = $text.IndexOf($anchor)
        if ($idx -lt 0) { Fail "cannot add the D3RPC page description to $Path (is D3ModOptionsTooltip changed?)" }
        $branch = '    if ((int32)tSelection.m_eOptionID == MOD_TAB + PAGE_D3RPC && !d3_mods_reverted())' + $nl +
                  '    {' + $nl +
                  '        return CRefString("Discord presence: what your friends see on your Discord profile.");' + $nl +
                  '    }' + $nl
        $text = $text.Substring(0, $idx) + $branch + $text.Substring($idx)
    }
    return $text
}

function Patch-MenuOptions([string]$Path) {
    $before = [IO.File]::ReadAllText($Path)
    $after = Get-PatchedMenuOptions $Path
    if ($after -ne $before) {
        [IO.File]::WriteAllText($Path, $after, (New-Object System.Text.UTF8Encoding($false)))
    }
}

function Test-MenuFiles([string]$Root) {
    $rows = Join-Path $Root "src\recomp\src\mods\mod_rows.h"
    if (Test-Path -LiteralPath $rows -PathType Leaf) { $null = Get-PatchedMenuRows $rows }
    $options = Join-Path $Root "src\recomp\src\mods\options_page.inc"
    if (Test-Path -LiteralPath $options -PathType Leaf) { $null = Get-PatchedMenuOptions $options }
}

function Patch-MenuFiles([string]$Root) {
    $rows = Join-Path $Root "src\recomp\src\mods\mod_rows.h"
    if (-not (Test-Path -LiteralPath $rows -PathType Leaf)) { Fail "NSD3Recomp source file is missing: $rows" }
    Patch-MenuRows $rows
    $options = Join-Path $Root "src\recomp\src\mods\options_page.inc"
    if (-not (Test-Path -LiteralPath $options -PathType Leaf)) { Fail "NSD3Recomp source file is missing: $options" }
    Patch-MenuOptions $options
}

function Find-Python {
    foreach ($name in @("python3", "python")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    $py = Get-Command "py" -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    return ""
}

function Invoke-Overlay([string]$Drop, [string]$Mode) {
    $python = Find-Python
    if (-not $python) { Fail "Python 3 is needed to apply the D3RPC overlay" }
    $overlay = Join-Path $Drop "tools\overlay.py"
    if (-not (Test-Path -LiteralPath $overlay -PathType Leaf)) {
        $overlay = Join-Path $PSScriptRoot "overlay.py"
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

function Rebuild-AfterChange {
    if ($NoBuild) {
        Say "Skipped the build (-NoBuild). Build NSD3Recomp again before you start the game."
        return
    }
    $build = Join-Path $Data "build"
    if (-not (Test-Path -LiteralPath (Join-Path $build "CMakeCache.txt") -PathType Leaf)) {
        Say "No build folder found in $build. One full build is needed before the game can use the changes."
        return
    }
    $cmake = Find-CMake
    if (-not $cmake) {
        Warn "cmake is not on PATH and no bundled cmake was found in $($script:Recomp)\toolchain; rebuild with NSD3Recomp.exe --rebuild --data=`"$Data`""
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
    if ($LASTEXITCODE -ne 0) { Fail "cmake --build failed; the files are changed but the game was not rebuilt" }
    Say "Rebuild finished."
}

function Apply-Drop([string]$Drop) {
    $stateDir = Join-Path $Data "d3rpc-installer"
    $stateFile = Join-Path $stateDir "state"
    $backupDir = Join-Path $stateDir "backup"
    Verify-Manifest $Drop
    $releaseVersion = ([IO.File]::ReadAllText((Join-Path $Drop "VERSION"))).Trim()
    if (-not $releaseVersion) { Fail "release is incomplete: VERSION is empty" }
    Check-RecompVersion $Recomp $releaseVersion
    if (Test-Path -LiteralPath (Join-Path $Drop "PATCHES.json") -PathType Leaf) {
        Invoke-Overlay $Drop "apply"
        if ($DryRun) { Say "Dry run: no files were changed."; return }
        $stateDrop = Join-Path $stateDir "drop"
        if ((Get-Abs $Drop) -ne (Get-Abs $stateDrop)) {
            if (Test-Path -LiteralPath $stateDrop) { Remove-Item -LiteralPath $stateDrop -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
            Copy-Item -LiteralPath $Drop -Destination $stateDrop -Recurse -Force
        }
        Say "D3RPC $releaseVersion applied as an add-only overlay in $Recomp"
        Say "  added files and marked blocks are recorded in $stateDir\state.json"
        Say "  settings file: $(Join-Path $Data 'saves\mods.txt')"
        Rebuild-AfterChange
        Say "To undo: $Prog uninstall -Data `"$Data`""
        return
    }
    Test-MenuFiles $Recomp

    New-Item -ItemType Directory -Force -Path $stateDir, $backupDir | Out-Null
    if (Test-Path -LiteralPath $stateFile -PathType Leaf) {
        Load-State $stateFile
        if ($script:StateRecomp -and $script:StateRecomp -ne $Recomp) {
            Fail "D3RPC is installed into $($script:StateRecomp), not $Recomp. Use the same -Recomp folder, or uninstall first."
        }
        if ($script:StateData -and $script:StateData -ne $Data) {
            Fail "the installer state in $Data belongs to another data folder: $($script:StateData)"
        }
    }
    $script:StateVersion = $releaseVersion
    $script:StateRecomp = $Recomp
    $script:StateData = $Data

    foreach ($rel in $script:OrigExists) {
        $backup = Join-Path $backupDir ($rel.Replace("/", "\"))
        if (-not (Test-Path -LiteralPath $backup -PathType Leaf)) {
            Fail "backup file missing: $backup (cannot safely continue)"
        }
    }

    $dropRoot = Join-Path $Drop "src\recomp"
    $files = Get-ChildItem -LiteralPath $dropRoot -Recurse -File | Sort-Object FullName
    $newInstalled = @()
    $installedOld = $script:Installed

    foreach ($f in $files) {
        $rel = $f.FullName.Substring($dropRoot.Length).TrimStart([char[]]@("\", "/")).Replace("\", "/")
        if (-not (Test-SafeRel $rel)) { Fail "release has an unsafe file path: $rel" }
        $dest = Join-Path $Recomp ("src\recomp\" + $rel.Replace("/", "\"))
        $backup = Join-Path $backupDir ($rel.Replace("/", "\"))
        if ($script:OrigExists -contains $rel) {
            if (-not (Test-Path -LiteralPath $backup -PathType Leaf)) { Fail "backup file missing: $backup" }
        } elseif ($script:OrigMissing -contains $rel) {

        } elseif (Test-Path -LiteralPath $dest -PathType Leaf) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $backup) | Out-Null
            Copy-Item -LiteralPath $dest -Destination $backup -Force
            $script:OrigExists += $rel
        } else {
            $script:OrigMissing += $rel
        }
        $newInstalled += $rel
    }
    if ($newInstalled.Count -eq 0) { Fail "release has no drop files under src\recomp" }
    $script:Installed = $newInstalled
    Write-State $stateFile

    foreach ($f in $files) {
        $rel = $f.FullName.Substring($dropRoot.Length).TrimStart([char[]]@("\", "/")).Replace("\", "/")
        $dest = Join-Path $Recomp ("src\recomp\" + $rel.Replace("/", "\"))
        if ($rel -eq "src/mods/mod_rows.h" -or $rel -eq "src/mods/options_page.inc") {
            if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) {
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
                Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
            }
            continue
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
    }
    Patch-MenuFiles $Recomp

    foreach ($old in $installedOld) {
        if ($newInstalled -contains $old) { continue }
        if (-not (Test-SafeRel $old)) { Fail "unsafe path in installer state: $old" }
        $dest = Join-Path $Recomp ("src\recomp\" + $old.Replace("/", "\"))
        if ($script:OrigExists -contains $old) {
            $backup = Join-Path $backupDir ($old.Replace("/", "\"))
            if (Test-Path -LiteralPath $backup -PathType Leaf) {
                Copy-Item -LiteralPath $backup -Destination $dest -Force
            }
        } elseif ($script:OrigMissing -contains $old) {
            Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
        }
    }

    Write-State $stateFile
    Merge-Settings (Join-Path $Drop "settings\mods.txt")

    $stateDrop = Join-Path $stateDir "drop"
    if ((Get-Abs $Drop) -ne (Get-Abs $stateDrop)) {
        if (Test-Path -LiteralPath $stateDrop) { Remove-Item -LiteralPath $stateDrop -Recurse -Force }
        Copy-Item -LiteralPath $Drop -Destination $stateDrop -Recurse -Force
    }
    Write-State $stateFile
    Say "D3RPC $($script:StateVersion) installed in $Recomp"
    Say "  drop files copied: $($script:Installed.Count)"
    Say "  original NSD3Recomp files backed up: $($script:OrigExists.Count)"
    Say "  release files kept in: $stateDrop"
    Say "  settings file: $(Join-Path $Data 'saves\mods.txt')"
    Say "Build NSD3Recomp again before you start the game."
    Say "To undo: $Prog uninstall -Data `"$Data`""
}

function Do-Uninstall {
    $stateDir = Join-Path $Data "d3rpc-installer"
    $stateFile = Join-Path $stateDir "state"
    if (Test-Path -LiteralPath (Join-Path $stateDir "state.json") -PathType Leaf) {
        if (-not $script:Recomp) {
            $stateRecomp = ""
            try {
                $st = Get-Content -Raw -LiteralPath (Join-Path $stateDir "state.json") | ConvertFrom-Json
                if ($st.recomp) { $stateRecomp = [string]$st.recomp }
            } catch { }
            if ($stateRecomp -and (Test-Path -LiteralPath $stateRecomp -PathType Container)) {
                $script:Recomp = (Resolve-Path -LiteralPath $stateRecomp).Path
            } else {
                Find-Recomp
            }
        }
        $Recomp = $script:Recomp
        $Data = $script:Data
        Invoke-Overlay (Join-Path $stateDir "drop") "uninstall"
        if ($DryRun) { Say "Dry run: no files were changed."; return }
        if (Test-Path -LiteralPath $stateDir) { Remove-Item -LiteralPath $stateDir -Recurse -Force }
        Rebuild-AfterChange
        return
    }
    if (-not (Test-Path -LiteralPath $stateFile -PathType Leaf)) {
        Fail "D3RPC is not installed by this installer (no $stateFile)"
    }
    Load-State $stateFile
    if (-not $script:Recomp) {
        if (-not $script:StateRecomp) { Fail "the installer state has no NSD3Recomp folder; pass -Recomp" }
        $script:Recomp = $script:StateRecomp
        if (-not (Test-Path -LiteralPath $script:Recomp -PathType Container)) {
            Fail "NSD3Recomp folder from installer state not found: $($script:Recomp) (pass -Recomp)"
        }
    }
    if ($script:StateRecomp -and $script:StateRecomp -ne $script:Recomp) {
        Fail "the installer state belongs to $($script:StateRecomp), not $($script:Recomp)"
    }
    if ($script:StateData -and $script:StateData -ne $Data) {
        Fail "the installer state belongs to data folder $($script:StateData), not $Data"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Data "saves") -PathType Container)) {
        Fail "not a game data folder (no saves\ in it): $Data"
    }
    $backupDir = Join-Path $stateDir "backup"
    foreach ($rel in $script:Installed) {
        if (-not (Test-SafeRel $rel)) { Fail "unsafe path in installer state: $rel" }
        if ($script:OrigExists -contains $rel) {
            $backup = Join-Path $backupDir ($rel.Replace("/", "\"))
            if (-not (Test-Path -LiteralPath $backup -PathType Leaf)) { Fail "backup file missing: $backup" }
        }
    }
    $restored = 0
    $removed = 0
    foreach ($rel in $script:Installed) {
        $dest = Join-Path $script:Recomp ("src\recomp\" + $rel.Replace("/", "\"))
        if ($script:OrigExists -contains $rel) {
            $backup = Join-Path $backupDir ($rel.Replace("/", "\"))
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
            Copy-Item -LiteralPath $backup -Destination $dest -Force
            $restored++
        } else {
            Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
            $removed++
        }
    }
    Remove-AddedSettings
    Remove-Item -LiteralPath $stateDir -Recurse -Force
    Say "D3RPC uninstalled from $($script:Recomp)"
    Say "  NSD3Recomp files restored: $restored"
    Say "  D3RPC-only files removed: $removed"
    Say "Build NSD3Recomp again before you start the game."
}

$Action = $Action.ToLowerInvariant()
if ($Action -ne "install" -and $Action -ne "repair" -and $Action -ne "uninstall") {
    Fail "action must be install, repair or uninstall"
}
if (-not $System) { $System = "windows" }
$System = $System.ToLowerInvariant()
if ($System -ne "linux" -and $System -ne "windows") { Fail "-System must be linux or windows" }

if ($Action -eq "uninstall") {
    if ($Recomp) {
        if (-not (Test-Path -LiteralPath $Recomp -PathType Container)) { Fail "NSD3Recomp folder not found: $Recomp" }
        $script:Recomp = (Resolve-Path -LiteralPath $Recomp).Path
    }
    Find-Data
    $Data = $script:Data
    Do-Uninstall
    exit 0
}

Find-Recomp
$Recomp = $script:Recomp
Find-Data
$Data = $script:Data
$stateDir = Join-Path $Data "d3rpc-installer"
$stateFile = Join-Path $stateDir "state"
$stateDrop = Join-Path $stateDir "drop"

if ($Action -eq "repair" -and -not $Zip -and -not $ReleaseDir -and $Version -eq "latest" -and
    ((Test-Path -LiteralPath $stateFile -PathType Leaf) -or (Test-Path -LiteralPath (Join-Path $stateDir "state.json") -PathType Leaf)) -and
    (Test-Path -LiteralPath $stateDrop -PathType Container)) {
    Apply-Drop $stateDrop
    exit 0
}
if ($Action -eq "repair" -and -not (Test-Path -LiteralPath $stateFile -PathType Leaf) -and
    -not (Test-Path -LiteralPath (Join-Path $stateDir "state.json") -PathType Leaf) -and -not $Zip -and -not $ReleaseDir) {
    Fail "D3RPC has no installer state in $Data; run install first, or give -Zip FILE / -ReleaseDir DIR"
}

$tempDir = Join-Path $Data (".d3rpc-install-tmp-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
try {
    Resolve-Release $tempDir
    Verify-ZipSum $ZipPath $SumsPath
    $unpack = Join-Path $tempDir "unpack"
    Expand-ReleaseZip $ZipPath $unpack
    $drop = Join-Path $unpack "D3RPC"
    if (-not (Test-Path -LiteralPath $drop -PathType Container)) { Fail "release zip has no D3RPC folder" }
    Apply-Drop $drop
} finally {
    if (Test-Path -LiteralPath $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue }
}
