"""
ICC Strategy Webhook Server
===========================
Receives JSON alerts fired by the TradingView Pine Script strategy and
persists them to the local SQLite trade journal.

Run alongside Streamlit:
    uvicorn webhook_server:app --host 0.0.0.0 --port 8080

TradingView alert URL:  https://<your-domain>:8080/webhook
Headers:               Content-Type: application/json
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import icc_database as db

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("icc_webhook")


# ─── Startup / teardown ────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    log.info("ICC trade database initialised.")
    yield


app = FastAPI(title="ICC Strategy Webhook", version="1.0.0", lifespan=lifespan)


# ─── Models ────────────────────────────────────────────────────────────────────

class EntryPayload(BaseModel):
    token:     str
    symbol:    str
    side:      str                    # 'long' | 'short'
    entry:     float
    sl:        float
    tp:        Optional[float] = None
    key_level: Optional[float] = None
    setup:     Optional[str]  = None  # 'bullish_icc' | 'bearish_icc'
    signal:    str = "entry"
    bar_time:  Optional[str]  = None


class ExitPayload(BaseModel):
    token:       str
    symbol:      str
    signal:      str = "exit"         # 'exit'
    result:      str                  # 'tp_hit' | 'sl_hit'
    entry_price: Optional[float] = None
    exit_price:  float = 0.0
    pnl_points:  Optional[float] = None
    pnl_dollars: Optional[float] = None
    bars_held:   Optional[int]   = None


class ManualTradePayload(BaseModel):
    symbol:      str
    side:        str
    entry_price: float
    stop_loss:   float
    take_profit: Optional[float] = None
    exit_price:  Optional[float] = None
    exit_reason: Optional[str]  = None
    setup_type:  Optional[str]  = None
    entry_time:  Optional[str]  = None
    exit_time:   Optional[str]  = None
    notes:       Optional[str]  = ""
    quality:     int = Field(default=3, ge=1, le=5)


# ─── Auth helper ───────────────────────────────────────────────────────────────

def _check_token(token: str) -> None:
    expected = db.get_setting("webhook_token", "ICC_BOT_SECRET")
    if token != expected:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Invalid webhook token.")


# ─── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    stats = db.get_stats()
    return {
        "status":    "ok",
        "mode":      db.get_setting("mode", "paper"),
        "closed":    stats["closed"],
        "open":      stats["open"],
        "win_rate":  round(stats["win_rate"] * 100, 1),
        "total_pnl": round(stats["total_pnl"], 2),
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/webhook")
async def webhook(request: Request):
    """
    Main TradingView alert endpoint.  Accepts both entry and exit payloads.

    Entry payload (fired when ICC continuation triggers):
        {
          "token":     "ICC_BOT_SECRET",
          "symbol":    "MCG",
          "side":      "long",
          "entry":     4025.50,
          "sl":        4012.00,
          "tp":        4052.00,
          "key_level": 4020.00,
          "signal":    "entry",
          "setup":     "bullish_icc"
        }

    Exit payload (fired when SL or TP is hit):
        {
          "token":       "ICC_BOT_SECRET",
          "symbol":      "MCG",
          "signal":      "exit",
          "result":      "tp_hit",
          "exit_price":  4052.00,
          "bars_held":   8
        }
    """
    try:
        body: dict[str, Any] = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body.")

    token  = body.get("token", "")
    signal = body.get("signal", "entry")
    _check_token(token)

    if signal == "entry":
        p = EntryPayload(**body)
        mode = db.get_setting("mode", "paper")

        # Hard-stop: if already at/past 300 closed paper trades, reject
        stats = db.get_stats()
        if mode == "paper" and stats["closed"] >= db.PAPER_TARGET:
            return JSONResponse({"status": "ignored",
                                 "reason": "Paper trade target reached (300). Switch to live mode."})

        trade_id = db.open_trade(body)
        log.info("ENTRY  trade_id=%d  %s %s @ %.4f  SL=%.4f  TP=%s",
                 trade_id, p.symbol, p.side.upper(), p.entry,
                 p.sl, str(p.tp or "—"))
        return {"status": "ok", "action": "trade_opened", "trade_id": trade_id}

    elif signal == "exit":
        p = ExitPayload(**body)
        db.close_trade_by_symbol(p.symbol, p.exit_price, p.result, p.bars_held)
        log.info("EXIT   %s  result=%s  exit_price=%.4f  bars=%s",
                 p.symbol, p.result, p.exit_price, str(p.bars_held or "?"))
        return {"status": "ok", "action": "trade_closed", "result": p.result}

    else:
        raise HTTPException(status_code=400, detail=f"Unknown signal type: '{signal}'")


@app.get("/trades")
async def list_trades(status_filter: Optional[str] = None):
    """Return trade journal as JSON (for external tooling / debugging)."""
    if status_filter == "open":
        trades = db.get_open_trades()
    elif status_filter == "closed":
        trades = db.get_closed_trades()
    else:
        trades = db.get_all_trades()
    return {"count": len(trades), "trades": trades}


@app.get("/stats")
async def stats():
    return db.get_stats()


@app.post("/trades/manual")
async def add_manual_trade(payload: ManualTradePayload):
    """Log a trade that was spotted and entered manually."""
    trade_id = db.insert_manual_trade(payload.model_dump())
    log.info("MANUAL trade_id=%d  %s %s @ %.4f",
             trade_id, payload.symbol, payload.side, payload.entry_price)
    return {"status": "ok", "trade_id": trade_id}


@app.delete("/trades/{trade_id}")
async def delete_trade(trade_id: int):
    db.delete_trade(trade_id)
    return {"status": "ok", "deleted": trade_id}
