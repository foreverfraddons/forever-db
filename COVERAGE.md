# What ForeverDB still lacks (ForeverDB 2026-12-14)

Quests, quest givers / enders, vendors and trainers the database has no giver, ender, spot, details or name for yet. ForeverDB_Collector fills these in as players meet them (the gaps are also in the database itself: `gaps`). Letters: g no giver, e no ender, s giver without a spot, t ender without a spot, x no quest details, n no title / name.

| | count |
| --- | --- |
| quests with a gap | 111 |
| npcs with a gap | 73 |
| objects with a gap | 5 |

## Where players stood vs the database (ihz)

45 spots checked against the known spawns: 1 more than 40 yd from every known spawn of what they talked to / looted (a moved or missing spawn), 3 more than a floor (6 yd) off the known spawn height.

| Key | Name | Continent | x | y | yd off | players |
| --- | --- | --- | --- | --- | --- | --- |
| c10665 | Junior Apothecary Holland | 0 | 2397.8 | 397.1 | 52 | 1 |

| Key | Name | Continent | x | y | height | known height | players |
| --- | --- | --- | --- | --- | --- | --- | --- |
| c15659 | Auctioneer Jaxon | 0 | -8813.3 | 661.9 | 61.2 | 97 | 1 |
| c3310 | Doras | 1 | 1677.9 | -4316.4 | -4.3 | 62 | 1 |
| c9856 | Auctioneer Grimful | 1 | 1692.8 | -4452.9 | -3.4 | 20 | 1 |

| Zone | Quests | g | e | s | t | x | n | Examples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (no zone) | 43 | 16 | 30 | 1 | 0 | 32 | 11 | 1 The "Chow" Quest (123)aa (ex), 912 Stonesplinter Trogg Disguise (gex), 1288 Vimes's Report (x) |
| (quest category 141: class / profession / event) | 133 | 0 | 2 | 4 | 4 | 0 | 0 | 7643 Ancient Equine Spirit (t), 7644 Blessed Arcanite Barding (s), 7647 Judgment and Redemption (t) |
| Alcaz Prison | 15 | 0 | 0 | 5 | 5 | 0 | 0 | 95262 The Secret Prison (t), 95263 Somber News (s), 95309 No Orc Left Behind (t) |
| Riverglades | 174 | 4 | 4 | 0 | 0 | 0 | 0 | 95181 Twilight Scouting Report (ge), 96027 Might Over Magic (ge), 96028 Magic Over Might (ge) |
| Darkspear Islands | 33 | 3 | 3 | 0 | 0 | 0 | 0 | 98913 Theramore Basic Care Package (ge), 98914 Darkspear's Standard Care Package (ge), 98915 Darkspear's Advanced Care Package (ge) |
| The Maul | 4 | 4 | 2 | 0 | 0 | 0 | 0 | 97270 Brawl at the Maul (g), 97271 Maul or Nothing! (ge), 99233 Brawl at the Maul (g) |
| (quest category 262: class / profession / event) | 80 | 3 | 2 | 0 | 0 | 0 | 0 | 94779 Divine Grace (g), 94825 Confounding Flash (ge), 94826 Confounding Flash (ge) |
| Eastern Plaguelands | 115 | 1 | 2 | 1 | 0 | 0 | 0 | 8152 Rapid Escape (e), 8946 Proof of Life (s), 9378 DND FLAG The Dread Citadel - Naxxramas (ge) |
| Alterac Valley | 86 | 2 | 0 | 1 | 1 | 0 | 0 | 6901 Launch the Attack! (st), 7221 Speak with Prospector Stonehewer (g), 7222 Speak with Voggah Deathgrip (g) |
| Warsong Gulch | 64 | 2 | 2 | 0 | 0 | 0 | 0 | 8290 Vanquish the Invaders (ge), 8295 Quell the Silverwing Usurpers (ge) |
| (quest category 366: class / profession / event) | 72 | 0 | 2 | 2 | 0 | 0 | 0 | 98977 Mossheart the Elder (es), 98983 Frostleaf the Elder (es) |
| Krol'dok Stronghold | 15 | 2 | 2 | 0 | 0 | 0 | 0 | 94969 Krol'dok No More! (ge), 95056 Krol'dok No More! (ge) |
| Excavation Site: Wetlands | 14 | 0 | 0 | 2 | 2 | 0 | 0 | 95647 Lost in the Thicket Things (t), 95772 Songblade Search (t), 95795 Fallen in the Fen (s) |
| Dire Maul | 39 | 2 | 1 | 0 | 0 | 0 | 0 | 1318 Unfinished Gordok Business (ge), 84555 Nostro's Compendium (g) |
| (quest category 368: class / profession / event) | 31 | 0 | 1 | 2 | 0 | 0 | 0 | 9292 Cracked Necrotic Crystal (s), 9310 Faint Necrotic Crystal (s), 98471 Message from the Supreme Magister (e) |
| Shen'dralas | 38 | 0 | 0 | 0 | 3 | 0 | 0 | 93394 Meeting the Magister (t), 93568 Partially Digested Collar (t), 93606 Not on Squealing Terms (t) |
| Arathi Highlands | 58 | 1 | 1 | 0 | 0 | 0 | 0 | 636 Legends of the Earth (ge) |
| Blackfathom Deeps | 14 | 2 | 0 | 0 | 0 | 0 | 0 | 78916 The Heart of the Void (g), 78917 The Heart of the Void (g) |
| Silithus | 119 | 1 | 1 | 0 | 0 | 0 | 0 | 8856 Desert Survival Kits (ge) |
| (quest category 121: class / profession / event) | 46 | 1 | 1 | 0 | 0 | 0 | 0 | 8869 Sweet Serenity (ge) |
| (quest category 22: class / profession / event) | 74 | 1 | 1 | 0 | 0 | 0 | 0 | 79637 A Ticking Present (ge) |
| Gnomeregan | 29 | 2 | 0 | 0 | 0 | 0 | 0 | 80324 The Mad King (g), 80325 The Mad King (g) |
| Blackrock Depths | 43 | 0 | 0 | 1 | 1 | 0 | 0 | 82062 Ever After (st) |
| Blackrock Spire | 38 | 0 | 0 | 1 | 1 | 0 | 0 | 5047 Pip Quickwit, At Your Service! (s), 8995 Mea Culpa, Lord Valthalak (t) |
| Blackmaw Hold | 19 | 0 | 0 | 1 | 1 | 0 | 0 | 92067 Feeding Time! (st) |
| Ruins of Lordaeron | 13 | 0 | 1 | 1 | 0 | 0 | 0 | 95250 Abominable Creatures (es) |
| City of Dalaran | 12 | 0 | 0 | 1 | 1 | 0 | 0 | 96987 Opportunistic Education (st) |
| (quest category 666: class / profession / event) | 101 | 1 | 1 | 0 | 0 | 0 | 0 | 98287 Camping 101: Engineering (ge) |
| The Hall of Thanes | 4 | 0 | 0 | 1 | 1 | 0 | 0 | 96395 An Ancient Grudge (st) |
| Hillsbrad Foothills | 57 | 0 | 1 | 0 | 0 | 0 | 0 | 99326 Your First Horse (e) |
| Sunken Temple | 9 | 0 | 0 | 1 | 0 | 0 | 0 | 8733 Eranikus, Tyrant of the Dream (s) |
| (quest category 61: class / profession / event) | 102 | 0 | 0 | 0 | 1 | 0 | 0 | 7631 Dreadsteed of Xoroth (t) |
| Azshara | 85 | 1 | 0 | 0 | 0 | 0 | 0 | 86747 Legashi Horns (g) |
| Blackrock Mountain | 15 | 0 | 0 | 1 | 0 | 0 | 0 | 8996 Return to Bodley (s) |
| Stratholme | 16 | 0 | 0 | 0 | 1 | 0 | 0 | 8945 Dead Man's Plea (t) |
| Crafting | 150 | 0 | 1 | 0 | 0 | 0 | 0 | 94357 Craftsman's Writ: Cenarion Herb Bag (e) |
| The Shaper's Terrace | 6 | 1 | 0 | 0 | 0 | 0 | 0 | 95790 Digestible Research (g) |
