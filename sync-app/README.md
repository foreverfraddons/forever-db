# ForeverDB Sync

A small Windows app for players of WoW: Forever who have the ForeverDB addon. It sends what the in-game collector
(`ForeverDB_Collector`, `/dbc`) found to the database, and shows:

- **Dashboard** - entries you sent, how many syncs, your share of all player data, what is waiting, uploads per
  day (everyone and you), recent uploads, a small chat, the database's all-time totals and the top collectors.
- **My uploads** - the batches on this PC, what you sent per table, the full upload history.
- **Database** - every table of ForeverDB with its number of entries; open a table and search, filter (creatures /
  objects, id range) and sort its rows.
- **Chat** - one chatroom for everyone who has the app.
- **Settings** - game folder, how often to send, *clear recorded data after sending*, start with Windows, your name.

Only game data leaves the PC (loot, vendors, quests, NPCs, items, map spots). No account: the app makes a random key
on first start; the server only ever sees a hash of it and the name you choose.

## Pieces
- `sync-app/` - the app (Electron). `npm install`, `npm start`, `npm test`. The installer is built by
  `.github/workflows/sync-app.yml` and attached to the release `sync-app-v<version>`.
- `server/` - the sync server (a Cloudflare Worker with one SQLite Durable Object): uploads, totals, chatroom.
  Deployed by `.github/workflows/sync-server.yml`.
- `sync-app/server.json` - the server's address. The app reads this file from GitHub, so the address can be set or
  changed without a new installer. Empty = the online parts wait.
- `tools/fetch_uploads.py` - the database build downloads what players sent (repository variable `SYNC_URL`, secret
  `SYNC_EXPORT_KEY`). Uploads are DBCollector recordings: they wait in `incoming/` for the weekly checkup.

## One-time setup of the server (repository owner)
1. Make a free Cloudflare account. In the dashboard: note the **Account ID**; create an **API token** with the
   "Edit Cloudflare Workers" template.
2. In this repository: Settings -> Secrets and variables -> Actions -> **Secrets**: `CLOUDFLARE_API_TOKEN`,
   `CLOUDFLARE_ACCOUNT_ID`, `SYNC_EXPORT_KEY` (any long random text), `SYNC_MOD_KEY` (another one).
3. Actions -> **Sync server** -> Run workflow. Its summary shows the address (`https://forever-db-sync.<you>.workers.dev`).
4. Put that address in `sync-app/server.json` (`{ "url": "https://..." }`) and in the repository **variable** `SYNC_URL`.

## Moderating the chat
`curl -X POST <address>/v1/mod -H "Authorization: Bearer <SYNC_MOD_KEY>" -d '{"muteNick":"Name"}'`
(also `unmuteNick`, `remove` = a message id with optional `"mute": true`, `dropUploadsOfNick`).

## Dev portal (testers only)
Opened with **Ctrl+Alt+Shift+D** in the app - there is no button for it. A tester signs in once with the name and
password the owner gave them; the server then marks that app install as unlocked, so the app keeps no password and
never asks again (until the owner removes the tester or gives them a new password).
The portal lists the addon repositories (default: Questicus, EyeKneed, Command Center, HealAssist), their branches and
newest commits. "Install selected commit" puts that exact commit into the game's AddOns folder: the release copy is
moved to `<game>\_ForeverDB-Sync-backups\` first and comes back with "Back to release"; map art and other `Media\`
files the release has and the repository doesn't are kept. "Keep up to date with <branch>" installs every new commit
on that branch by itself (checked every 30 seconds). Server: `server/src/dev.js`; app: `sync-app/lib/devrepos.js`.
Tester accounts and the repository list are managed with the owner's own admin page (not in this repository).
