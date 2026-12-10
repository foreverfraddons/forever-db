# Navmesh check: spawns on floors no path reaches (ForeverDB_Nav v2, 2026-12-10)

Made by `tools/navmesh/reach.py` on the raw tiles: every spawn with a height (ForeverDB `spwz`) is matched to the
floor it stands on (within 4 yd of its height); **island** = that floor doesn't join the tile's big walkable area
or a tile edge, so no planner can lead anyone there. Some are meant to be out of reach (rooftops, guards on walls,
boats, places reached by a lift, portal or jump); the rest are where the build misses a stair, ramp or door.
**No floor near** = nothing walkable within 4 yd of the spawn's height (water, flying, behind a counter, on a
table) - the readers snap to the nearest floor for those. `islands.py` counts upper-floor islands per tile the
same way without spawns (`PER=40 python3 islands.py out0`).

| spawns: reachable / island / no floor near | v1 (2026-12-09) | v2 (2026-12-10) |
|---|---|---|
| Eastern Kingdoms | 15,807 / 2,296 / 3,775 | 18,449 / **231** / 3,198 |
| Kalimdor | 15,679 / 1,546 / 3,727 | 16,828 / **254** / 3,870 |

v2 changes: terrain holes read per map chunk (v1 applied the last chunk's holes to the whole tile, which sealed
the doors of dug-in buildings, caves and mines - Kharanos, Anvilmar, Dun Garok, Bael'dun ...), cell 0.5 yd
(narrow stairs - Andorhal - survive the 0.5 yd body radius).

133 places left (spawns within 40 yd grouped), most spawns first:

| spawns | continent | x, y | z | tile | examples |
|---|---|---|---|---|---|
| 25 | Eastern Kingdoms | -9292, -3310 | 141/150/151 | 38_49 | c397 Morganth, c429 Shadowhide Darkweaver, c431 Shadowhide Slayer |
| 22 | Kalimdor | 7206, -742 | 85/94 | 33_18 | c2337 Dark Strand Voidcaller, c3660 Athrikus Narassin, o148660 Chair |
| 18 | Kalimdor | -2082, -3642 | 87/96/97 | 38_35 | c3386 Theramore Preserver, c3393 Captain Fairmount, o148736 Wooden Chair |
| 9 | Eastern Kingdoms | -3786, -666 | 5 | 33_39 | o138614 Wooden Chair, o148866 Wooden Chair, o61919 Wooden Chair |
| 9 | Eastern Kingdoms | -6615, -3827 | 264/265/268/271 | 39_44 | o102988 Short Wooden Seat, o102991 Short Wooden Seat, o102992 Short Wooden Seat |
| 9 | Kalimdor | -3990, -4593 | 7 | 40_39 | o138614 Wooden Chair, o148866 Wooden Chair, o61919 Wooden Chair |
| 9 | Kalimdor | -3998, -5021 | 7 | 41_39 | o138614 Wooden Chair, o148866 Wooden Chair, o61919 Wooden Chair |
| 8 | Eastern Kingdoms | -8984, 1025 | 101/102 | 30_48 | c1435 Zardeth of the Black Claw, c1733 Zggi, c461 Demisette Cloyce |
| 8 | Eastern Kingdoms | -8992, 847 | 30/31 | 30_48 | c2485 Larimaine Purdue, c331 Maginor Dumas, c5497 Jennea Cannon |
| 8 | Kalimdor | -4079, -4524 | 6 | 40_39 | o138614 Wooden Chair, o61919 Wooden Chair, o61920 Wooden Chair |
| 7 | Eastern Kingdoms | -15012, 262 | 0/8/13/18 | 31_60 | c1565 Bloodsail Sea Dog, c1653 Bloodsail Elder Magus, c2546 Fleet Master Firallon |
| 7 | Kalimdor | -1458, -3972 | 0/8 | 39_34 | o123330 Buccaneer's Strongbox, o123331 Buccaneer's Strongbox, o123332 Buccaneer's Strongbox |
| 6 | Kalimdor | -1836, 606 | 123/158 | 30_35 | c4668 Burning Blade Summoner, c4705 Burning Blade Invoker, o3945 Mighty Blaze |
| 6 | Kalimdor | 1452, -4209 | 43/44/59 | 39_29 | c14727 Vehena, c5882 Pephredo, c5883 Enyo |
| 5 | Eastern Kingdoms | -11069, -1975 | -24/49/91/232 | 35_52 | c12377 Wailing Spectre, c7370 Restless Shade, o176577 Gate |
| 5 | Kalimdor | -797, -2037 | 96/97 | 35_33 | c5767 Nalpak, c5768 Ebru, c5783 Kalldan Felmoon |
| 5 | Kalimdor | -769, -4949 | 22/23/37 | 41_33 | c10369 Trayexir, c3186 K'waii, c3187 Tai'tasi |
| 4 | Eastern Kingdoms | -11818, 1345 | 4/8 | 29_54 | o180249 Heart of Hakkar Air Rift, o180250 Heart of Hakkar Fire Rift, o180401 Heart of Hakkar Portal Sound |
| 4 | Kalimdor | 1026, -2047 | 125/127 | 35_30 | o179875 ?, o179876 ?, o179877 ? |
| 3 | Eastern Kingdoms | -8387, 685 | 95 | 30_47 | c1416 Grimand Elmore, c7232 Borgus Steelhand, o92011 Grimand's Anvil |
| 3 | Eastern Kingdoms | 969, -1826 | 77 | 35_30 | o1323 Uther's Tomb Statue, o180204 Uther's Tomb Statue, o182483 Uther Shrine Lightbeam |
| 3 | Eastern Kingdoms | -2164, -1683 | -40/-35/-25 | 35_36 | c2596 Daggerspine Sorceress, o2707 Maiden's Folly Charts, o2709 Maiden's Folly Log |
| 3 | Eastern Kingdoms | 2013, -4557 | 80 | 40_28 | c8526 Dark Caster, c8548 Vile Tutor, c8551 Dark Summoner |
| 3 | Eastern Kingdoms | -608, -4569 | 12/28 | 40_33 | c14730 Revantusk Watcher, c14731 Lard, c14736 Primal Torntusk |
| 3 | Kalimdor | -5519, 3477 | -6/-5 | 25_42 | c5333 Hatecrest Serpent Guard, c5336 Hatecrest Sorceress, c5343 Lady Szallah |
| 3 | Kalimdor | -120, 377 | 95/96 | 31_32 | c11917 Gogger Geomancer, c11918 Gogger Stonepounder, o178104 Resonite Crystal |
| 3 | Kalimdor | -339, -1893 | 103/105/106/107 | 35_32 | o164870 Smoke Emitter 02, o176746 Big Barracks Flame, o176747 Small Barracks Flame |
| 3 | Kalimdor | -1135, -5564 | 10/11 | 42_34 | c3206 Voodoo Troll, c3207 Hexed Troll, o102986 Ju-Ju Heap |
| 2 | Eastern Kingdoms | -9801, 1823 | -5/-4/-3/-2 | 28_50 | c456 Murloc Minor Oracle, c513 Murloc Netter |
| 2 | Eastern Kingdoms | -10695, 346 | 44/45 | 31_52 | c2481 Bliztik, c3094 Unseen |
| 2 | Eastern Kingdoms | -2808, -979 | -9/-8/-7/-5 | 33_37 | c1157 Cursed Sailor, c1158 Cursed Marine |
| 2 | Eastern Kingdoms | -2793, -1024 | -3/8 | 33_37 | c1158 Cursed Marine, c1160 Captain Halyndor |
| 2 | Eastern Kingdoms | -6910, -1213 | 214/215 | 34_44 | c5844 Dark Iron Slaver, o179494 Dented Footlocker |
| 2 | Eastern Kingdoms | -6873, -1097 | 193 | 34_44 | c8444 Trade Master Kovic, c8447 Clunk |
| 2 | Eastern Kingdoms | -464, -2874 | 97 | 37_32 | c5598 Atal'ai Exile, o181645 Gryphon Egg |
| 2 | Eastern Kingdoms | -291, -2811 | 95/104 | 37_32 | o18047 ?, o18051 ? |
| 2 | Eastern Kingdoms | -573, -4647 | 28/30 | 40_33 | c14730 Revantusk Watcher, c14734 Revantusk Drummer |
| 2 | Kalimdor | -1636, 3057 | 37/52 | 26_35 | c12033 Wulan, c12338 Shadowprey Guardian |
| 2 | Kalimdor | -5544, 994 | 15/17 | 30_42 | c5236 Gordunni Shaman, c5241 Gordunni Warlord |
| 2 | Kalimdor | -6740, 770 | 129 | 30_44 | c15182 Vish Kozus, c15878 Warcaller Finster |
| 2 | Kalimdor | 7140, 331 | -35/-31/-29/-24 | 31_18 | c2202 Greymist Coastrunner, c2203 Greymist Seer |
| 2 | Kalimdor | -5473, -3153 | 98/99 | 37_42 | c5898 Air Spirit, c5902 Minor Manifestation of Air |
| 2 | Kalimdor | -5438, -3097 | 96/97 | 37_42 | o101751 Shaman Shrine, o63674 Shaman Shrine |
| 2 | Kalimdor | -428, -3452 | 92 | 38_32 | o147538 The Dead Tree, o164644 The Dead Tree |
| 2 | Kalimdor | 743, -4486 | 40 | 40_30 | c3115 Dustwind Harpy, c3116 Dustwind Pillager |
| 2 | Kalimdor | 641, -4485 | 31 | 40_30 | c3115 Dustwind Harpy, c3116 Dustwind Pillager |
| 2 | Kalimdor | -3667, -4754 | 1/2 | 40_38 | o176573 Alliance Bell, o186465 Lighthouse Beam |
| 2 | Kalimdor | -2715, -4990 | 7 | 41_37 | c16072 Tidelord Rrurgaz, o177165 Portcullis |
| 2 | Kalimdor | 2551, -6169 | 138 | 43_27 | o142121 Campfire, o31442 Basic Campfire |
| 1 | Eastern Kingdoms | -11417, 1949 | 11 | 28_53 | o176573 Alliance Bell |
| 1 | Eastern Kingdoms | -10655, 1176 | 46/47 | 29_51 | c6670 Westfall Woodworker |
| 1 | Eastern Kingdoms | -307, 966 | 127 | 30_32 | c1974 Ravenclaw Drudger |
| 1 | Eastern Kingdoms | -8676, 639 | 97 | 30_48 | c68 Stormwind City Guard |
| 1 | Eastern Kingdoms | -8687, 579 | 97 | 30_48 | c68 Stormwind City Guard |
| 1 | Eastern Kingdoms | -8839, 655 | 111 | 30_48 | o178437 Wreath |
| 1 | Eastern Kingdoms | -10104, 1040 | 43 | 30_50 | o175738 Aegwynn and the Dragon Hunt |
| 1 | Eastern Kingdoms | 2292, 292 | 81/82 | 31_27 | c10716 Belfry Bat |
| 1 | Eastern Kingdoms | -9044, 413 | 120 | 31_48 | o180749 Cheer Speaker |
| 1 | Eastern Kingdoms | -14446, 493 | 37 | 31_59 | o180391 Heart of Hakkar Spell Emitter |
| 1 | Eastern Kingdoms | 846, -339 | 233 | 32_30 | c2098 Ram |
| 1 | Eastern Kingdoms | 774, -287 | 153 | 32_30 | c2480 Bro'kin |
| 1 | Eastern Kingdoms | 957, -951 | 163 | 33_30 | c2098 Ram |
| 1 | Eastern Kingdoms | 703, -1111 | 200 | 34_30 | c2098 Ram |
| 1 | Eastern Kingdoms | -4033, -1489 | 167 | 34_39 | o22223 Dwarven Fire |
| 1 | Eastern Kingdoms | -4119, -1260 | 143 | 34_39 | o29151 Dwarven Fire |
| 1 | Eastern Kingdoms | -4824, -1233 | 527 | 34_41 | o176573 Alliance Bell |
| 1 | Eastern Kingdoms | -6773, -1124 | 206 | 34_44 | o179494 Dented Footlocker |
| 1 | Eastern Kingdoms | -6905, -1318 | 214 | 34_44 | o179494 Dented Footlocker |
| 1 | Eastern Kingdoms | -6985, -1138 | 271/272 | 34_45 | o148996 Tower Fire |
| 1 | Eastern Kingdoms | -7029, -1287 | 273 | 34_45 | o149017 Tower Fire |
| 1 | Eastern Kingdoms | -2171, -1723 | -40 | 35_36 | c2596 Daggerspine Sorceress |
| 1 | Eastern Kingdoms | -4959, -1763 | 501 | 35_41 | o22205 Dwarven Fire |
| 1 | Eastern Kingdoms | -8891, -1986 | 136 | 35_48 | o2055 Copper Vein |
| 1 | Eastern Kingdoms | -11182, -1967 | 36 | 35_52 | c12380 Unliving Resident |
| 1 | Eastern Kingdoms | -11080, -1930 | 91 | 35_52 | o176632 Door |
| 1 | Eastern Kingdoms | 1180, -2537 | 85 | 36_29 | c11280 Caer Darrow Cannoneer |
| 1 | Eastern Kingdoms | 1208, -2583 | 98 | 36_29 | c11280 Caer Darrow Cannoneer |
| 1 | Eastern Kingdoms | -4340, -2507 | 252 | 36_40 | c2103 Dragonmaw Scout |
| 1 | Eastern Kingdoms | -7442, -2257 | 347 | 36_45 | c8887 A tormented voice |
| 1 | Eastern Kingdoms | -11162, -2488 | 105 | 36_52 | c7372 Deadwind Warlock |
| 1 | Eastern Kingdoms | -350, -2976 | 100 | 37_32 | o18055 ? |
| 1 | Eastern Kingdoms | 3294, -3653 | 225 | 38_25 | o177671 Plaguewood Smoke |
| 1 | Eastern Kingdoms | 3015, -3431 | 171/226 | 38_26 | o177671 Plaguewood Smoke |
| 1 | Eastern Kingdoms | -10368, -3775 | -7/-3 | 39_51 | o179493 Mossy Footlocker |
| 1 | Eastern Kingdoms | -10402, -3906 | -5 | 39_51 | o179493 Mossy Footlocker |
| 1 | Eastern Kingdoms | 3460, -4947 | 172/183/184/190 | 41_25 | c8561 Mossflayer Shadowhunter |
| 1 | Eastern Kingdoms | 3433, -5036 | 184/185/191 | 41_25 | c8561 Mossflayer Shadowhunter |
| 1 | Kalimdor | 16228, 16403 | -64 | 1_1 | o178934 The Chair |
| 1 | Kalimdor | -5535, 3543 | 1 | 25_42 | c5333 Hatecrest Serpent Guard |
| 1 | Kalimdor | 9942, 2519 | 1318 | 27_13 | c4209 Garryeth |
| 1 | Kalimdor | -2953, 2624 | 69 | 27_37 | o142188 Flame of Samha |
| 1 | Kalimdor | -1973, 1796 | 87 | 28_35 | c4676 Lesser Infernal |
| 1 | Kalimdor | -3287, 2021 | 241 | 28_38 | c7772 Kalin Windflight |
| 1 | Kalimdor | -5812, 1713 | 102 | 28_42 | o141931 Hippogryph Egg |
| 1 | Kalimdor | 1395, 1132 | 252 | 29_29 | c6141 Pridewing Soarer |
| 1 | Kalimdor | -8132, 1525 | 38 | 29_47 | c15341 General Rajaxx |
| 1 | Kalimdor | 1651, 674 | 189 | 30_28 | c4014 Pridewing Consort |
| 1 | Kalimdor | 1405, 1026 | 183 | 30_29 | c4014 Pridewing Consort |
| 1 | Kalimdor | 102, 870 | 142 | 30_31 | c4673 Hatefury Betrayer |
| 1 | Kalimdor | -347, 812 | 95/97 | 30_32 | c4674 Hatefury Shadowstalker |
| 1 | Kalimdor | 1165, 187 | 29/31 | 31_29 | c3988 Venture Co. Operator |
| 1 | Kalimdor | 1456, 306 | 80 | 31_29 | c4009 Raging Cliff Stormer |
| 1 | Kalimdor | -90, 335 | 102 | 31_32 | o178104 Resonite Crystal |
| 1 | Kalimdor | -1265, 24 | 133 | 31_34 | o178434 XMasStocking01 |
| 1 | Kalimdor | -1322, 29 | 145 | 31_34 | o180767 Lantern |
| 1 | Kalimdor | -1107, 111 | 159 | 31_34 | o180767 Lantern |
| 1 | Kalimdor | -1166, 163 | 150 | 31_34 | o180767 Lantern |
| 1 | Kalimdor | -6547, 90 | 170 | 31_44 | c15169 Ralo'shan the Eternal Watcher |
| 1 | Kalimdor | -7179, 435 | 64 | 31_45 | o178553 Hive'Ashi Pod |
| 1 | Kalimdor | -1451, -93 | 192 | 32_34 | o175885 Horde Bell |
| 1 | Kalimdor | -1098, -58 | 158 | 32_34 | o180767 Lantern |
| 1 | Kalimdor | -1281, -111 | 179 | 32_34 | o180767 Lantern |
| 1 | Kalimdor | -1142, -123 | 178 | 32_34 | o180767 Lantern |
| 1 | Kalimdor | 7748, -1049 | 38 | 33_17 | c2071 Moonstalker Matriarch |
| 1 | Kalimdor | -5132, -873 | 55 | 33_41 | c6139 Highperch Soarer |
| 1 | Kalimdor | 7298, -1518 | 180 | 34_18 | c11815 Voriya |
| 1 | Kalimdor | -5158, -1188 | 77 | 34_41 | c6139 Highperch Soarer |
| 1 | Kalimdor | 2401, -1721 | 197 | 35_27 | c8015 Ashenvale Sentinel |
| 1 | Kalimdor | 6110, -4189 | 850 | 39_20 | c10929 Haleh |
| 1 | Kalimdor | 1497, -4228 | 47 | 39_29 | o180762 Troll Hero Portrait |
| 1 | Kalimdor | -3994, -3919 | 92/93 | 39_39 | c4415 Giant Darkfang Spider |
| 1 | Kalimdor | -3802, -3836 | 71 | 39_39 | c4415 Giant Darkfang Spider |
| 1 | Kalimdor | -4057, -3938 | 72 | 39_39 | c4415 Giant Darkfang Spider |
| 1 | Kalimdor | 3975, -4770 | 281 | 40_24 | o148659 Chair |
| 1 | Kalimdor | 1875, -4321 | 32 | 40_28 | o173061 Mighty Blaze |
| 1 | Kalimdor | 1665, -4346 | 40 | 40_28 | o175885 Horde Bell |
| 1 | Kalimdor | 1119, -4657 | 39 | 40_29 | c3118 Dustwind Storm Witch |
| 1 | Kalimdor | 1045, -4689 | 41 | 40_30 | c3118 Dustwind Storm Witch |
| 1 | Kalimdor | 878, -4746 | 30 | 40_30 | c3199 Burning Blade Cultist |
| 1 | Kalimdor | -2827, -4738 | 5 | 40_37 | o176573 Alliance Bell |
| 1 | Kalimdor | -809, -4930 | 23 | 41_33 | c11814 Kali Remik |
| 1 | Kalimdor | 3901, -5427 | 154 | 42_24 | c8405 Ogtinc |
| 1 | Kalimdor | -8066, -5354 | 3/7 | 42_47 | c7857 Southsea Dock Worker |
