#!/usr/bin/env bash
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
upstream=${D3RPC_UPSTREAM:-}
compat_flags=()
if [ -n "$upstream" ]; then
    compat_flags=(-I"$upstream/src/host" -I"$upstream/src/compat")
fi
bad=0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if [ ! -f "$src/host/d3rpc_discord.inc" ] || [ ! -f "$src/host/presence_activity.h" ] || [ ! -f "$src/host/d3rpc_settings.h" ]; then
    echo "compile-check: no drop in $src"
    exit 2
fi

say_ok() { echo "ok    $1"; }

leak=0
for pattern in \
    'fprintf(stderr, "mods: %s %s\n", kv.first.c_str(), kv.second.c_str());' \
    'fprintf(stderr, "mods: %s set to \"%s\"\n", name, value);' \
    'fprintf(stderr, "mods: %s %s (from the command line, for this run only)\n", name, value);'
do
    if grep -qF "$pattern" "$src/host/d3rpc_mod_settings.inc"; then
        leak=1
    fi
done
if [ "$leak" -eq 1 ]; then
    echo "FAIL  d3rpc_mod_settings.inc would print every setting, sheet_key included, to the log"
    bad=1
else
    say_ok "d3rpc_mod_settings.inc keeps sheet_key out of the log"
fi

if grep -qF "d3_sheet_enabled()" "$src/mods/d3rpc_presence.inc" && \
   grep -qF '#include "../host/sheet_json.h"' "$src/mods/d3rpc_presence.inc" && \
   grep -qF "bool d3_sheet_enabled();" "$src/host/sheet_json.h"; then
    say_ok "presence.cpp checks the sheet settings via the sheet_json.h declaration"
else
    echo "FAIL  presence.cpp calls d3_sheet_enabled() without its sheet_json.h declaration"
    bad=1
fi

check_header() {
    local header=$1 label=$2
    shift 2
    printf '#include "%s"\n' "$header" > "$work/tu.cpp"
    if "$@" -std=c++17 -Wall -fsyntax-only -I"$src/host" ${compat_flags[@]+"${compat_flags[@]}"} "$work/tu.cpp" 2>"$work/cc.log"; then
        say_ok "$header ($label)"
    else
        echo "FAIL  $header ($label)"
        sed -n '1,25p' "$work/cc.log"
        bad=1
    fi
}

cxx=""
for candidate in ${CXX:-g++} clang++; do
    if command -v "$candidate" >/dev/null 2>&1; then
        cxx=$candidate
        break
    fi
done

if [ -z "$cxx" ]; then
    echo "FAIL  no C++ compiler found on PATH (tried ${CXX:-g++} and clang++)"
    bad=1
else
        for header in d3rpc_settings.h presence_activity.h sheet_json.h; do
            check_header "$header" "$cxx" "$cxx"
        done
        if [ -n "$upstream" ]; then
            check_header "sheet_post.h" "$cxx" "$cxx"
        else
            echo "skip  sheet_post.h: D3RPC_UPSTREAM is not set (needs upstream compat/d3_mod_settings.h)"
        fi
        if [ -f "$root/src/recomp/src/mods/d3rpc_options.h" ]; then
            printf 'namespace D3ModRows {\n#include "d3rpc_options.h"\n}\n' > "$work/menu.cpp"
            if "$cxx" -std=c++17 -Wall -fsyntax-only -I"$root/src/recomp/src/mods" "$work/menu.cpp" 2>"$work/cc.log"; then
                say_ok "d3rpc_options.h ($cxx)"
            else
                echo "FAIL  d3rpc_options.h ($cxx)"
                sed -n '1,25p' "$work/cc.log"
                bad=1
            fi
        else
            echo "FAIL  d3rpc_options.h: no drop file"
            bad=1
        fi
        if grep -qF 'D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),' "$root/blocks/page-entry.txt" && \
           grep -qF 'const int32 PAGE_D3RPC = cnModPages - 1;' "$root/blocks/page-id.txt" && \
           grep -qF 'if (nPage == PAGE_D3RPC) return;' "$root/blocks/restart-skip.txt" && \
           grep -qF 'MOD_TAB + PAGE_D3RPC' "$root/blocks/tooltip.txt" && \
           grep -qF '#include "d3rpc_options.h"' "$root/blocks/menu-rows-include.txt"; then
            say_ok "the marked Mods > D3RPC page blocks are present"
        else
            echo "FAIL  the marked Mods > D3RPC page blocks are missing"
            bad=1
        fi
        if grep -qF 'D3RPC-BEGIN:presence-disable' "$root/blocks/presence-disable.txt" && \
           grep -qF '#if 0' "$root/blocks/presence-disable.txt" && \
           grep -qF '#include "d3rpc_presence.inc"' "$root/blocks/presence-d3rpc.txt"; then
            say_ok "the marked presence blocks are present"
        else
            echo "FAIL  the marked presence blocks are missing"
            bad=1
        fi
    if [ -n "$upstream" ]; then
        if "$cxx" -std=c++17 -Wall -Wextra -fsyntax-only -I"$src/host" ${compat_flags[@]+"${compat_flags[@]}"} \
                "$src/host/d3rpc_discord.inc" 2>"$work/cc.log"; then
            say_ok "d3rpc_discord.inc, this system ($cxx)"
        else
            echo "FAIL  d3rpc_discord.inc, this system ($cxx)"
            sed -n '1,25p' "$work/cc.log"
            bad=1
        fi
    else
        echo "skip  d3rpc_discord.inc, this system: D3RPC_UPSTREAM is not set (needs upstream compat/d3_mod_settings.h)"
    fi

    if [ -f "$root/src/windows/host/discord.cpp" ] && [ -n "$upstream" ]; then
        if "$cxx" -std=c++17 -Wall -Wextra -fsyntax-only -I"$src/host" ${compat_flags[@]+"${compat_flags[@]}"} \
                "$root/src/windows/host/discord.cpp" 2>"$work/cc.log"; then
            say_ok "discord.cpp, Windows file, Unix branch ($cxx)"
        else
            echo "FAIL  discord.cpp, Windows file, Unix branch ($cxx)"
            sed -n '1,25p' "$work/cc.log"
            bad=1
        fi
    fi
fi

if [ -n "$upstream" ]; then
    if [ -z "$cxx" ]; then
        echo "FAIL  mod_settings.cpp against upstream headers: no C++ compiler"
        bad=1
    elif [ ! -f "$root/src/recomp/src/host/d3rpc_mod_settings.inc" ]; then
        echo "FAIL  d3rpc_mod_settings.inc against upstream headers: no drop file"
        bad=1
    elif [ ! -f "$upstream/src/compat/d3_host_malloc.h" ] || [ ! -f "$upstream/src/host/season_rotation.h" ]; then
        echo "FAIL  d3rpc_mod_settings.inc against upstream headers: upstream lacks d3_host_malloc.h or season_rotation.h: $upstream"
        bad=1
    else
        mkdir -p "$work/upstream-check"
        printf '{"discord", "1"},\n' > "$work/upstream-check/mod_defaults.inc"
        if "$cxx" -std=c++17 -fsyntax-only -I"$work/upstream-check" -I"$src/compat" -I"$src/host" \
                -I"$upstream/src/compat" -I"$upstream/src/host" \
                "$root/src/recomp/src/host/d3rpc_mod_settings.inc" 2>"$work/cc.log"; then
            say_ok "d3rpc_mod_settings.inc against upstream headers ($cxx)"
        else
            echo "FAIL  d3rpc_mod_settings.inc against upstream headers ($cxx)"
            sed -n '1,40p' "$work/cc.log"
            bad=1
        fi
    fi
elif [ "${D3RPC_REQUIRE_UPSTREAM:-0}" = "1" ]; then
    echo "FAIL  mod_settings.cpp against upstream headers: D3RPC_UPSTREAM is not set"
    bad=1
else
    echo "skip  mod_settings.cpp against upstream headers: D3RPC_UPSTREAM is not set"
fi

win_src="$root/src/windows/host/discord.cpp"
win_name="discord.cpp, Windows"
if [ ! -f "$win_src" ]; then
    win_src="$src/host/d3rpc_discord.inc"
    win_name="d3rpc_discord.inc, Windows (the shared file)"
fi
win_cc=""
if command -v x86_64-w64-mingw32-g++ >/dev/null 2>&1; then
    win_cc="x86_64-w64-mingw32-g++"
elif command -v clang++ >/dev/null 2>&1 && \
     printf '#include <windows.h>\nint main(){return 0;}\n' | \
        clang++ --target=x86_64-w64-windows-gnu -fsyntax-only -x c++ - >/dev/null 2>&1; then
    win_cc="clang++ --target=x86_64-w64-windows-gnu"
fi

if [ -z "$win_cc" ]; then
    if [ "${D3RPC_REQUIRE_WINDOWS:-0}" = "1" ]; then
        echo "FAIL  $win_name: no cross compiler with windows.h here"
        bad=1
    else
        echo "skip  $win_name: no cross compiler with windows.h here"
    fi
else
    if         $win_cc -std=c++17 -Wall -Wextra -fsyntax-only \
            -I"$src/host" ${compat_flags[@]+"${compat_flags[@]}"} "$win_src" 2>"$work/cc.log"; then
        say_ok "$win_name ($win_cc)"
    else
        echo "FAIL  $win_name ($win_cc)"
        sed -n '1,25p' "$work/cc.log"
        bad=1
    fi

    for header in presence_activity.h sheet_json.h; do
        check_header "$header" "Windows, $win_cc" $win_cc
    done
    if [ -n "$upstream" ]; then
        check_header "sheet_post.h" "Windows, $win_cc" $win_cc
    fi
fi

[ "$bad" -eq 0 ] && echo "compile-check: all good"
exit "$bad"
