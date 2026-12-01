from FSM import StateDatabase
from FSMlogic import FSMFull

db = StateDatabase("trading_state.db")
fsm = FSMFull()
watchlist = ["NVDA","META","SPY","QQQ"]

def run_tick(market_data: dict):
    for ticker in watchlist:
        #for testing
        if ticker in market_data:
            quote = market_data[ticker]
        else:
            continue
        state = db.load_state(ticker)

        action, next_state = fsm.step(state, quote["price"], quote["atr"])

        if(action == "BUY"):
            #change this section to webull buy call
            order_ok = True
            if order_ok:
                db.save_state(next_state)
                print(f"[BUY] {ticker} @ {quote['price']:.2f} | Hard Stop: {next_state.stop_price:.2f}")
        if(action == "SELL"):
            #change this section to webull sell call
            order_ok = True
            if order_ok:
                db.save_state(next_state)
                print(f"[SELL] {ticker} @ {quote['price']:.2f} | Swing Peak: {next_state.swing_peak:.2f}")

        else:
            db.save_state(next_state)

