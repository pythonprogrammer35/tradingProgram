import pandas as pd
import yfinance as yf
from FSM import TickerState
from FSMlogic import FSMFull

def compute_atr_series(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev_close = df["Close"].shift(1)
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - prev_close).abs(),
        (df["Low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

def format_timestamp(ts, tz: str = "America/New_York") -> str:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.tz_convert(tz).strftime("%Y-%m-%d %H:%M %Z")

def run_backtest(ticker: str, period: str = "2y", interval: str = "1d", starting_cash: float = 1000.0) -> tuple[float, float]:
    # 1. Download historical OHLCV data
    df = yf.download(ticker, period=period, interval=interval, auto_adjust=True, progress=False)
    print("hey")
    print(df)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df["ATR"] = compute_atr_series(df, period=14)
    df = df.dropna().reset_index()

    # 2. Run your exact FSM bar-by-bar using an in-memory state object
    fsm = FSMFull()
    state = TickerState(ticker=ticker)
    cash = starting_cash
    shares = 0.0
    trades = []
    prev_date = None

    for i in range(len(df) - 1):
        bar = df.iloc[i]
        next_bar = df.iloc[i + 1]  # Execute on next bar's Open to avoid lookahead bias
        price = float(bar["Close"])
        atr = float(bar["ATR"])

        action, state = fsm.step(state, price, atr)
        

        # Use "America/Los_Angeles" if you prefer PST/PDT instead of market time ("America/New_York")
        trade_time = format_timestamp(next_bar.iloc[0], tz="America/Los_Angeles")

        print("time")
        print(trade_time)
        date,time,timezone = trade_time.split(" ")
        if prev_date is not None and date != prev_date:
            state = TickerState(ticker=ticker)
        prev_date = date

        if action == "BUY" and shares == 0:
            fill_price = float(next_bar["Open"]) * 1.0005  # 0.05% slippage buffer
            shares = cash / fill_price
            cash = 0.0
            trades.append(("BUY", trade_time, round(fill_price, 2), round(atr, 4)))
        elif(time == "12:45" and shares > 0):
             
             fill_price = float(next_bar["Open"]) * 0.9995
             cash = shares * fill_price
             shares = 0.0
             trades.append(("SELL", trade_time, round(fill_price, 2), round(cash, 2), round(atr, 4)))
             state = TickerState(ticker=ticker)
        elif(action == "SELL" and shares > 0):
            fill_price = float(next_bar["Open"]) * 0.9995
            cash = shares * fill_price
            shares = 0.0
            trades.append(("SELL", trade_time, round(fill_price, 2), round(cash, 2), round(atr, 4)))

    final_equity = cash + (shares * float(df.iloc[-1]["Close"]))
    profit = final_equity - starting_cash
    roi_pct = (profit / starting_cash) * 100

    print(f"=== {ticker} ({period}, {interval}) ===")
    print(f"Final Equity: ${final_equity:,.2f} (Net: ${profit:+,.2f} / {roi_pct:+.2f}%) | Total Signals: {len(trades)}")
    for t in trades:  # Show last 6 fills
        print(" ", t)
    print()

    return starting_cash, final_equity

if __name__ == "__main__":
    watchlist = ["NVDA"]
    total_starting_cash = 0.0
    total_final_equity = 0.0

    for sym in watchlist:
        start_cash, end_equity = run_backtest(sym, period="5d", interval="15m", starting_cash=40.0)
        total_starting_cash += start_cash
        total_final_equity += end_equity

    total_profit = total_final_equity - total_starting_cash
    total_roi_pct = (total_profit / total_starting_cash) * 100

    print("==========================================")
    print("PORTFOLIO SUMMARY ACROSS ALL STOCKS")
    print(f"Total Starting Capital: ${total_starting_cash:,.2f}")
    print(f"Total Ending Equity:    ${total_final_equity:,.2f}")
    print(f"Total Money Made:       ${total_profit:+,.2f} ({total_roi_pct:+.2f}%)")
    print("==========================================")
