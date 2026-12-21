D3RPC: the Windows Discord code
===============================

`src/windows/host/discord.cpp` is the Windows version of
`src/recomp/src/host/d3rpc_discord.inc`. The rest of the drop is the same on both
systems.

The two files do the same thing and speak the same protocol. They differ in the
Windows-only code: a Windows pipe has no write timeout, so the send and the read
both wait 5 seconds on an event and cancel on timeout; the pid is printed with %u
(the tree turns `long` into `long long`, so %lu would read 32 bits of 64); a busy
pipe is waited for with WaitNamedPipeW; the pipe thread's mutex and condition
variable are made once and never destroyed, so quitting cannot touch a destroyed
object; and D3_DISCORD_PIPE_FIRST (default 0) lets a test use pipe 5, where the
player's own Discord is not.

tools/package.sh puts this file into D3RPC-windows.zip as
files/src/host/d3rpc_discord.inc, in place of the Linux file, and keeps the Linux
one for D3RPC-linux.zip. tools/sync.py does not write `src/windows`, so a sync with
a new NSD3Recomp release never replaces it: check it after a release changes the
other file (tools/compile-check.sh compiles both).

License
-------
GPL-3.0-or-later, like the rest of D3RPC. See LICENSE and NOTICE.txt at the
repository root.
