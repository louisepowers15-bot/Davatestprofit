#!/usr/bin/env python3
"""
Settle football 1X2 tips against results and rebuild leaderboard.json.

Level £1 stake per tip:
  correct pick -> return = decimal odds (profit = odds - 1)
  wrong        -> return = 0 (loss = 1)

Idempotent: writes settled-YYYY-MM-DD.json, then rebuilds leaderboard from ALL settled-*.json.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

try:
    import history_store
except ImportError:
    history_store = None

ROOT = Path(__file__).resolve().parent
BOTS = ["MatchMind", "GoalsGuru", "GoalsRun"]
# GoalsGuru value role starts here — ignore all earlier settled rows for that bot
GOALSGURU_FROM = date(2026, 12, 9)
LEADERBOARD_FROM = date(2026, 12, 9)  # reset: MatchMind era


def uk_today() -> date:
    """Use the site's UK calendar date, not the GitHub runner's UTC date."""
    return datetime.now(ZoneInfo("Europe/London")).date()


def parse_date(arg: str) -> date:
    if arg.lower() == "today":
        return uk_today()
    if arg.lower() == "yesterday":
        return uk_today() - timedelta(days=1)
    return datetime.strptime(arg, "%Y-%m-%d").date()


def norm(name: str) -> str:
    return " ".join(str(name or "").lower().replace(".", "").replace("fc", "").split())


def load_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def result_lookup(results: dict) -> dict:
    """Map match id and normalised name -> outcome."""
    by_id = {}
    by_name = {}
    for m in results.get("matches") or []:
        by_id[str(m.get("id") or "")] = m
        by_name[norm(m.get("name") or "")] = m
        # also home vs away key
        h = norm((m.get("home") or {}).get("name") or "")
        a = norm((m.get("away") or {}).get("name") or "")
        if h and a:
            by_name[f"{h} vs {a}"] = m
            by_name[f"{h} v {a}"] = m
    return {"by_id": by_id, "by_name": by_name}


def find_result(match: dict, idx: dict):
    mid = str(match.get("id") or "")
    if mid and mid in idx["by_id"]:
        return idx["by_id"][mid]
    name = norm(match.get("name") or "")
    if name in idx["by_name"]:
        return idx["by_name"][name]
    h = norm((match.get("home") or {}).get("name") or "")
    a = norm((match.get("away") or {}).get("name") or "")
    for key in (f"{h} vs {a}", f"{h} v {a}"):
        if key in idx["by_name"]:
            return idx["by_name"][key]
    return None


def settle_day(d: date) -> dict | None:
    tips = load_json(ROOT / f"tips-{d.isoformat()}.json")
    if tips and (tips.get("weekly_provisional") or (tips.get("meta") or {}).get("weekly_provisional") or (tips.get("meta") or {}).get("source") == "weekly"):
        print(f"SKIP settle {d}: weekly provisional — leaderboard only uses day-of tips")
        return None
    results = load_json(ROOT / f"results-{d.isoformat()}.json")
    if not tips or not results:
        print(f"Missing tips or results for {d}")
        return None
    if not results.get("match_count"):
        print(f"No finished matches in results for {d}")
        return None

    idx = result_lookup(results)
    settled_tips = []
    bot_day = {b: {"tips": 0, "wins": 0, "stake": 0.0, "returns": 0.0, "odds_sum": 0.0} for b in BOTS}
    hot_day = {"tips": 0, "wins": 0, "stake": 0.0, "returns": 0.0}
    hot_names = set()
    for hp in (tips.get("hot_picks") or []):
        if isinstance(hp, dict) and hp.get("match"):
            hot_names.add(hp["match"])
        elif isinstance(hp, str):
            hot_names.add(hp)

    for lg in tips.get("leagues") or []:
        for match in lg.get("matches") or []:
            res = find_result(match, idx)
            if not res:
                continue
            outcome = res.get("outcome")  # home|draw|away
            if outcome not in ("home", "draw", "away"):
                continue

            # FT goals for GoalsGuru Over 2.5 settlement
            try:
                hs = int(res.get("home_score") if res.get("home_score") is not None else str(res.get("ft") or "0-0").split("-")[0])
                ags = int(res.get("away_score") if res.get("away_score") is not None else str(res.get("ft") or "0-0").split("-")[1])
                total_goals = hs + ags
            except Exception:
                total_goals = None

            # per-bot tips
            for t in match.get("tips") or []:
                bot = t.get("bot")
                if bot not in bot_day and bot != "GoalsRun":
                    continue
                pick = t.get("pick")
                kind = t.get("kind") or ""
                pick_label = (t.get("pick_label") or "")

                # GoalsRun — settle on total goals (Over/Under 2.5)
                if bot == "GoalsRun" or kind == "goals":
                    total_g = hs + ags
                    pl = str(pick or pick_label).lower()
                    if "over" in pl:
                        win = total_g >= 3
                    elif "under" in pl:
                        win = total_g <= 2
                    else:
                        continue
                    try:
                        odds = float(t.get("odds") or 1.85)
                    except (TypeError, ValueError):
                        odds = 1.85
                    odds = max(1.01, odds)
                    ret = odds if win else 0.0
                    bot_day.setdefault("GoalsRun", {"tips": 0, "wins": 0, "stake": 0.0, "returns": 0.0, "odds_sum": 0.0})
                    # actually bot_day structure may differ - append to settled only
                    if "GoalsRun" in bot_day:
                        bot_day["GoalsRun"]["tips"] += 1
                        bot_day["GoalsRun"]["stake"] += 1.0
                        bot_day["GoalsRun"]["returns"] += ret
                        bot_day["GoalsRun"]["odds_sum"] += odds
                        if win:
                            bot_day["GoalsRun"]["wins"] += 1
                    settled_tips.append({
                        "bot": "GoalsRun",
                        "match": match.get("name") or "",
                        "league": lg.get("name") or "",
                        "pick": pick,
                        "pick_label": t.get("pick_label") or pick,
                        "odds": round(odds, 3),
                        "conf": t.get("conf"),
                        "outcome": outcome,
                        "ft": res.get("ft") or f"{hs}-{ags}",
                        "won": win,
                        "return": round(ret, 3),
                        "kind": "goals",
                        "total_goals": total_g,
                    })
                    continue

                if bot == "GoalsGuru":
                    # Value 1X2 only (long draws / underdogs). Skip legacy goals lines.
                    if kind == "goals" or str(pick).startswith("over") or str(pick).startswith("under"):
                        continue
                    if pick not in ("home", "draw", "away"):
                        continue
                    try:
                        odds = float(t.get("odds") or (match.get("odds") or {}).get(pick) or 0)
                    except (TypeError, ValueError):
                        odds = 0.0
                    if odds < 1.01:
                        try:
                            odds = float((match.get("odds") or {}).get(pick) or 3.5)
                        except (TypeError, ValueError):
                            odds = 3.5
                    odds = max(1.01, odds)
                    win = pick == outcome
                    ret = odds if win else 0.0
                    bot_day[bot]["tips"] += 1
                    bot_day[bot]["stake"] += 1.0
                    bot_day[bot]["returns"] += ret
                    bot_day[bot]["odds_sum"] += odds
                    if win:
                        bot_day[bot]["wins"] += 1
                    settled_tips.append({
                        "bot": bot,
                        "match": match.get("name"),
                        "league": lg.get("name"),
                        "pick": pick,
                        "pick_label": t.get("pick_label") or pick,
                        "odds": odds,
                        "conf": t.get("conf"),
                        "outcome": outcome,
                        "ft": res.get("ft"),
                        "won": win,
                        "return": round(ret, 4),
                        "kind": "value",
                    })
                    continue

                                # 1X2 bots only
                try:
                    odds = float(t.get("odds") or (match.get("odds") or {}).get(pick) or 2.5)
                except (TypeError, ValueError):
                    odds = 2.5
                odds = max(1.01, odds)
                if pick not in ("home", "draw", "away"):
                    continue
                win = pick == outcome
                ret = odds if win else 0.0
                bot_day[bot]["tips"] += 1
                bot_day[bot]["stake"] += 1.0
                bot_day[bot]["returns"] += ret
                bot_day[bot]["odds_sum"] += odds
                if win:
                    bot_day[bot]["wins"] += 1
                settled_tips.append({
                    "bot": bot,
                    "match": match.get("name"),
                    "league": lg.get("name"),
                    "pick": pick,
                    "pick_label": t.get("pick_label"),
                    "odds": odds,
                    "conf": t.get("conf"),
                    "outcome": outcome,
                    "ft": res.get("ft"),
                    "won": win,
                    "return": round(ret, 4),
                    "kind": "1x2",
                })

            # Hot pick of the day (MatchMind's top selection) — also store tip row for history
            cons = match.get("consensus") or {}
            mname = match.get("name") or ""
            if mname in hot_names and cons.get("pick") in ("home", "draw", "away"):
                pick = cons["pick"]
                try:
                    odds = float(cons.get("odds") or (match.get("odds") or {}).get(pick) or 2.5)
                except (TypeError, ValueError):
                    odds = 2.5
                odds = max(1.01, odds)
                win = pick == outcome
                ret = odds if win else 0.0
                hot_day["tips"] += 1
                hot_day["stake"] += 1.0
                hot_day["returns"] += ret
                if win:
                    hot_day["wins"] += 1
                settled_tips.append({
                    "bot": "HotPick",
                    "match": mname,
                    "league": lg.get("name") or "",
                    "pick": pick,
                    "pick_label": cons.get("pick_label") or pick,
                    "odds": round(odds, 3),
                    "conf": cons.get("avg_conf") or cons.get("conf"),
                    "outcome": outcome,
                    "ft": res.get("ft") or "",
                    "won": win,
                    "return": round(ret, 3),
                    "kind": "hot_pick",
                })

    payload = {
        "date": d.isoformat(),
        "settled_at": datetime.now(timezone.utc).isoformat(),
        "tips": settled_tips,
        "bots": bot_day,
        "hot_pick": hot_day,
        "n_settled": len(settled_tips),
    }
    out = ROOT / f"settled-{d.isoformat()}.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Settled {d}: {len(settled_tips)} tip rows, hot_pick tips={hot_day['tips']}")
    return payload


def update_history():
    if not history_store:
        return
    try:
        history_store.rebuild_from_results()
    except Exception as e:
        print(f"history update failed: {e}")



def build_performance_summary(report_date: date) -> dict:
    """Aggregate settled tip records without altering any historical source files."""
    by_day = {}
    candidates = list(ROOT.glob("settled-*.json")) + list((ROOT / "history" / "archive").glob("settled-*.json"))
    # Prefer the live root copy if a date exists in both places.
    for path in candidates:
        payload = load_json(path) or {}
        day = str(payload.get("date") or path.stem.replace("settled-", ""))
        if day not in by_day or path.parent == ROOT:
            by_day[day] = payload

    start = report_date - timedelta(days=29)
    periods = {"all_time": [], "last_30_days": []}
    for day_text, payload in by_day.items():
        try:
            day = date.fromisoformat(day_text)
        except ValueError:
            continue
        if day > report_date:
            continue
        rows = payload.get("tips") or []
        periods["all_time"].extend((day, row) for row in rows)
        if start <= day <= report_date:
            periods["last_30_days"].extend((day, row) for row in rows)

    def stats(items):
        n = wins = odds_n = 0
        stake = returns = odds_sum = 0.0
        for _, row in items:
            # Only rows explicitly settled with a boolean outcome are counted.
            if not isinstance(row.get("won"), bool):
                continue
            n += 1
            wins += int(row["won"])
            stake += 1.0
            try:
                ret = float(row.get("return") or 0.0)
            except (TypeError, ValueError):
                ret = 0.0
            returns += ret
            try:
                odds = float(row.get("odds") or 0.0)
                if odds >= 1.01:
                    odds_sum += odds
                    odds_n += 1
            except (TypeError, ValueError):
                pass
        pnl = returns - stake
        return {
            "tips": n, "wins": wins, "losses": n - wins,
            "win_pct": round(100 * wins / n, 1) if n else 0.0,
            "stake_units": round(stake, 2), "returns_units": round(returns, 2),
            "pnl_units": round(pnl, 2), "roi_pct": round(100 * pnl / stake, 1) if stake else 0.0,
            "avg_odds": round(odds_sum / odds_n, 2) if odds_n else None,
            "odds_coverage_pct": round(100 * odds_n / n, 1) if n else 0.0,
        }

    output = {"as_of": report_date.isoformat(), "stake_unit": 1.0, "periods": {}, "by_market": {}, "by_competition": {},
              "limitations": ["£1 level-stake accounting from stored settled rows.",
                              "Only odds saved with each settled pick are included; historical odds may be estimated by the source workflow.",
                              "Closing odds, bookmaker identity, calibrated probability scores and complete Bet Builder ticket outcomes are not yet captured."]}
    for period, items in periods.items():
        output["periods"][period] = stats(items)

    all_items = periods["all_time"]
    for field, key in (("by_market", "kind"), ("by_competition", "league")):
        groups = {}
        for item in all_items:
            row = item[1]
            label = str(row.get(key) or "Unknown")
            groups.setdefault(label, []).append(item)
        output[field] = {label: stats(items) for label, items in sorted(groups.items())}
    return output

def rebuild_leaderboard(report_date: date | None = None) -> dict:
    """Publish only the requested day's settled picks; preserve all raw history files."""
    target = report_date or (uk_today() - timedelta(days=1))
    empty = lambda: {
        "tips": 0, "wins": 0, "stake": 0.0, "returns": 0.0,
        "odds_sum": 0.0, "win_pct": 0.0, "roi": 0.0, "avg_odds": 0.0, "pnl": 0.0,
    }
    bots = {b: empty() for b in BOTS}
    hot_pick = empty()
    history = {b: [] for b in BOTS}
    history["HotPick"] = []
    path = ROOT / f"settled-{target.isoformat()}.json"
    data = load_json(path) or {}
    last = data.get("date") if data else None

    for b, st_b in (data.get("bots") or {}).items():
        if b not in bots or b == "GoalsGuru":
            continue
        for key in ("tips", "wins", "stake", "returns", "odds_sum"):
            bots[b][key] += float(st_b.get(key) or 0) if key in ("stake", "returns", "odds_sum") else int(st_b.get(key) or 0)

    c = data.get("hot_pick") or {}
    for key in ("tips", "wins", "stake", "returns"):
        hot_pick[key] += float(c.get(key) or 0) if key in ("stake", "returns") else int(c.get(key) or 0)

    for row in data.get("tips") or []:
        bot = row.get("bot") or ""
        if bot == "GoalsGuru":
            if row.get("kind") != "value":
                continue
        elif bot not in history:
            continue
        entry = {
            "date": data.get("date") or target.isoformat(),
            "match": row.get("match") or "",
            "league": row.get("league") or "",
            "pick": row.get("pick_label") or row.get("pick") or "",
            "odds": row.get("odds"),
            "conf": row.get("conf"),
            "outcome": row.get("outcome"),
            "ft": row.get("ft") or "",
            "won": bool(row.get("won")),
            "pnl": round(float(row.get("return") or 0) - 1.0, 2) if row.get("won") else -1.0,
        }
        history[bot].append(entry)
        if bot == "GoalsGuru":
            bots[bot]["tips"] += 1
            bots[bot]["stake"] += 1.0
            bots[bot]["returns"] += float(row.get("return") or 0)
            bots[bot]["odds_sum"] += float(row.get("odds") or 0)
            if row.get("won"):
                bots[bot]["wins"] += 1

    def finalise(st):
        tips = st["tips"]
        stake = st["stake"] or tips or 0
        st["win_pct"] = round(100.0 * st["wins"] / tips, 1) if tips else 0.0
        profit = st["returns"] - stake
        st["pnl"] = round(profit, 2)
        st["roi"] = round(100.0 * profit / stake, 1) if stake else 0.0
        st["avg_odds"] = round(st["odds_sum"] / tips, 2) if tips else 0.0
        return st

    for b in list(bots):
        bots[b] = finalise(bots[b])
    hot_pick = finalise(hot_pick)
    ranked = sorted(bots.items(), key=lambda x: (x[1]["roi"], x[1]["pnl"]), reverse=True)
    active = [item for item in ranked if item[1]["tips"] > 0]
    ranked_sr = sorted(active, key=lambda x: (x[1]["win_pct"], x[1]["tips"]), reverse=True)
    best_roi = active[0][0] if active else None
    best_sr = ranked_sr[0][0] if ranked_sr else None

    out = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "report_date": target.isoformat(),
        "window": "yesterday_only",
        "last_settled": last,
        "reset_from": target.isoformat(),
        "stake_unit": 1.0,
        "bots": bots,
        "hot_pick": hot_pick,
        "best_roi": best_roi,
        "best_strike": best_sr,
        "history": history,
        "performance": build_performance_summary(target),
        "note": f"Yesterday only ({target.isoformat()}) · settled picks · £1 level stakes",
    }
    (ROOT / "leaderboard.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Leaderboard updated for yesterday only: {target.isoformat()} (settled={len(data.get('tips') or [])})")
    for b, st in ranked:
        print(f"  {b}: tips={st['tips']} win%={st['win_pct']} ROI={st['roi']}%")
    return out



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="yesterday")
    ap.add_argument("--rebuild-only", action="store_true")
    ap.add_argument("--leaderboard-date", default="yesterday", help="date to show in the daily leaderboard")
    args = ap.parse_args()
    if not args.rebuild_only:
        settle_day(parse_date(args.date))
    update_history()
    rebuild_leaderboard(parse_date(args.leaderboard_date))


if __name__ == "__main__":
    main()
