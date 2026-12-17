# Privacy notice

D3RPC runs on your computer. The mod sends nothing to the project owner. It
talks to Discord on the same computer, and only sends a sheet when you set
`sheet_url` and `sheet_key` in `saves/mods.txt`.

## What the board bot stores

The optional board bot is run by the person who hosts it. It stores:

- Discord user IDs and display names from servers where it is a member.
- The live D3RPC card: area, class, level, Paragon, Hardcore mark, difficulty,
  mission, and party size. This stays in memory.
- A posted sheet while it is fresh: hero name, class, level, Paragon, Hardcore,
  season, played time, currency, session counts, stats, skills, gear names, and
  item quality marks. A sheet expires after 5 minutes.
- Small saved rank records: display name, class, level, Paragon, Hardcore mark,
  and last-seen time. These are stored in `board_state.json` on the bot host.
- If you use `/privacy`, one opt-out record so the bot hides you.
- Basic request counters for rate limits and error logs. The bot does not store
  the `sheet_key` in logs.

The bot does not read message content. It does not sell data. It does not post
to channels on its own.

## Control your data

- Use `/privacy action: hide` to hide your card and sheet from bot answers and
  the bot's count. This lasts until you use `/privacy action: show`.
- Use `/privacy action: show` to be visible in bot answers again.
- Use `/privacy action: status` to check whether you are hidden or visible.
- Use `/forget-me` to delete your saved rank records and sheet, and to hide you.
- Sheet posts from a hidden member are accepted but not kept, so a hidden
  member's sheet stays deleted.
- Removing the bot from a server removes that server's live cards from memory.

Server owners can delete `board_state.json` on the bot host to clear saved
ranks, and `board_state.privacy.json` beside it to clear opt-out records.
Restart the bot after deleting those files. Deleting both resets all bot data.

## Who can see a sheet

A member's sheet goes to the bot host you or your server uses. Do not post a
sheet to a host you do not trust. The `sheet_key` protects the endpoint from
strangers, but the host owner can read sheets while they are fresh.

## Contact

For a privacy question or a removal request, open an issue in the repository or
contact the bot host owner directly.
