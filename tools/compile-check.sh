#!/usr/bin/env bash
# D3RPC: a compile check of the part of the drop that does not need the game's own
# headers. It catches a broken edit in the Discord code on Linux and, when a Windows
# cross compiler is there, on Windows too.
#
# The other two files (presence.cpp, mod_settings.cpp) include the game's headers, so
# they only compile inside a full NSD3Recomp tree.
#
#   ./tools/compile-check.sh [repo root, default: the one above this folder]
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
bad=0

if [ ! -f "$src/host/discord.cpp" ] || [ ! -f "$src/host/presence_activity.h" ]; then
    echo "compile-check: no drop in $src"
    exit 2
fi

say_ok()   { echo "ok    $1"; }
say_fail() { echo "FAIL  $1"; shift; "$@" 2>&1 | sed -n '1,25p'; bad=1; }

# 1. The header on its own.
for cxx in ${CXX:-g++} clang++; do
    command -v "$cxx" >/dev/null 2>&1 || continue
    printf '#include "presence_activity.h"\n' > /tmp/d3rpc_cc_tu.cpp
    if "$cxx" -std=c++17 -Wall -fsyntax-only -I"$src/host" /tmp/d3rpc_cc_tu.cpp 2>/tmp/d3rpc_cc.log; then
        say_ok "presence_activity.h ($cxx)"
    else
        echo "FAIL  presence_activity.h ($cxx)"; sed -n '1,25p' /tmp/d3rpc_cc.log; bad=1
    fi
    rm -f /tmp/d3rpc_cc_tu.cpp /tmp/d3rpc_cc.log
    break
done

# 2. The Discord code for this system (Linux).
for cxx in ${CXX:-g++} clang++; do
    command -v "$cxx" >/dev/null 2>&1 || continue
    if "$cxx" -std=c++17 -Wall -Wextra -fsyntax-only -I"$src/host" -I"$src/compat" \
            "$src/host/discord.cpp" 2>/tmp/d3rpc_cc.log; then
        say_ok "discord.cpp, this system ($cxx)"
    else
        echo "FAIL  discord.cpp, this system ($cxx)"; sed -n '1,25p' /tmp/d3rpc_cc.log; bad=1
    fi
    rm -f /tmp/d3rpc_cc.log
    break
done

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
    echo "skip  $win_name: no cross compiler with windows.h here"
else
    if $win_cc -std=c++17 -Wall -Wextra -fsyntax-only \
            -I"$src/host" -I"$src/compat" "$win_src" 2>/tmp/d3rpc_cc.log; then
        say_ok "$win_name ($win_cc)"
    else
        echo "FAIL  $win_name ($win_cc)"; sed -n '1,25p' /tmp/d3rpc_cc.log; bad=1
    fi
    rm -f /tmp/d3rpc_cc.log
fi

[ "$bad" -eq 0 ] && echo "compile-check: all good"
exit "$bad"
