#!/bin/bash
# dungeons.sh <seconds>: builds the maps of dungeons.txt into ~/work/nav/dg/C<map id>/ (again and again until "53 done"; three aren't in the
# client's files: 2970, 2974, 2994 ...), then: python3 dgjoin.py dg C new.lua ForeverDB_Nav_Instances.lua (the old one: its links stay)
cd ~/work/nav; T0=$SECONDS
while read id fid name; do
  [ -f dg/C$id/done ] && continue
  left=$(( $1 - (SECONDS - T0) )); [ $left -lt 8 ] && break
  r=$(MAPF=$fid OUT=$PWD/dg/C$id python3 batch.py "$W" $id $left 2>&1 | tail -4)      # W = the game's folder
  if echo "$r" | grep -q "left 0 of"; then touch dg/C$id/done; else echo "$id: $(echo "$r" | tail -1 | cut -c1-120)"; fi
done < dungeons.txt
echo "$(ls dg/C*/done | wc -l) done"
