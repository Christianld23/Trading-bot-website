import json
import os
import sqlite3
from datetime import datetime
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "icc_trades.db")
PAPER_TARGET = 300

# Dollar value per one full point move, per contract
CONTRACT_SPECS = {
    "MCG":  {"name": "Micro Gold",        "multiplier": 10.0},
    "MGC":  {"name": "Micro Gold",        "multiplier": 10.0},
    "MNQ":  {"name": "Micro Nasdaq-100",  "multiplier": 2.0},
    "SIL":  {"name": "Micro Silver",      "multiplier": 50.0},
    "MES":  {"name": "Micro S&P 500",     "multiplier": 5.0},
}


def _symbol_root(symbol: str) -> str:
    """Strip exchange prefix and contract month suffix, e.g. 'COMEX:MCG1!' -> 'MCG'."""
    s = symbol.upper()
    if ":" in s:
        s = s.split(":")[1]
    # Strip trailing digits and '!'
    import re
    s = re.sub(r"[\d!]+$", "", s)
    return s


def get_multiplier(symbol: str) -> float:
    return CONTRACT_SPECS.get(_symbol_root(symbol), {}).get("multiplier", 1.0)


# ─── Connection ────────────────────────────────────────────────────────────────

def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


# ─── Schema ────────────────────────────────────────────────────────────────────

def init_db() -> None:
    with _conn() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_number     INTEGER  NOT NULL,
                symbol           TEXT     NOT NULL,
                side             TEXT     NOT NULL,          -- 'long' | 'short'
                setup_type       TEXT     NOT NULL,          -- 'bullish_icc' | 'bearish_icc'
                entry_price      REAL     NOT NULL,
                stop_loss        REAL     NOT NULL,
                take_profit      REAL,
                key_level        REAL,
                exit_price       REAL,
                exit_reason      TEXT,                       -- 'tp_hit' | 'sl_hit' | 'manual'
                pnl_points       REAL,
                pnl_dollars      REAL,
                risk_points      REAL,
                risk_reward      REAL,
                entry_time       TEXT     NOT NULL,
                exit_time        TEXT,
                duration_minutes INTEGER,
                bars_held        INTEGER,
                notes            TEXT,
                quality          INTEGER  DEFAULT 3,         -- 1-5 star rating
                source           TEXT     DEFAULT 'auto',   -- 'auto' | 'manual'
                status           TEXT     DEFAULT 'open',   -- 'open' | 'closed'
                raw_payload      TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        _seed_settings(con)


def _seed_settings(con: sqlite3.Connection) -> None:
    defaults = {
        "mode":            "paper",
        "webhook_token":   "ICC_BOT_SECRET",
        "rr_ratio":        "2.0",
        "MCG_multiplier":  "10.0",
        "MNQ_multiplier":  "2.0",
        "SIL_multiplier":  "50.0",
    }
    for k, v in defaults.items():
        con.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))


# ─── Settings ──────────────────────────────────────────────────────────────────

def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    with _conn() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with _conn() as con:
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))


# ─── Trade helpers ─────────────────────────────────────────────────────────────

def _next_trade_number(con: sqlite3.Connection) -> int:
    row = con.execute("SELECT COALESCE(MAX(trade_number), 0) AS mx FROM trades").fetchone()
    return row["mx"] + 1


def _compute_pnl(side: str, entry: float, exit_p: float, sl: float, multiplier: float):
    pts = (exit_p - entry) if side == "long" else (entry - exit_p)
    dol = pts * multiplier
    risk = abs(entry - sl)
    rr = (pts / risk) if risk > 0 else 0.0
    return pts, dol, risk, rr


# ─── Write operations ──────────────────────────────────────────────────────────

def open_trade(payload: dict) -> int:
    """Insert an open trade from a TradingView entry alert."""
    symbol = _symbol_root(payload.get("symbol", "UNKNOWN"))
    side   = str(payload.get("side", "long")).lower()
    ep     = float(payload.get("entry", 0))
    sl     = float(payload.get("sl", 0))
    tp     = float(payload["tp"])   if payload.get("tp")        else None
    kl     = float(payload["key_level"]) if payload.get("key_level") else None
    setup  = payload.get("setup", f"{'bullish' if side == 'long' else 'bearish'}_icc")
    now    = datetime.utcnow().isoformat()
    risk   = abs(ep - sl)

    with _conn() as con:
        num = _next_trade_number(con)
        cur = con.execute("""
            INSERT INTO trades
                (trade_number, symbol, side, setup_type, entry_price, stop_loss,
                 take_profit, key_level, risk_points, entry_time, status, source, raw_payload)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (num, symbol, side, setup, ep, sl, tp, kl, risk, now,
              "open", "auto", json.dumps(payload)))
    return cur.lastrowid


def close_trade(trade_id: int, exit_price: float, exit_reason: str,
                bars_held: Optional[int] = None) -> None:
    """Close an open trade and compute P&L."""
    with _conn() as con:
        row = con.execute("SELECT * FROM trades WHERE id=?", (trade_id,)).fetchone()
        if not row or row["status"] != "open":
            return

        mult = get_multiplier(row["symbol"])
        pts, dol, risk, rr = _compute_pnl(
            row["side"], row["entry_price"], exit_price, row["stop_loss"], mult
        )

        try:
            entry_dt = datetime.fromisoformat(row["entry_time"])
            duration = int((datetime.utcnow() - entry_dt).total_seconds() / 60)
        except Exception:
            duration = None

        con.execute("""
            UPDATE trades SET
                exit_price=?, exit_reason=?, pnl_points=?, pnl_dollars=?,
                risk_points=?, risk_reward=?, exit_time=?, duration_minutes=?,
                bars_held=?, status='closed'
            WHERE id=?
        """, (exit_price, exit_reason, pts, dol, risk, rr,
              datetime.utcnow().isoformat(), duration, bars_held, trade_id))


def close_trade_by_symbol(symbol: str, exit_price: float, exit_reason: str,
                           bars_held: Optional[int] = None) -> None:
    """Close the most-recent open trade for a given symbol."""
    with _conn() as con:
        row = con.execute("""
            SELECT id FROM trades
            WHERE symbol=? AND status='open'
            ORDER BY entry_time DESC LIMIT 1
        """, (_symbol_root(symbol),)).fetchone()
    if row:
        close_trade(row["id"], exit_price, exit_reason, bars_held)


def insert_manual_trade(data: dict) -> int:
    """Log a manually-entered trade (open or already closed)."""
    symbol = _symbol_root(data.get("symbol", "UNKNOWN"))
    side   = str(data.get("side", "long")).lower()
    ep     = float(data.get("entry_price", 0))
    sl     = float(data.get("stop_loss", 0))
    tp     = float(data["take_profit"])  if data.get("take_profit")  else None
    xp     = float(data["exit_price"])   if data.get("exit_price")   else None
    mult   = get_multiplier(symbol)
    status = "closed" if xp is not None else "open"

    pts = dol = risk = rr = duration = None
    if xp is not None:
        pts, dol, risk, rr = _compute_pnl(side, ep, xp, sl, mult)
        try:
            et = datetime.fromisoformat(data["entry_time"])
            xt = datetime.fromisoformat(data.get("exit_time", datetime.utcnow().isoformat()))
            duration = int((xt - et).total_seconds() / 60)
        except Exception:
            duration = None
    else:
        risk = abs(ep - sl)

    setup = data.get("setup_type", f"{'bullish' if side == 'long' else 'bearish'}_icc")

    with _conn() as con:
        num = _next_trade_number(con)
        cur = con.execute("""
            INSERT INTO trades
                (trade_number, symbol, side, setup_type, entry_price, stop_loss,
                 take_profit, exit_price, exit_reason, pnl_points, pnl_dollars,
                 risk_points, risk_reward, entry_time, exit_time, duration_minutes,
                 notes, quality, source, status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (num, symbol, side, setup, ep, sl, tp, xp,
              data.get("exit_reason"), pts, dol, risk, rr,
              data.get("entry_time", datetime.utcnow().isoformat()),
              data.get("exit_time"),
              duration,
              data.get("notes", ""),
              int(data.get("quality", 3)),
              "manual", status))
    return cur.lastrowid


def update_trade_notes(trade_id: int, notes: str, quality: int) -> None:
    with _conn() as con:
        con.execute("UPDATE trades SET notes=?, quality=? WHERE id=?",
                    (notes, quality, trade_id))


def delete_trade(trade_id: int) -> None:
    with _conn() as con:
        con.execute("DELETE FROM trades WHERE id=?", (trade_id,))


# ─── Read operations ───────────────────────────────────────────────────────────

def get_all_trades() -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM trades ORDER BY trade_number DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_open_trades() -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM trades WHERE status='open' ORDER BY entry_time DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_closed_trades() -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM trades WHERE status='closed' ORDER BY entry_time ASC"
        ).fetchall()
    return [dict(r) for r in rows]


# ─── Stats ─────────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    closed = get_closed_trades()
    open_t = get_open_trades()

    if not closed:
        return {
            "closed": 0, "open": len(open_t), "wins": 0, "losses": 0,
            "win_rate": 0.0, "avg_rr": 0.0, "total_pnl": 0.0,
            "avg_win": 0.0, "avg_loss": 0.0, "profit_factor": 0.0,
            "max_drawdown": 0.0, "best_trade": 0.0, "worst_trade": 0.0,
            "equity_curve": [], "progress_pct": 0.0,
        }

    wins   = [t for t in closed if (t["pnl_dollars"] or 0) > 0]
    losses = [t for t in closed if (t["pnl_dollars"] or 0) <= 0]

    gross_win  = sum(t["pnl_dollars"] for t in wins)
    gross_loss = abs(sum(t["pnl_dollars"] for t in losses))

    # Equity curve and max drawdown
    equity, peak, max_dd = 0.0, 0.0, 0.0
    curve = []
    for t in closed:
        equity += t["pnl_dollars"] or 0
        peak    = max(peak, equity)
        max_dd  = max(max_dd, peak - equity)
        curve.append({"trade": t["trade_number"], "equity": equity})

    all_pnl = [t["pnl_dollars"] or 0 for t in closed]
    avg_rr  = sum(t["risk_reward"] or 0 for t in closed) / len(closed)

    return {
        "closed":        len(closed),
        "open":          len(open_t),
        "wins":          len(wins),
        "losses":        len(losses),
        "win_rate":      len(wins) / len(closed),
        "avg_rr":        avg_rr,
        "total_pnl":     sum(all_pnl),
        "avg_win":       gross_win  / len(wins)   if wins   else 0.0,
        "avg_loss":      -(gross_loss / len(losses)) if losses else 0.0,
        "profit_factor": gross_win / gross_loss   if gross_loss > 0 else float("inf"),
        "max_drawdown":  max_dd,
        "best_trade":    max(all_pnl),
        "worst_trade":   min(all_pnl),
        "equity_curve":  curve,
        "progress_pct":  len(closed) / PAPER_TARGET,
    }


def get_stats_by_symbol() -> list[dict]:
    closed = get_closed_trades()
    by_sym: dict[str, dict] = {}
    for t in closed:
        s = t["symbol"]
        if s not in by_sym:
            by_sym[s] = {"symbol": s, "trades": 0, "wins": 0, "pnl": 0.0}
        by_sym[s]["trades"] += 1
        by_sym[s]["pnl"]    += t["pnl_dollars"] or 0
        if (t["pnl_dollars"] or 0) > 0:
            by_sym[s]["wins"] += 1
    for s in by_sym:
        n = by_sym[s]["trades"]
        by_sym[s]["win_rate"] = by_sym[s]["wins"] / n if n else 0
    return list(by_sym.values())
