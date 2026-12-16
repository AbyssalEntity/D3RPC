#!/usr/bin/env bash
# D3RPC: a compile check of the part of the drop that does not need the game's own
# headers. It catches a broken edit in the Discord code on Linux and, when a Windows
# cross compiler is there, on Windows too. It fails if no C++ compiler is present.
#
# The other two files (presence.cpp, mod_settings.cpp) include the game's headers, so
# they only compile inside a full NSD3Recomp tree. sheet_post.h's network code is compiled
# for real by tests/sheet_send_test.sh on Linux and by the Windows build.
#
#   ./tools/compile-check.sh [repo root, default: the one above this folder]
#   D3RPC_REQUIRE_WINDOWS=1 ./tools/compile-check.sh   fail, do not skip, without a Windows compiler
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
bad=0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if [ ! -f "$src/host/discord.cpp" ] || [ ! -f "$src/host/presence_activity.h" ]; then
    echo "compile-check: no drop in $src"
    exit 2
fi

say_ok() { echo "ok    $1"; }

# 0. The settings log must not print sheet_key: a game log gets shared in a support message.
leak=0
for pattern in \
    'fprintf(stderr, "mods: %s %s\n", kv.first.c_str(), kv.second.c_str());' \
    'fprintf(stderr, "mods: %s set to \"%s\"\n", name, value);' \
    'fprintf(stderr, "mods: %s %s (from the command line, for this run only)\n", name, value);'
do
    if grep -qF "$pattern" "$src/host/mod_settings.cpp"; then
        leak=1
    fi
done
if [ "$leak" -eq 1 ]; then
    echo "FAIL  mod_settings.cpp would print every setting, sheet_key included, to the log"
    bad=1
else
    say_ok "mod_settings.cpp keeps sheet_key out of the log"
fi

# 0b. presence.cpp must call the sheet-settings check that logs the one-time sheet-off line,
#     and must see its declaration through sheet_json.h. sheet_post.h holds the definition
#     and is included by discord.cpp alone (its d3_sheet is not inline), so presence.cpp
#     including it would define d3_sheet twice. A real game build caught this once.
if grep -qF "d3_sheet_enabled()" "$src/mods/presence.cpp" && \
   grep -qF '#include "../host/sheet_json.h"' "$src/mods/presence.cpp" && \
   grep -qF "bool d3_sheet_enabled();" "$src/host/sheet_json.h"; then
    say_ok "presence.cpp checks the sheet settings via the sheet_json.h declaration"
else
    echo "FAIL  presence.cpp calls d3_sheet_enabled() without its sheet_json.h declaration"
    bad=1
fi

# One header, on its own, with the given compiler.
check_header() { # <header> <label> <compiler and flags...>
    local header=$1 label=$2
    shift 2
    printf '#include "%s"\n' "$header" > "$work/tu.cpp"
    if "$@" -std=c++17 -Wall -fsyntax-only -I"$src/host" "$work/tu.cpp" 2>"$work/cc.log"; then
        say_ok "$header ($label)"
    else
        echo "FAIL  $header ($label)"
        sed -n '1,25p' "$work/cc.log"
        bad=1
    fi
}

# 1 and 2. The Linux compiler, the headers and the Discord code for this system.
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
    for header in presence_activity.h sheet_json.h sheet_post.h; do
        check_header "$header" "$cxx" "$cxx"
    done
    if "$cxx" -std=c++17 -Wall -Wextra -fsyntax-only -I"$src/host" -I"$src/compat" \
            "$src/host/discord.cpp" 2>"$work/cc.log"; then
        say_ok "discord.cpp, this system ($cxx)"
    else
        echo "FAIL  discord.cpp, this system ($cxx)"
        sed -n '1,25p' "$work/cc.log"
        bad=1
    fi
    # The Windows file also carries the Unix socket branch for a build of that file on
    # another system; it must compile and stay in step with the shared discord.cpp.
    if [ -f "$root/src/windows/host/discord.cpp" ]; then
        if "$cxx" -std=c++17 -Wall -Wextra -fsyntax-only -I"$src/host" -I"$src/compat" \
                "$root/src/windows/host/discord.cpp" 2>"$work/cc.log"; then
            say_ok "discord.cpp, Windows file, Unix branch ($cxx)"
        else
            echo "FAIL  discord.cpp, Windows file, Unix branch ($cxx)"
            sed -n '1,25p' "$work/cc.log"
            bad=1
        fi
    fi
fi

# 2b. mod_settings.cpp against an upstream NSD3Recomp source tree, when given. The
# drop file includes upstream's d3_host_malloc.h and season_rotation.h plus CMake's
# generated mod_defaults.inc; a tiny generated stub is enough for a syntax check.
upstream=${D3RPC_UPSTREAM:-}
if [ -n "$upstream" ]; then
    if [ -z "$cxx" ]; then
        echo "FAIL  mod_settings.cpp against upstream headers: no C++ compiler"
        bad=1
    elif [ ! -f "$root/src/recomp/src/host/mod_settings.cpp" ]; then
        echo "FAIL  mod_settings.cpp against upstream headers: no drop file"
        bad=1
    elif [ ! -f "$upstream/src/compat/d3_host_malloc.h" ] || [ ! -f "$upstream/src/host/season_rotation.h" ]; then
        echo "FAIL  mod_settings.cpp against upstream headers: upstream lacks d3_host_malloc.h or season_rotation.h: $upstream"
        bad=1
    else
        mkdir -p "$work/upstream-check"
        printf '{"discord", "1"},\n' > "$work/upstream-check/mod_defaults.inc"
        if "$cxx" -std=c++17 -fsyntax-only -I"$work/upstream-check" -I"$src/compat" \
                -I"$upstream/src/compat" -I"$upstream/src/host" \
                "$root/src/recomp/src/host/mod_settings.cpp" 2>"$work/cc.log"; then
            say_ok "mod_settings.cpp against upstream headers ($cxx)"
        else
            echo "FAIL  mod_settings.cpp against upstream headers ($cxx)"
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

# 3. The Discord code for Windows, when a cross compiler can find windows.h.
# That is src/windows/host/discord.cpp, the file the Windows zip holds; the shared one is
# the fallback for a tree without it.
win_src="$root/src/windows/host/discord.cpp"
win_name="discord.cpp, Windows"
if [ ! -f "$win_src" ]; then
    win_src="$src/host/discord.cpp"
    win_name="discord.cpp, Windows (the shared file)"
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
    if $win_cc -std=c++17 -Wall -Wextra -fsyntax-only \
            -I"$src/host" -I"$src/compat" "$win_src" 2>"$work/cc.log"; then
        say_ok "$win_name ($win_cc)"
    else
        echo "FAIL  $win_name ($win_cc)"
        sed -n '1,25p' "$work/cc.log"
        bad=1
    fi
    # The headers the Windows build uses. sheet_post.h holds the WinHTTP code, so a
    # Windows compiler must see it too, not only the Linux one.
    for header in presence_activity.h sheet_json.h sheet_post.h; do
        check_header "$header" "Windows, $win_cc" $win_cc
    done
fi

[ "$bad" -eq 0 ] && echo "compile-check: all good"
exit "$bad"
