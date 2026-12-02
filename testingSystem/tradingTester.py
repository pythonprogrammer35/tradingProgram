"""Minimal backtester for FSMDip. Pure Python (no pandas/numpy needed).

Usage:
    python backtest.py                      # synthetic demo data
    python backtest.py prices.csv           # CSV with columns: date,high,low,close
                                            # (if only 'close' exists, ATR uses close-to-close moves)

Assumptions (all simplifications -- see notes in the README text):
  * Trades fill at the bar's close. Real overnight gaps can fill worse than that.
  * All-in / all-out, long only, one position at a time.
  * Fee charged per side in basis points.
"""
from __future__ import annotations

import csv
import math
import random
import sys
from typing import List, Tuple

from FSMlogic import FSMFull

Bar = Tuple[float, float, float]  # high, low, close


def load_csv(path: str) -> List[Bar]:
    bars: List[Bar] = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            r = {k.strip().lower(): v for k, v in row.items()}
            c = float(r["close"])
            h = float(r.get("high") or c)
            l = float(r.get("low") or c)
            bars.append((h, l, c))
    return bars


def synthetic(n: int = 1500, seed: int = 7) -> List[Bar]:
    """Random walk with drifting regimes (up / down / chop) so there are dips and runs."""
    rng = random.Random(seed)
    price, bars = 100.0, []
    drift, vol, left = 0.0004, 0.012, 0
    for _ in range(n):
        if left <= 0:
            drift = rng.choice([0.0012, 0.0004, 0.0, -0.001])
            vol = rng.choice([0.008, 0.012, 0.018])
            left = rng.randint(40, 160)
        left -= 1
        ret = rng.gauss(drift, vol)
        new = price * math.exp(ret)
        hi = max(price, new) * (1 + abs(rng.gauss(0, vol / 3)))
        lo = min(price, new) * (1 - abs(rng.gauss(0, vol / 3)))
        bars.append((hi, lo, new))
        price = new
    return bars


def wilder_atr(bars: List[Bar], period: int = 14) -> List[float]:
    atrs, prev_close, atr = [], None, None
    trs: List[float] = []
    for h, l, c in bars:
        tr = (h - l) if prev_close is None else max(h - l, abs(h - prev_close), abs(l - prev_close))
        if prev_close is not None and h == l:  # close-only data: fall back to close-to-close
            tr = abs(c - prev_close)
        prev_close = c
        if atr is None:
            trs.append(tr)
            if len(trs) == period:
                atr = sum(trs) / period
            atrs.append(atr if atr is not None else 0.0)
        else:
            atr = (atr * (period - 1) + tr) / period
            atrs.append(atr)
    return atrs


def run(bars: List[Bar], fsm: FSMFull, fee_bps: float = 5.0, start_cash: float = 10_000.0):
    atrs = wilder_atr(bars)
    s = fsm.new_state()
    cash, shares = start_cash, 0.0
    fee = fee_bps / 10_000.0
    trades, equity, in_mkt = [], [], 0
    entry_px = 0.0

    for (h, l, c), atr in zip(bars, atrs):
        action, s = fsm.step(s, c, atr)
        if action == "BUY" and shares == 0:
            shares = cash * (1 - fee) / c
            cash, entry_px = 0.0, c
        elif action == "SELL" and shares > 0:
            cash = shares * c * (1 - fee)
            trades.append((entry_px, c, c / entry_px - 1, s.last_reason))
            shares = 0.0
        equity.append(cash + shares * c)
        in_mkt += shares > 0

    peak, mdd = equity[0], 0.0
    for e in equity:
        peak = max(peak, e)
        mdd = max(mdd, 1 - e / peak)
    return {
        "trades": trades,
        "final": equity[-1],
        "ret": equity[-1] / start_cash - 1,
        "mdd": mdd,
        "time_in_market": in_mkt / len(bars),
        "open_position": shares > 0,
    }


def main():
    bars = load_csv(sys.argv[1]) if len(sys.argv) > 1 else synthetic()
    fsm = FSMFull()
    r = run(bars, fsm)
    bh = bars[-1][2] / bars[0][2] - 1

    # buy-and-hold max drawdown for comparison
    peak, bh_mdd = bars[0][2], 0.0
    for _, _, c in bars:
        peak = max(peak, c)
        bh_mdd = max(bh_mdd, 1 - c / peak)

    wins = [t for t in r["trades"] if t[2] > 0]
    print(f"bars:            {len(bars)}")
    print(f"closed trades:   {len(r['trades'])}  (win rate {len(wins)/max(1,len(r['trades'])):.0%})"
          f"{'  [+1 open]' if r['open_position'] else ''}")
    print(f"strategy return: {r['ret']:+.1%}   max drawdown {r['mdd']:.1%}")
    print(f"buy & hold:      {bh:+.1%}   max drawdown {bh_mdd:.1%}")
    print(f"time in market:  {r['time_in_market']:.0%}")
    by_reason = {}
    for t in r["trades"]:
        by_reason.setdefault(t[3], []).append(t[2])
    for k, v in by_reason.items():
        print(f"  exits via {k}: {len(v)}, avg {sum(v)/len(v):+.2%}")


if __name__ == "__main__":
    main()
