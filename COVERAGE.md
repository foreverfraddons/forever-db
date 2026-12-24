# What ForeverDB still lacks (ForeverDB 2026-12-24)

Quests, quest givers / enders, vendors and trainers the database has no giver, ender, spot, details or name for yet. ForeverDB_Collector fills these in as players meet them (the gaps are also in the database itself: `gaps`). Letters: g no giver, e no ender, s giver without a spot, t ender without a spot, x no quest details, n no title / name.

| | count |
| --- | --- |
| quests with a gap | 100 |
| npcs with a gap | 68 |
| objects with a gap | 5 |

## Where players stood vs the database (ihz)

1044 spots checked against the known spawns: 9 more than 40 yd from every known spawn of what they talked to / looted (a moved or missing spawn), 64 more than a floor (6 yd) off the known spawn height.

| Key | Name | Continent | x | y | yd off | players |
| --- | --- | --- | --- | --- | --- | --- |
| c10182 | Rexxar | 1 | -1095.3 | 2028.9 | 1357 | 1 |
| c10182 | Rexxar | 1 | -2285.8 | 2391.5 | 942 | 1 |
| c10182 | Rexxar | 1 | -2436.8 | 2338.4 | 785 | 1 |
| c3222 | Brave Wildrunner | 1 | -2209.3 | -396.9 | 143 | 1 |
| c1738 | Deathguard Terrence | 0 | 2228.6 | 255.0 | 131 | 1 |
| c3367 | Felika | 1 | 1737.3 | -4447.9 | 114 | 1 |
| c10881 | Bluff Runner Windstrider | 1 | -1289.8 | 101.9 | 57 | 1 |
| o2043 | Khadgar's Whisker | 0 | -1850.0 | -3047.2 | 54 | 1 |
| c10665 | Junior Apothecary Holland | 0 | 2397.8 | 397.1 | 52 | 1 |

| Key | Name | Continent | x | y | height | known height | players |
| --- | --- | --- | --- | --- | --- | --- | --- |
| c11026 | Sprite Jumpsprocket | 0 | -8351.5 | 646.1 | 80.8 | 96 | 1 |
| c11069 | Jenova Stoneshield | 0 | -8432.3 | 556.5 | 66.7 | 95 | 1 |
| c1285 | Thurman Mullby | 0 | -8830.5 | 598.6 | 61.9 | 96 | 1 |
| c1286 | Edna Mullby | 0 | -8823.5 | 599.6 | 61.8 | 96 | 1 |
| c1287 | Marda Weller | 0 | -8790.4 | 612.5 | 61.4 | 97 | 1 |
| c1289 | Gunther Weller | 0 | -8792.0 | 611.4 | 61.3 | 97 | 1 |
| c1289 | Gunther Weller | 0 | -8789.0 | 608.2 | 61.4 | 97 | 1 |
| c1295 | Lara Moore | 0 | -8777.5 | 642.3 | 61.0 | 97 | 1 |
| c1313 | Maria Lumere | 0 | -8985.7 | 755.3 | 64.6 | 98 | 1 |
| c13435 | Khole Jinglepocket | 0 | -8810.3 | 640.9 | 61.1 | 94 | 1 |
| c13436 | Guchie Jinglepocket | 0 | -8808.9 | 639.4 | 60.9 | 94 | 1 |
| c1351 | Brother Cassius | 0 | -8518.5 | 797.3 | 61.4 | 107 | 1 |
| c15659 | Auctioneer Jaxon | 0 | -8813.3 | 661.9 | 61.2 | 97 | 1 |
| c15659 | Auctioneer Jaxon | 0 | -8812.8 | 655.3 | 60.9 | 97 | 1 |
| c1646 | Baros Alexston | 0 | -8549.5 | 721.0 | 58.9 | 102 | 1 |
| c1719 | Warden Thelwater | 0 | -8801.0 | 827.4 | 59.1 | 98 | 1 |
| c1749 | Lady Katrana Prestor | 0 | -8439.2 | 333.5 | 69.9 | 123 | 1 |
| c2327 | Shaina Fuller | 0 | -8515.0 | 804.0 | 62.4 | 107 | 1 |
| c2456 | Newton Burnside | 0 | -8931.7 | 615.3 | 78.2 | 100 | 1 |
| c2457 | John Burnside | 0 | -8935.8 | 622.9 | 79.3 | 100 | 1 |
| c2879 | Karrina Mekenda | 0 | -8422.8 | 551.0 | 66.9 | 96 | 1 |
| c313 | Theocritus | 0 | -9555.1 | -728.0 | 63.0 | 99 | 1 |
| c313 | Theocritus | 0 | -9551.4 | -724.9 | 91.4 | 99 | 1 |
| c4551 | Michael Garrett | 0 | 1566.5 | 263.0 | -66.1 | -43 | 1 |
| c482 | Elling Trias | 0 | -8854.8 | 575.7 | 74.9 | 101 | 1 |

## Spawn points far from the servers' spawns (spfar)

67 NPCs / objects have 104 spawn points 250+ yd from every spawn the server databases have on that map (an event's spawns - an escort's ambushers, a summon - or an old position). They're flagged, not dropped; checked ones go in fixes.json spdel.

| Key | Name | Map | Points | yd off | server spawns |
| --- | --- | --- | --- | --- | --- |
| o181358 | Hanging, Square, Large - MFF | 0 | 295,-2009 | 9496 | 5 |
| o180774 | Banner | 1 | 7570,-2903 | 5447 | 7 |
| c13326 | Seasoned Defender | 30 | -5337,563 | 4024 | 28 |
| o181358 | Hanging, Square, Large - MFF | 1 | -4432,257 | 3135 | 11 |
| o181307 | Camp Mug | 0 | -11272,-3058 / -8824,873 | 2527 | 7 |
| c15384 | World Trigger | 0 | -8765,835 | 2009 | 8 |
| c7107 | Jadefire Trickster | 1 | 4956,-467 | 1331 | 26 |
| c7111 | Jadefire Hellcaller | 1 | 4968,-472 | 1325 | 13 |
| c604 | Plague Spreader | 0 | -11256,-359 | 1032 | 29 |
| c4390 | Elder Murk Thresher | 1 | -3565,-3851 / -3714,-3892 | 773 | 11 |
| c15769 | Resonating Crystal | 1 | -5096,-1389 / -5511,-3270 / -5298,-1808 | 731 | 12 |
| c16451 | Deathknight Vindicator | 533 | 2879,-3883 | 609 | 5 |
| c16452 | Necro Knight Guardian | 533 | 2874,-3888 / 2884,-3878 | 600 | 10 |
| c15743 | Colossal Anubisath Warbringer | 1 | -7180,1020 / -7165,924 | 572 | 26 |
| c9397 | Living Storm | 1 | -9058,-3652 | 490 | 5 |
| c501 | Riverpaw Herbalist | 0 | -10085,1869 | 460 | 22 |
| c3236 | Barrens Kodo | 1 | -3806,-1841 / -1557,-1963 / -2548,-1823 | 457 | 6 |
| c6148 | Cliff Walker | 1 | 3522,-4130 | 455 | 27 |
| c4701 | Dying Kodo | 1 | -574,1607 / -772,2008 | 443 | 16 |
| c7584 | Wandering Forest Walker | 1 | -4166,305 / -4894,335 | 435 | 5 |
| c846 | Ghoul | 0 | -11276,1023 | 419 | 9 |
| c10605 | Scarlet Medic | 0 | 1423,-1461 | 401 | 29 |
| c1831 | Scarlet Hunter | 0 | 1423,-1461 | 401 | 29 |
| c1835 | Scarlet Invoker | 0 | 1423,-1461 | 401 | 29 |
| c4953 | Moccasin | 0 | -10179,-2522 | 388 | 18 |
| c3782 | Shadethicket Stone Mover | 1 | 2886,-2605 | 358 | 29 |
| c5617 | Wastewander Shadow Mage | 1 | -7015,-4384 / -6917,-4418 | 358 | 24 |
| o178437 | Wreath | 0 | -8542,459 / -8400,677 | 341 | 15 |
| c7025 | Blackrock Soldier | 0 | -7695,-1473 | 338 | 11 |
| c3275 | Kolkar Marauder | 1 | -919,-2179 | 333 | 14 |

| Zone | Quests | g | e | s | t | x | n | Examples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (no zone) | 44 | 17 | 26 | 0 | 0 | 27 | 7 | 1 The "Chow" Quest (123)aa (ex), 912 Stonesplinter Trogg Disguise (gex), 1288 Vimes's Report (x) |
| Alcaz Prison | 15 | 0 | 0 | 5 | 5 | 0 | 0 | 95262 The Secret Prison (t), 95263 Somber News (s), 95309 No Orc Left Behind (t) |
| Riverglades | 174 | 4 | 4 | 0 | 0 | 0 | 0 | 95181 Twilight Scouting Report (ge), 96027 Might Over Magic (ge), 96028 Magic Over Might (ge) |
| (quest category 141: class / profession / event) | 133 | 0 | 2 | 2 | 3 | 0 | 0 | 7647 Judgment and Redemption (t), 79946 A Brother In Need (t), 79963 By The Light's Grace (st) |
| Hyjal Summit | 3 | 0 | 0 | 3 | 3 | 0 | 0 | 93314 The Gods of the Summit (st), 99600 The Darkness Below (st), 99602 The Wild King Must Die (st) |
| (quest category 262: class / profession / event) | 80 | 3 | 2 | 0 | 0 | 0 | 0 | 94779 Divine Grace (g), 94825 Confounding Flash (ge), 94826 Confounding Flash (ge) |
| Darkspear Islands | 34 | 2 | 3 | 0 | 0 | 0 | 0 | 98913 Theramore Basic Care Package (ge), 98914 Darkspear's Standard Care Package (ge), 98915 Darkspear's Advanced Care Package (e) |
| Alterac Valley | 86 | 2 | 0 | 1 | 1 | 0 | 0 | 6901 Launch the Attack! (st), 7221 Speak with Prospector Stonehewer (g), 7222 Speak with Voggah Deathgrip (g) |
| Warsong Gulch | 64 | 2 | 2 | 0 | 0 | 0 | 0 | 8290 Vanquish the Invaders (ge), 8295 Quell the Silverwing Usurpers (ge) |
| (quest category 366: class / profession / event) | 72 | 0 | 2 | 2 | 0 | 0 | 0 | 98977 Mossheart the Elder (es), 98983 Frostleaf the Elder (es) |
| Krol'dok Stronghold | 15 | 2 | 2 | 0 | 0 | 0 | 0 | 94969 Krol'dok No More! (ge), 95056 Krol'dok No More! (ge) |
| Excavation Site: Wetlands | 14 | 0 | 0 | 2 | 2 | 0 | 0 | 95647 Lost in the Thicket Things (t), 95772 Songblade Search (t), 95795 Fallen in the Fen (s) |
| The Maul | 4 | 2 | 2 | 0 | 0 | 0 | 0 | 97271 Maul or Nothing! (ge), 99234 Brawl at the Maul (ge) |
| Dire Maul | 39 | 2 | 1 | 0 | 0 | 0 | 0 | 1318 Unfinished Gordok Business (ge), 84555 Nostro's Compendium (g) |
| Eastern Plaguelands | 115 | 1 | 1 | 1 | 0 | 0 | 0 | 8946 Proof of Life (s), 9378 DND FLAG The Dread Citadel - Naxxramas (ge) |
| (quest category 368: class / profession / event) | 31 | 0 | 1 | 2 | 0 | 0 | 0 | 9292 Cracked Necrotic Crystal (s), 9310 Faint Necrotic Crystal (s), 98471 Message from the Supreme Magister (e) |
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
| Sunken Temple | 9 | 0 | 0 | 1 | 0 | 0 | 0 | 8733 Eranikus, Tyrant of the Dream (s) |
| (quest category 61: class / profession / event) | 102 | 0 | 0 | 0 | 1 | 0 | 0 | 7631 Dreadsteed of Xoroth (t) |
| Blackrock Mountain | 15 | 0 | 0 | 1 | 0 | 0 | 0 | 8996 Return to Bodley (s) |
| Stratholme | 16 | 0 | 0 | 0 | 1 | 0 | 0 | 8945 Dead Man's Plea (t) |
| Shen'dralas | 38 | 0 | 0 | 0 | 1 | 0 | 0 | 93606 Not on Squealing Terms (t) |
| The Shaper's Terrace | 6 | 1 | 0 | 0 | 0 | 0 | 0 | 95790 Digestible Research (g) |
