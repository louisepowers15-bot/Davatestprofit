#!/usr/bin/env python3
"""Leakage-aware chronological backtest for the independent market models.

For each historical match, build the prediction using only matches dated strictly
before that match date. Reports market-level Brier score, log loss, hit rate,
coverage and builder-leg performance. It does not infer bookmaker value or
combined-builder probability because historical odds are not consistently present.
"""
from __future__ import annotations
import argparse, csv, json, math, random
from collections import defaultdict
from pathlib import Path
import market_models

ROOT=Path(__file__).resolve().parent
HISTORY=ROOT/'history'/'matches.json'


def outcome(row, market, selection):
    hs,as_ = row.get('home_score'),row.get('away_score')
    if hs is None or as_ is None: return None
    hs,as_=int(hs),int(as_)
    if market=='Match result':
        if selection=='Draw': return int(hs==as_)
        if selection.endswith(' win'):
            # Team name is checked against the actual side, avoiding string assumptions.
            team=selection[:-4]
            if market_models.history_store:
                hn=market_models.history_store.norm(row.get('home_name') or '')
                an=market_models.history_store.norm(row.get('away_name') or '')
                tn=market_models.history_store.norm(team)
                if tn==hn: return int(hs>as_)
                if tn==an: return int(as_>hs)
            return None
    if market=='Total goals':
        total=hs+as_
        side,line=selection.split()
        line=float(line)
        return int(total>line) if side=='Over' else int(total<line)
    if market=='BTTS':
        yes=hs>0 and as_>0
        return int(yes if selection=='Yes' else not yes)
    if market=='Total corners':
        ch,ca=row.get('corners_home'),row.get('corners_away')
        if ch is None or ca is None: return None
        total=float(ch)+float(ca); side,line=selection.split(); line=float(line)
        return int(total>line) if side=='Over' else int(total<line)
    if market=='Total cards':
        vals=[row.get(k) for k in ('yellow_cards_home','yellow_cards_away','red_cards_home','red_cards_away')]
        if any(v is None for v in vals): return None
        total=sum(float(v) for v in vals); side,line=selection.split(); line=float(line)
        return int(total>line) if side=='Over' else int(total<line)
    return None


def stats(items):
    if not items: return {'n':0}
    n=len(items); brier=sum((p-y)**2 for p,y in items)/n
    eps=1e-9
    ll=-sum(y*math.log(max(eps,min(1-eps,p)))+(1-y)*math.log(max(eps,min(1-eps,1-p))) for p,y in items)/n
    return {'n':n,'brier':round(brier,4),'log_loss':round(ll,4),'hit_rate_at_0_5':round(sum((p>=.5)==bool(y) for p,y in items)/n,4),'mean_probability':round(sum(p for p,_ in items)/n,4),'actual_rate':round(sum(y for _,y in items)/n,4)}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--max-matches',type=int,default=200)
    args=ap.parse_args()
    rows=json.loads(HISTORY.read_text())
    rows=[r for r in rows if r.get('date') and r.get('home_score') is not None and r.get('away_score') is not None]
    rows.sort(key=lambda r:(r['date'],r.get('league',''),r.get('home_name','')))
    # Deterministic evenly spaced sample across the full chronological range.
    if len(rows)>args.max_matches:
        step=len(rows)/args.max_matches
        sample=[rows[min(len(rows)-1,int(i*step))] for i in range(args.max_matches)]
    else: sample=rows
    scored=defaultdict(list); builder=defaultdict(list); by_league=defaultdict(lambda:defaultdict(list))
    league_history=defaultdict(list)
    for r in rows: league_history[r.get('league','')].append(r)
    predictions=[]; result_probs={}; skipped=0
    for i,row in enumerate(sample,1):
        match={'league':row.get('league',''),'date':row['date'],'kickoff_iso':row['date']+'T00:00:00Z','home':{'name':row.get('home_name','')},'away':{'name':row.get('away_name','')}}
        prior=[r for r in league_history[row.get('league','')] if r.get('date','') < row['date']]
        if len(prior)<30:
            skipped+=1; continue
        model=market_models.build_market_model(match,prior)
        for m in model.get('markets',[]):
            y=outcome(row,m['market'],m['selection'])
            if y is None: continue
            p=float(m['probability'])
            selection=m['selection']
            if m['market']=='Match result':
                if selection=='Draw': selection='Draw'
                elif selection.endswith(' win'):
                    selection='Home win' if market_models.history_store.norm(selection[:-4])==market_models.history_store.norm(row.get('home_name','')) else 'Away win'
            key=m['market']+' | '+selection
            scored[key].append((p,y)); by_league[row.get('league','')][key].append((p,y))
            if m['market']=='Match result':
                result_probs.setdefault(row.get('id') or f"{row['date']}|{row.get('home_name')}|{row.get('away_name')}",{})[selection]=p
        for kind,threshold in [('full',.55),('safer',.67)]:
            for m in market_models.build_bet_builders(model).get(kind,[]):
                y=outcome(row,m['market'],m['selection'])
                if y is not None:
                    builder[kind].append((float(m['probability']),y))
                    predictions.append({'date':row['date'],'league':row.get('league'),'home':row.get('home_name'),'away':row.get('away_name'),'builder':kind,'market':m['market'],'selection':m['selection'],'probability':m['probability'],'actual':y})
        if i%250==0: print(f'Processed {i}/{len(sample)}',flush=True)
    result_rows=[]
    for row in sample:
        rid=row.get('id') or f"{row['date']}|{row.get('home_name')}|{row.get('away_name')}"
        probs=result_probs.get(rid,{})
        if len(probs)==3:
            actual='Home win' if row['home_score']>row['away_score'] else ('Away win' if row['away_score']>row['home_score'] else 'Draw')
            result_rows.append((max(probs,key=probs.get),actual))
    result_accuracy=(sum(p==y for p,y in result_rows)/len(result_rows)) if result_rows else None
    report={'method':'chronological; each fixture uses only history with date strictly before fixture date','history_matches':len(rows),'tested_matches':len(sample)-skipped,'skipped_insufficient_history':skipped,'one_x_two_top_pick_accuracy':{'n':len(result_rows),'accuracy':round(result_accuracy,4) if result_accuracy is not None else None},'markets':{k:stats(v) for k,v in sorted(scored.items())},'builder_legs':{k:stats(v) for k,v in builder.items()},'limitations':['This is a sampled retrospective evaluation, not a prospective live trial.','Same-day earlier fixtures are excluded to avoid leakage.','No reliable historical bookmaker prices, so ROI/value is not calculated.','Builder legs are evaluated individually; correlated combined-builder outcomes are not estimated.','Probability calibration is not established by hit rate alone.']}
    out=ROOT/'backtest_report.json'; out.write_text(json.dumps(report,indent=2))
    with (ROOT/'backtest_predictions.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['date','league','home','away','builder','market','selection','probability','actual']); w.writeheader(); w.writerows(predictions)
    lines=['CHRONOLOGICAL BACKTEST SUMMARY',f"History: {len(rows):,} matches",f"Tested: {len(sample)-skipped:,} sampled matches (skipped {skipped} with fewer than 30 prior league matches)",'','MARKETS']
    for k,v in sorted(scored.items()):
        z=stats(v)
        if z.get('n',0)>=20:
            hit=f", binary hit={z['hit_rate_at_0_5']:.1%}" if not k.startswith('Match result |') else ''
            lines.append(f"{k}: n={z['n']}, Brier={z['brier']:.4f}, log-loss={z['log_loss']:.4f}{hit}, predicted={z['mean_probability']:.1%}, actual={z['actual_rate']:.1%}")
    lines += ['',f"1X2 top-pick accuracy: {result_accuracy:.1%} across {len(result_rows)} matches" if result_accuracy is not None else '1X2 top-pick accuracy: unavailable','','BUILDER LEGS']
    for k,v in builder.items():
        z=stats(v); lines.append(f"{k}: n={z.get('n',0)}, Brier={z.get('brier')}, log-loss={z.get('log_loss')}, hit={z.get('hit_rate_at_0_5')}")
    lines += ['','Limitations: sampled retrospective test; no dependable historical odds; individual builder legs only; no calibrated combined-builder probability.']
    (ROOT/'BACKTEST_SUMMARY.txt').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))
    print(f'Wrote {out}, BACKTEST_SUMMARY.txt and backtest_predictions.csv')
if __name__=='__main__': main()
