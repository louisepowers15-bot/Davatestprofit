#!/usr/bin/env python3
"""Print historical corner/card coverage by competition from history/matches.json."""
import json
from collections import defaultdict
from pathlib import Path
import history_store

rows=history_store.load_matches()
stats=defaultdict(lambda:[0,0,0])
for r in rows:
    league=r.get('league') or 'Unknown'; stats[league][0]+=1
    if r.get('corners_home') is not None and r.get('corners_away') is not None: stats[league][1]+=1
    if r.get('yellow_cards_home') is not None and r.get('yellow_cards_away') is not None: stats[league][2]+=1
print(f"Historical matches: {len(rows)}")
print(f"{'Competition':28} {'Matches':>8} {'Corners':>10} {'Cards':>10}")
for league,(n,c,k) in sorted(stats.items(),key=lambda x:(-x[1][0],x[0])):
    print(f"{league[:28]:28} {n:8d} {c:7d} ({c/n:4.0%}) {k:7d} ({k/n:4.0%})")
