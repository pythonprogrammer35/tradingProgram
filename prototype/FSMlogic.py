from typing import Tuple
from FSM import TickerState

class FSMFull:
    def __init__(self,
        init_breakout_atr: float = 0.5,
        hard_stop_atr: float = 0.5,
        trail_activate_atr: float = 2.25,
        trail_offset_atr: float = 0.75,
        pullback_arm_atr: float = 1.25,
        bounce_confirm_atr: float = 0.4,
        rentry_breakout_atr: float = 0.5,
        min_atr_pct: float = 0.25,        
                 ):
        self.init_breakout_atr = init_breakout_atr
        self.hard_stop_atr = hard_stop_atr
        self.trail_activate_atr = trail_activate_atr
        self.trail_offset_atr = trail_offset_atr
        self.pullback_arm_atr = pullback_arm_atr
        self.bounce_confirm_atr = bounce_confirm_atr
        self.rentry_breakout_atr = rentry_breakout_atr
        self.min_atr_pct = min_atr_pct
    def _has_enough_volatility(self, price: float, atr: float) -> bool:
        return price > 0 and atr >= self.min_atr_pct
    def step(self, s: TickerState, price: float, atr: float):
        if(s.state == "WATCHING_INITIAL"):
            if(s.reference_price == None):
                s.reference_price = price
                return "HOLD", s

            if self._has_enough_volatility(price, atr) and price >= s.reference_price + (self.init_breakout_atr * atr):
                return self.enter_long(s, price, atr), s

            return "HOLD", s
        elif(s.state == "IN_POSITION"):

            s.highest_high = max(s.highest_high, price)

            if(self._has_enough_volatility(price, atr) and s.highest_high >= s.entry_price + (self.trail_activate_atr * atr)):
                new_trail = s.highest_high - (self.trail_offset_atr * atr)
                s.stop_price = max(s.stop_price, new_trail)


            if self._has_enough_volatility(price, atr) and price <= s.stop_price:
                s.last_sell_price = price
                s.swing_peak = s.highest_high
                s.armed = 0
                s.lowest_low = None
                s.state = "COOLDOWN_REENTRY"
                return "SELL", s
            return "HOLD", s
        elif (s.state == "COOLDOWN_REENTRY"):
            if s.swing_peak is not None and price >= s.swing_peak + (self.rentry_breakout_atr * atr):
                return self.enter_long(s, price, atr), s
            

            if(s.armed == 1):
                s.lowest_low = price if s.lowest_low is None else min(price, s.lowest_low)
                if(price >= s.lowest_low + (atr * self.bounce_confirm_atr)):
                    return self.enter_long(s,price,atr), s
            
            if(s.armed == 0 and price <= (s.last_sell_price - (self.pullback_arm_atr * atr))):
                s.armed = 1
                s.lowest_low = price
                return "HOLD", s
            return "HOLD", s

    def enter_long(self, s:TickerState, price: float, atr: float):
        s.state = "IN_POSITION"
        s.entry_price = price
        s.highest_high = price
        s.stop_price = price - (self.hard_stop_atr * atr)
        s.armed = 0
        s.lowest_low = None
        return "BUY"
