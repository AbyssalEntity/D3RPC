# Support

## Start here

1. Read the [install guide](install.md) for install, settings, and troubleshooting.
2. Read [technical details](technical.md) for how the mod and updater work.
3. Read the [bot guide](bot.md) for the optional board bot.

If something still fails:

1. Run `tools/doctor.sh` on Linux or `tools\doctor.cmd` on Windows. Add the data
   folder path if it does not find it. After the one-line installer, the tools
   are in `<data folder>/d3rpc-installer/drop/tools/`.
2. Open an issue and use the matching issue template.
3. Paste the doctor report and include the exact error lines, the NSD3Recomp
   release, the D3RPC release, and your system.

The doctor report hides `sheet_key` and `host_key`. Remove any bot token or
secret first.

## Remove before you post

- Discord bot token
- `sheet_key` or `BOARD_SHEET_KEY`, and `host_key` or `BOARD_HOST_KEY`
- personal paths or user names you do not want public

Do not post game files, saves, or private logs.
