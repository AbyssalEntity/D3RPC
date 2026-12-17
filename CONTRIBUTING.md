# Contributing to D3RPC

Thanks for your help. Keep changes small and focused.

## Before you open a pull request

1. Open an issue for a large change or a change to the mod sheet format.
2. Do not include game files, saves, tokens, `sheet_key` values, or personal paths.
3. Keep the license and picture notices in files you move or copy.
4. Run the checks that cover your change.

## Checks

For bot changes:

```sh
cd bot
./build.sh
```

For mod, installer, and helper changes:

```sh
./tests/run.sh ./src/recomp
./tests/sheet_send_test.sh ./src/recomp
./tests/doctor_test.sh
./tests/tools_test.sh
./tests/bot_test.sh
./tests/wire_test.sh
./tests/package_test.sh
./tests/install_test.sh
```

Some checks need a prepared `upstream/` and `decomp/` folder. See
[docs/technical.md](docs/technical.md) for the full local steps.

## Pull requests

Describe what changed, why it changed, and which check you ran. Do not mix a
release update with a large unrelated cleanup. By contributing, you agree that
your code is licensed under GPL-3.0-or-later, the same license as D3RPC.
