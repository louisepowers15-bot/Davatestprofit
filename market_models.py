"""Independent, history-backed football market probabilities.

Only uses matches completed before the fixture date. Missing corners/cards remain
unavailable; no synthetic defaults are introduced. Uses a Poisson approximation
for goals and empirical, league/team-specific rates for corners and cards.
"""
from __future__ import annotations
import math
try:
    import history_store
except ImportError:
    history_store = None


def _f(x):
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def _before(rows, cutoff):
    out=[]
    for r in rows or []:
        d=str(r.get('date') or '')[:10]
        if cutoff and d and d >= cutoff:
            continue
        if _f(r.get('home_score')) is None or _f(r.get('away_score')) is None:
            continue
        out.append(r)
    return sorted(out, key=lambda x: str(x.get('date') or ''), reverse=True)


def _team_values(rows, team, metric, venue=None, limit=12, team_key=None):
    vals=[]
    key=team_key or (history_store.resolve_team(rows, team) if history_store else team.casefold().strip())
    for r in rows:
        hn=history_store.norm(r.get('home_name') or '') if history_store else str(r.get('home_name') or '').casefold().strip(); an=history_store.norm(r.get('away_name') or '') if history_store else str(r.get('away_name') or '').casefold().strip()
        if hn == key and venue in (None,'H'):
            v=_f(r.get(metric+'_home'))
        elif an == key and venue in (None,'A'):
            v=_f(r.get(metric+'_away'))
        else:
            continue
        if v is not None: vals.append(v)
        if len(vals)>=limit: break
    return vals


def _mean(vals): return sum(vals)/len(vals) if vals else None

def _poisson_over(mu, line):
    # P(X > line), for half-goal lines.
    k=math.floor(line)
    p=math.exp(-mu); cdf=p; term=p
    for i in range(1, max(1,k+1)):
        term *= mu/i; cdf += term
    return max(0.0,min(1.0,1.0-cdf))


def _poisson_score(mu_h, mu_a, max_goals=10):
    def probs(mu):
        p=[math.exp(-mu)]
        for i in range(1,max_goals+1): p.append(p[-1]*mu/i)
        s=sum(p); return [x/s for x in p]
    ph,pa=probs(mu_h),probs(mu_a)
    home=draw=away=btts=over15=over25=0.0
    for i,x in enumerate(ph):
        for j,y in enumerate(pa):
            p=x*y
            if i>j: home+=p
            elif i==j: draw+=p
            else: away+=p
            if i and j: btts+=p
            if i+j>=2: over15+=p
            if i+j>=3: over25+=p
    return {'home':home,'draw':draw,'away':away,'btts_yes':btts,'btts_no':1-btts,'over15':over15,'under35':1-_poisson_over(mu_h+mu_a,3.5),'over25':over25,'under25':1-over25}


def build_market_model(match, history):
    cutoff=str(match.get('kickoff_iso') or match.get('date') or '')[:10]
    rows=_before(history,cutoff)
    league=str(match.get('league') or '')
    league_rows=[r for r in rows if str(r.get('league') or '').casefold()==league.casefold()]
    league_fallback = len(league_rows) < 30
    if league_fallback: league_rows=rows
    home=match.get('home',{}).get('name',''); away=match.get('away',{}).get('name','')
    # Resolve both fixture names against one precomputed league-name index.
    # The former helper rebuilt this index repeatedly for every team/metric,
    # making chronological backtests needlessly expensive.
    if history_store:
        known={history_store.norm(n) for r in league_rows for n in (r.get('home_name'),r.get('away_name')) if n}
        def resolve(name):
            key=history_store.norm(name)
            if key in known: return key
            candidates=[k for k in known if k.startswith(key+' ') or key.startswith(k+' ')]
            return candidates[0] if len(candidates)==1 else key
        home_key,away_key=resolve(home),resolve(away)
    else:
        home_key,away_key=home.casefold().strip(),away.casefold().strip()
    # Team attack/defence rates are venue-specific where possible, shrunk toward league means.
    def goals(team, venue, for_key, against_key):
        gf=_team_values(league_rows,team,for_key,venue,10); ga=_team_values(league_rows,team,against_key,venue,10)
        return _mean(gf),_mean(ga),len(gf),len(ga)
    # Rows store home_score/away_score rather than *_home metrics for goals.
    def goal_vals(team, venue, k):
        gf=[]; ga=[]
        for r in league_rows:
            hn=history_store.norm(r.get('home_name') or '') if history_store else str(r.get('home_name') or '').casefold().strip(); an=history_store.norm(r.get('away_name') or '') if history_store else str(r.get('away_name') or '').casefold().strip()
            if hn==k and venue=='H': gf.append(float(r['home_score'])); ga.append(float(r['away_score']))
            elif an==k and venue=='A': gf.append(float(r['away_score'])); ga.append(float(r['home_score']))
            if len(gf)>=10: break
        return gf,ga
    hg,hga=goal_vals(home,'H',home_key); ag,aga=goal_vals(away,'A',away_key)
    lg_h=_mean([float(r['home_score']) for r in league_rows]); lg_a=_mean([float(r['away_score']) for r in league_rows])
    lg_h=lg_h if lg_h and lg_h>0 else 1.45; lg_a=lg_a if lg_a and lg_a>0 else 1.15
    # Shrink small team samples to league scoring baselines.
    def shrink(vals, base): return (sum(vals)+base*5)/(len(vals)+5)
    mu_h=max(.15, shrink(hg,lg_h) * shrink(aga,lg_h)/lg_h * 1.03)
    mu_a=max(.15, shrink(ag,lg_a) * shrink(hga,lg_a)/lg_a)
    probs=_poisson_score(mu_h,mu_a)
    markets=[]
    def add(market,selection,p,note,source='historical model'):
        if p is not None: markets.append({'market':market,'selection':selection,'probability':round(p,3),'probability_pct':round(p*100,1),'note':note,'source':source})
    add('Total goals','Over 1.5',probs['over15'],f'Expected goals {mu_h+mu_a:.2f}; Poisson goal model')
    add('Total goals','Over 2.5',probs['over25'],f'Expected goals {mu_h+mu_a:.2f}; Poisson goal model')
    add('Total goals','Under 2.5',probs['under25'],f'Expected goals {mu_h+mu_a:.2f}; Poisson goal model')
    add('BTTS','Yes',probs['btts_yes'],'Joint home/away goal probabilities')
    add('BTTS','No',probs['btts_no'],'Joint home/away goal probabilities')
    add('Match result',f'{home} win',probs['home'],'Poisson score matrix')
    add('Match result','Draw',probs['draw'],'Poisson score matrix')
    add('Match result',f'{away} win',probs['away'],'Poisson score matrix')

    # Independent corners model, only when both teams have usable historical samples.
    ch=_team_values(league_rows,home,'corners','H',10,home_key); ca=_team_values(league_rows,away,'corners','A',10,away_key)
    ch_against=[]; ca_against=[]
    for r in league_rows:
        hn=history_store.norm(r.get('home_name') or '') if history_store else str(r.get('home_name') or '').casefold().strip(); an=history_store.norm(r.get('away_name') or '') if history_store else str(r.get('away_name') or '').casefold().strip()
        if hn==home_key and _f(r.get('corners_away')) is not None: ch_against.append(float(r['corners_away']))
        if an==away_key and _f(r.get('corners_home')) is not None: ca_against.append(float(r['corners_home']))
    # Expected home/away corners blend own-for and opponent-conceded rates.
    if len(ch)>=4 and len(ca_against)>=4 and len(ca)>=4 and len(ch_against)>=4:
        mu_ch=(_mean(ch)+_mean(ca_against))/2; mu_ca=(_mean(ca)+_mean(ch_against))/2; mu_c=mu_ch+mu_ca
        add('Total corners','Over 7.5',_poisson_over(mu_c,7.5),f'Expected {mu_c:.1f}; H/A corner history n={min(len(ch),len(ca),len(ch_against),len(ca_against))}')
        add('Total corners','Over 8.5',_poisson_over(mu_c,8.5),f'Expected {mu_c:.1f}; venue-specific corner rates')
        add('Total corners','Over 9.5',_poisson_over(mu_c,9.5),f'Expected {mu_c:.1f}; venue-specific corner rates')
        add('Total corners','Under 10.5',1-_poisson_over(mu_c,10.5),f'Expected {mu_c:.1f}; venue-specific corner rates')
    else: mu_c=None

    yh=_team_values(league_rows,home,'yellow_cards','H',10,home_key); ya=_team_values(league_rows,away,'yellow_cards','A',10,away_key)
    rh=_team_values(league_rows,home,'red_cards','H',10,home_key); ra=_team_values(league_rows,away,'red_cards','A',10,away_key)
    if len(yh)>=4 and len(ya)>=4:
        mu_cards=_mean(yh)+_mean(ya)+(_mean(rh or [0])+_mean(ra or [0]))
        for line in (2.5,3.5,4.5,5.5):
            add('Total cards',f'Over {line}',_poisson_over(mu_cards,line),f'Expected {mu_cards:.2f}; team venue card history H n={len(yh)}, A n={len(ya)}')
        add('Total cards','Under 4.5',1-_poisson_over(mu_cards,4.5),f'Expected {mu_cards:.2f}; team venue card history')
    else: mu_cards=None
    # best scoreline from independent score matrix
    best=(0,0,-1)
    for i in range(6):
        for j in range(6):
            p=(math.exp(-mu_h)*mu_h**i/math.factorial(i))*(math.exp(-mu_a)*mu_a**j/math.factorial(j))
            if p>best[2]: best=(i,j,p)
    return {'expected_home_goals':round(mu_h,2),'expected_away_goals':round(mu_a,2),'expected_total_goals':round(mu_h+mu_a,2),
      'expected_corners':round(mu_c,2) if mu_c is not None else None,'expected_cards':round(mu_cards,2) if mu_cards is not None else None,
      'scoreline':f'{best[0]}-{best[1]}','markets':markets,'data_coverage':{'league_matches':len(league_rows),'league_fallback':league_fallback,'corners_available':mu_c is not None,'cards_available':mu_cards is not None,'corners_samples':{'home_for':len(ch),'away_for':len(ca)},'cards_samples':{'home':len(yh),'away':len(ya)}}}


def build_bet_builders(model):
    markets=model.get('markets') or []
    full=[]; safe=[]
    # Keep best-supported selection per market; avoid opposing selections in one builder.
    for market in ('Match result','Total goals','BTTS','Total corners','Total cards'):
        candidates=[x for x in markets if x['market']==market]
        if not candidates: continue
        best=max(candidates,key=lambda x:x['probability'])
        if best['probability']>=.55: full.append({**best})
        if best['probability']>=.67: safe.append({**best})
    return {'full':full,'safer':safe}
