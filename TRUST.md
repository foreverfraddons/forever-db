# How ForeverDB is checked

ForeverDB is free and open (GPL-3.0; the Drop Tables part CC BY-SA 4.0). Every change is tested, every player
recording is checked before it reaches a release, and every source is named with its licence. This page says how.

## Where the data comes from

1. **The WoW Forever client's own tables** (items, spells, maps, quests it knows, terrain) - they win every field they have.
2. **Players' recordings** in WoW Forever (ForeverDB_Collector, the Drop Tables addon, Questicus) - checked first (below).
3. **Open databases**, in this order: QuestieDB's Forever data (GPL-3.0), AllTheThings (MIT), VMaNGOS and cMaNGOS
   (GPL), pfQuest (MIT), LegacyForever and Shortest Path Forever (GPL), InFlight (MIT); Kovarel's reputation reference
   with the author's permission.
4. **Hand-checked corrections** (`fixes.json`): single facts confirmed in game or in a public guide, each with its source
   written next to it.

No website's data is copied. Every source, its version and its licence is in `LICENSE-DATA.txt` (shipped in the addon)
and in each build's release notes.

## Every 30 minutes: the data checkup

Other players' recordings never go straight into a release. A checkup (`tools/comb.py`) reads every new upload and:

- refuses anything that isn't a ForeverDB_Collector block, from an upload of the wrong shape or size;
- removes impossible values (ids, levels, prices, counts, drop rates, coordinates out of range), items that were
  never in the game, and copies of what the database already has;
- **holds anything unusual until a second, different player confirms it** - one player alone can't add a new drop,
  rename an NPC or move a quest giver; renames are taken only from the maintainer's own accounts, and other players'
  names only fill a name the sources don't have;
- blocks senders whose uploads are mostly junk.

What it kept, held and removed is in `COMB.md` with every build. A build only uses what passed.

## Every build

- **Twice a day and after each checkup that found something**, the database is rebuilt from scratch on GitHub Actions.
- **Cross-check report** (`REPORT.md`): where the sources disagree (names, levels, drop rates), with examples.
- **Missing-data report** (`COVERAGE.md`, and `gaps` in the database): per zone, the quests without a giver, ender,
  spot or details, and the NPCs / objects without a name or spot - what the collector should look for next.
- **Release notes** name every source version and the data's hash. A build whose data didn't change isn't published.
- Every upload to CurseForge is tagged for WoW Forever 1.60.1 only.

## Tests

Every change runs the full test suites before it can be published, and every fix comes with a test that fails on the
code before it:

| Suite | What it covers |
| --- | --- |
| `tests/run_tests.py` (230 checks) | the importers, the merge, the build, the checkup, the slices, every hand-correction key, the derived tables (quest flags, gaps, recipes, gathering nodes, rares, treasures, recent drop rates) |
| `tests/collector_test.lua` | ForeverDB_Collector in a mock of the game: recording, the database check, sharing, receipts, auction scans, dungeon runs, the install check |
| `tests/collector_two_test.lua` | two collectors talking to each other: sharing within a guild or group only, late logins, a full guildmate |
| `tests/api_test.lua` | `ForeverDBAPI` on a test database and on a real build |
| `tests/bugreport_test.lua`, `tests/bugbutton_test.lua` | the in-game bug reporter |
| `sync-app/test/run.js` | the ForeverDB Sync desktop app |

The Lua suites run under Lua 5.1, the language version the game uses.

## Reviews

Larger changes are reviewed in rounds by a reviewer who didn't write them: it reads the change, writes scenarios meant
to break it, runs them, and reports real bugs. Fixes go back to it until it finds nothing new. The December 2026 audit
of the whole pipeline took four such rounds.

## Reporting a problem

- In game: `/bug` (ForeverDB_Collector) - it sends the report with the game version, zone and Lua errors, and you can
  follow the answer in ForeverDB Sync.
- On GitHub: open an issue at https://github.com/foreverfraddons/forever-db/issues.

ForeverDB is not affiliated with foreverdb.net or with Blizzard Entertainment.
