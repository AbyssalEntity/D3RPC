# Contributing to D3RPC

Thanks for your help. Keep changes small and focused.

## Before you open a pull request

1. Open an issue for a large change or a change to the mod sheet format.
2. Do not include game files, saves, tokens, `sheet_key` values, or personal paths.
3. Keep the license and picture notices in files you move or copy.
4. Run the checks that cover your change.

## Checks

### Bot and docs changes

```sh
cd bot
./build.sh
cd ..
bash tests/bot_test.sh
python3 tests/docs_test.py
```

### Mod, installer, and helper changes

```sh
./tests/run.sh ./src/recomp
./tests/sheet_send_test.sh ./src/recomp
./tests/host_session_test.sh ./src/recomp
./tools/compile-check.sh
./tests/doctor_test.sh
./tests/tools_test.sh
./tests/bot_test.sh
./tests/wire_test.sh
./tests/package_test.sh
./tests/install_test.sh
python3 tests/sync_test.py
python3 tests/overlay_test.py
python3 tests/docs_test.py
```

Some checks need a prepared `src/recomp/compat/d3_mod_settings.h` or an
`upstream/` and `decomp/` folder, and skip when those are missing. The
`.github/workflows/checks.yml` workflow runs the bot, docs, tool, installer,
package, sync and overlay checks on pull requests. See
[technical details](technical.md) for the full local steps.

## Pull requests

Describe what changed, why it changed, and which check you ran. Do not mix a
release update with a large unrelated cleanup. By contributing, you agree that
your code is licensed under GPL-3.0-or-later, the same license as D3RPC.
