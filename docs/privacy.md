# Privacy notice

**Short version:** D3RPC runs on your computer. The mod sends nothing to the
project owner. Discord is local. Only a sheet you turn on goes to the board bot
you choose. The bot host stores the data below.

## On this page

- [What the mod sends](#what-the-mod-sends)
- [What the board bot stores](#what-the-board-bot-stores)
- [Control your data](#control-your-data)
- [Saved bot files](#saved-bot-files)
- [Who can see a sheet](#who-can-see-a-sheet)
- [Contact](#contact)

## What the mod sends

The mod talks to Discord on the same computer. It sends a sheet only when you
set `sheet_url` and `sheet_key` in `saves/mods.txt`. The sheet goes to the
board bot that you or your server uses.

## What the board bot stores

The optional board bot is run by the person who hosts it. It stores:

- Discord user IDs and display names from servers where it is a member.
- The live D3RPC card: area, class, level, Paragon, Hardcore mark, difficulty,
  mission, and party size. This stays in memory.
- A posted sheet while it is fresh: hero name, class, level, Paragon, Hardcore,
  season, Greater Rift tier and progress when in a rift, played time, currency,
  session counts, stats, skills, gear names, and item quality marks. A sheet
  expires after 5 minutes.
- Small saved rank records: display name, class, level, Paragon, Hardcore mark,
  last-seen time, and optional season, best Greater Rift tier and last Greater
  Rift tier. A record can start from a fresh sheet when the member's display
  name is known; it never stores the hero name. These are stored encrypted in
  `board_state.json` on the bot host.
- Small weekly session totals: Discord user id, week start date, monsters,
  elites, gold and last-seen time. These are stored encrypted in
  `board_state.sessions.json` on the bot host and reset each Monday 00:00 UTC.
- If you use `/privacy`, one encrypted record with hidden members and members who
  hid sheet data only (`sheet_hidden`), so the bot knows what to hide.
- Looking-for-group requests while they are live, in memory only: server id,
  Discord user id, display name, class, mode, Greater Rift target, note and expiry.
- Host join sessions while they are live, sealed in memory only: server name,
  address, port, public key, fingerprint, invite flag, and a hashed owner tag
  instead of the Discord user id. The passcode is kept only if the host turns on
  `host_passcode` and the bot allows it; both are off by default. The host sends
  no router text. The bot logs only the session id and action.
- If a host runs `/host share: on`, the server name and join code are shown in
  `/lfg` in that same Discord server until the join code or session ends. The
  address and fingerprint are not shown there. `/host share: off` stops it.
- Basic request counters for rate limits and error logs. The bot does not store
  the `sheet_key`, `host_key`, passcode or token in logs.

The bot does not read message content. It does not sell data. It does not post
to channels on its own. Bot logs do not show Discord user ids, display names,
hero names or host details.

## Control your data

- Use `/privacy action: hide` to hide your card, sheet, saved ranks and weekly
  session totals from bot answers and the bot's count. This lasts until you use
  `/privacy action: show`.
- Use `/privacy action: hide scope: sheet` to hide sheet data only. Your card
  and saved ranks stay visible, and `/player`, `/gear`, `/skills`, `/compare`,
  `/session` and `/diagnose` stop showing sheet data. Use `/privacy action: show
  scope: sheet` to return.
- Use `/privacy action: show` to be visible in bot answers again.
- Use `/privacy action: status` to check whether you are hidden or visible.
- Use `/forget-me` to see what will be deleted. Add `confirm: true` to delete
  your saved rank records, fresh sheet and weekly session totals, close your
  `/lfg` request and host share, and hide you.
- Sheet posts from a hidden member are accepted but not kept, and sheet posts
  from a sheet-hidden member are ignored, so hidden sheet data stays deleted.
- Removing the bot from a server removes that server's live cards from memory.

## Saved bot files

Server owners can delete `board_state.json` on the bot host to clear saved
ranks, `board_state.sessions.json` to clear weekly session totals, and
`board_state.privacy.json` beside them to clear opt-out records. Restart the bot
after deleting those files. Deleting all three resets all saved bot data.

Saved bot files are encrypted with ChaCha20-Poly1305 (key from `BOARD_DATA_KEY`,
else the bot token). The bot never writes plaintext state files. Old plaintext
files are still read, and the next load or save rewrites them encrypted. Keep
that key stable: a different key makes the old files unreadable, so the bot keeps
the old file as `.bad` and starts with empty state for that data.

## Who can see a sheet

A member's sheet goes to the bot host you or your server uses. Do not post a
sheet to a host you do not trust. The `sheet_key` protects the endpoint from
strangers, but the host owner can read sheets while they are fresh. `sheet_key`
is shared by everyone who posts to the bot, so any key holder can post or clear
a sheet for any Discord user id; keep the key private and use a bot host you
trust.

## Contact

For a privacy question or a removal request, open an issue in the repository or
contact the bot host owner directly.
