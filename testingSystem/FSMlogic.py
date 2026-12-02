"""Dip-buy / trailing-stop-sell state machine, sized in ATR units.

States
------
WATCHING     Not holding. Tracks a rolling high. When price falls
             `dip_atr` ATRs below it, arm the entry.
ARMED        Dip detected. Tracks the lowest low. Buys once price bounces
             `bounce_atr` ATRs off that low (and volatility is sufficient).
             Gives up after `armed_timeout_bars`.
IN_POSITION  Holding. Hard stop below entry; once price has run
             `trail_activate_atr` ATRs above entry, a trailing stop follows
             the highest high. The stop only ratchets up. Exits are NEVER
             gated on volatility.
COOLDOWN     Just sold. Waits `cooldown_bars` before watching again.

step() returns ("BUY" | "SELL" | "HOLD", state). The reason for the last
action is in state.last_reason. Call it once per bar (use daily or hourly
bars, not ticks) with the latest close and the current ATR in price units.
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Optional, Tuple

log = logging.getLogger("fsm")


@dataclass
class TickerState:
    state: str = "WATCHING"
    recent: Deque[float] = field(default_factory=lambda: deque(maxlen=20))
    bars_in_state: int = 0
    # entry arming
    lowest_low: Optional[float] = None
    # position
    entry_price: float = 0.0
    highest_high: float = 0.0
    stop_price: float = 0.0
    trail_active: bool = False
    # bookkeeping
    last_sell_price: Optional[float] = None
    last_reason: str = ""


class FSMFull:
    def __init__(
        self,
        lookback_bars: int = 20,          # window for the rolling high
        dip_atr: float = 2.0,             # ATRs below rolling high to arm a buy
        bounce_atr: float = 0.5,          # ATRs off the low to confirm the buy
        armed_timeout_bars: int = 15,     # give up waiting for a bounce
        hard_stop_atr: float = 2.5,       # initial stop below entry
        trail_activate_atr: float = 2.0,  # profit (in ATRs) needed to start trailing
        trail_offset_atr: float = 1.5,    # trail distance below highest high
        min_atr_pct: float = 0.5,         # ATR as % of price needed to ENTER
        cooldown_bars: int = 3,
    ):
        self.lookback_bars = lookback_bars
        self.dip_atr = dip_atr
        self.bounce_atr = bounce_atr
        self.armed_timeout_bars = armed_timeout_bars
        self.hard_stop_atr = hard_stop_atr
        self.trail_activate_atr = trail_activate_atr
        self.trail_offset_atr = trail_offset_atr
        self.min_atr_pct = min_atr_pct
        self.cooldown_bars = cooldown_bars

    # ---------------------------------------------------------------- helpers
    def new_state(self) -> TickerState:
        """One state object per ticker (nothing is shared between tickers)."""
        return TickerState(recent=deque(maxlen=self.lookback_bars))

    def _enough_volatility(self, price: float, atr: float) -> bool:
        # ATR% = ATR / price * 100, compared against a percent threshold.
        return price > 0 and (atr / price) * 100.0 >= self.min_atr_pct

    def _set(self, s: TickerState, new_state: str) -> None:
        log.info("state %s -> %s", s.state, new_state)
        s.state = new_state
        s.bars_in_state = 0

    # ------------------------------------------------------------------- step
    def step(self, s: TickerState, price: float, atr: float) -> Tuple[str, TickerState]:
        if price <= 0 or atr <= 0:
            return "HOLD", s  # bad data: do nothing (but see note below)

        s.bars_in_state += 1

        if s.state == "IN_POSITION":
            return self._manage_position(s, price, atr)

        # Not holding: keep the rolling high window up to date.
        s.recent.append(price)

        if s.state == "COOLDOWN":
            if s.bars_in_state >= self.cooldown_bars:
                self._set(s, "WATCHING")
            return "HOLD", s

        if s.state == "WATCHING":
            if len(s.recent) < self.lookback_bars:
                return "HOLD", s  # still warming up
            rolling_high = max(s.recent)
            if price <= rolling_high - self.dip_atr * atr:
                s.lowest_low = price
                self._set(s, "ARMED")
                log.info("dip armed: price %.2f, rolling high %.2f", price, rolling_high)
            return "HOLD", s

        if s.state == "ARMED":
            s.lowest_low = min(s.lowest_low, price)
            if (
                self._enough_volatility(price, atr)
                and price >= s.lowest_low + self.bounce_atr * atr
            ):
                return self._enter_long(s, price, atr), s
            if s.bars_in_state >= self.armed_timeout_bars:
                s.last_reason = "armed timeout"
                self._set(s, "WATCHING")
            return "HOLD", s

        return "HOLD", s

    # --------------------------------------------------------------- internals
    def _enter_long(self, s: TickerState, price: float, atr: float) -> str:
        s.entry_price = price
        s.highest_high = price
        s.stop_price = price - self.hard_stop_atr * atr
        s.trail_active = False
        s.lowest_low = None
        s.last_reason = f"bounce off low, stop {s.stop_price:.2f}"
        self._set(s, "IN_POSITION")
        return "BUY"

    def _manage_position(self, s: TickerState, price: float, atr: float):
        s.highest_high = max(s.highest_high, price)

        # Start trailing once the run is big enough (in ATRs).
        if not s.trail_active and s.highest_high >= s.entry_price + self.trail_activate_atr * atr:
            s.trail_active = True
            log.info("trail activated at high %.2f", s.highest_high)

        # Stop only ever ratchets upward.
        if s.trail_active:
            s.stop_price = max(s.stop_price, s.highest_high - self.trail_offset_atr * atr)

        # Exit check. Deliberately NOT gated on volatility.
        if price <= s.stop_price:
            s.last_reason = "trailing stop" if s.trail_active else "hard stop"
            s.last_sell_price = price
            s.recent.clear()  # fresh rolling-high window after the exit
            s.recent.append(price)
            self._set(s, "COOLDOWN")
            return "SELL", s

        return "HOLD", s
