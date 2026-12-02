import sqlite3
from dataclasses import dataclass, asdict
from typing import Optional

@dataclass
#This will store information about the ticker and what do do
class TickerState:
    ticker: str
    state: str = "WATCHING_INITIAL"
    reference_price: Optional[float] = None
    entry_price: Optional[float] = None
    highest_high: Optional[float] = None
    stop_price: Optional[float] = None
    last_sell_price: Optional[float] = None
    swing_peak: Optional[float] = None
    armed:int = 0
    lowest_low: Optional[float] = None
class StateDatabase:
    def __init__(self, db_path: str = "trading_state.db"):
        self.connect = sqlite3.connect(db_path)
        self.connect.row_factory = sqlite3.Row
        self.connect.execute("PRAGMA journal_mode=WAL;")
        self.create_table()
    def create_table(self):
        self.connect.execute("""
            CREATE TABLE IF NOT EXISTS ticker_states (
                ticker TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                reference_price REAL,
                entry_price REAL,
                highest_high REAL,
                stop_price REAL,
                last_sell_price REAL,
                swing_peak REAL,
                armed INTEGER NOT NULL DEFAULT 0,
                lowest_low REAL
            )
        """)
        self.connect.commit()
    def load_state(self, ticker: str) -> TickerState:
        row = self.connect.execute(
            "SELECT * FROM ticker_states WHERE ticker = ?", (ticker,)
        ).fetchone()
        if row:
            return TickerState(**dict(row))
        # Initialize fresh state if ticker is new
        new_state = TickerState(ticker=ticker)
        self.save_state(new_state)
        return new_state

    def save_state(self, s: TickerState):
        data = asdict(s)
        columns = ", ".join(data.keys())
        placeholders = ", ".join(["?"] * len(data))
        updates = ", ".join([f"{col}=excluded.{col}" for col in data.keys() if col != "ticker"])
        
        sql = f"""
            INSERT INTO ticker_states ({columns}) VALUES ({placeholders})
            ON CONFLICT(ticker) DO UPDATE SET {updates}
        """
        self.connect.execute(sql, tuple(data.values()))
        self.connect.commit()
