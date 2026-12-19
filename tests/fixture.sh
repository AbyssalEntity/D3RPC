make_drop_fixture() {
    local recomp=$1 f pair tag
    for f in src/host/d3rpc_discord.inc src/host/d3rpc_mod_settings.inc \
             src/host/d3rpc_settings.h src/host/presence_activity.h src/host/sheet_json.h \
             src/host/sheet_post.h src/mods/d3rpc_presence.inc \
             src/mods/d3rpc_options.h src/mods/host_session.cpp src/mods/host_session.h; do
        mkdir -p "$(dirname "$recomp/src/recomp/$f")"
        printf 'test %s\n' "$f" > "$recomp/src/recomp/$f"
    done
    for pair in "cmake/DecompSources.cmake:host-session-cmake" \
                "src/host/discord.cpp:discord-disable" "src/host/discord.cpp:discord-d3rpc" \
                "src/host/mod_settings.cpp:mod-settings-disable" \
                "src/host/mod_settings.cpp:mod-settings-d3rpc" \
                "src/mods/mod_rows.h:menu-rows-include" \
                "src/mods/options_page.inc:page-entry" "src/mods/options_page.inc:page-id" \
                "src/mods/options_page.inc:restart-skip" "src/mods/options_page.inc:tooltip" \
                "src/mods/presence.cpp:presence-disable" \
                "src/mods/presence.cpp:presence-d3rpc"; do
        f=${pair%%:*}
        tag=${pair##*:}
        mkdir -p "$(dirname "$recomp/src/recomp/$f")"
        printf '// D3RPC-BEGIN:%s\n' "$tag" >> "$recomp/src/recomp/$f"
    done
}
