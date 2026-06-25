"""ICC Strategy Bot — Streamlit dashboard tab."""

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import icc_database as db

PAPER_TARGET = db.PAPER_TARGET
_SIDE_EMOJI  = {"long": "🟢", "short": "🔴"}
_RESULT_COL  = {"tp_hit": "#26a69a", "sl_hit": "#ef5350", "manual": "#9e9e9e"}


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def _dollar(v: float) -> str:
    sign = "+" if v >= 0 else ""
    return f"{sign}${v:,.2f}"


def _color(v: float) -> str:
    return "color: #26a69a" if v >= 0 else "color: #ef5350"


def _refresh():
    st.rerun()


# ─── Sub-sections ──────────────────────────────────────────────────────────────

def _header(stats: dict):
    mode  = db.get_setting("mode", "paper")
    n     = stats["closed"]
    label = "📄 PAPER TRADING" if mode == "paper" else "💰 LIVE TRADING"
    color = "#FF9800" if mode == "paper" else "#26a69a"

    c1, c2 = st.columns([3, 1])
    with c1:
        st.markdown(f"## ⚙️ ICC Strategy Bot")
        st.markdown(f"<span style='background:{color};color:#000;padding:3px 10px;"
                    f"border-radius:4px;font-weight:bold'>{label}</span>",
                    unsafe_allow_html=True)
    with c2:
        if mode == "paper":
            if st.button("🔴 Switch to LIVE", use_container_width=True):
                db.set_setting("mode", "live")
                st.toast("Switched to LIVE mode!", icon="💰")
                _refresh()
        else:
            if st.button("📄 Switch to PAPER", use_container_width=True):
                db.set_setting("mode", "paper")
                st.toast("Switched to Paper mode.", icon="📄")
                _refresh()

    if mode == "paper":
        st.markdown(f"**Trade {n} of {PAPER_TARGET}**")
        st.progress(min(n / PAPER_TARGET, 1.0))
        remaining = PAPER_TARGET - n
        if remaining > 0:
            st.caption(f"{remaining} paper trades remaining before live capital.")
        else:
            st.success("🎯 300 paper trades complete — you're ready to go live!")
    st.divider()


def _stat_cards(stats: dict):
    cols = st.columns(4)
    metrics = [
        ("Win Rate",       _pct(stats["win_rate"]),            None),
        ("Avg R:R",        f"{stats['avg_rr']:.2f}:1",         None),
        ("Total P&L",      _dollar(stats["total_pnl"]),        stats["total_pnl"]),
        ("Max Drawdown",   f"-${stats['max_drawdown']:,.2f}",  None),
    ]
    for col, (label, val, raw) in zip(cols, metrics):
        with col:
            st.metric(label, val)

    cols2 = st.columns(4)
    metrics2 = [
        ("Closed Trades",   str(stats["closed"]),              None),
        ("Open Trades",     str(stats["open"]),                None),
        ("Profit Factor",   f"{min(stats['profit_factor'], 99):.2f}", None),
        ("Best / Worst",    f"{_dollar(stats['best_trade'])} / {_dollar(stats['worst_trade'])}", None),
    ]
    for col, (label, val, _) in zip(cols2, metrics2):
        with col:
            st.metric(label, val)


def _equity_curve(stats: dict):
    curve = stats.get("equity_curve", [])
    if not curve:
        st.info("No closed trades yet — equity curve will appear here.")
        return
    df = pd.DataFrame(curve)
    fig = px.area(
        df, x="trade", y="equity",
        title="Equity Curve (Cumulative P&L $)",
        labels={"trade": "Trade #", "equity": "Cumulative P&L ($)"},
        color_discrete_sequence=["#26a69a"],
    )
    fig.add_hline(y=0, line_dash="dash", line_color="gray")
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="white",
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)


def _symbol_breakdown():
    data = db.get_stats_by_symbol()
    if not data:
        return
    df = pd.DataFrame(data)

    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(df, x="symbol", y="pnl", color="pnl",
                     color_continuous_scale=["#ef5350", "#26a69a"],
                     title="P&L by Symbol ($)",
                     labels={"pnl": "P&L ($)", "symbol": "Symbol"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font_color="white",
                          coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        df["win_rate_pct"] = df["win_rate"] * 100
        fig2 = px.bar(df, x="symbol", y="win_rate_pct",
                      title="Win Rate by Symbol (%)",
                      labels={"win_rate_pct": "Win Rate (%)", "symbol": "Symbol"},
                      color_discrete_sequence=["#FFD700"])
        fig2.add_hline(y=50, line_dash="dash", line_color="gray")
        fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                           plot_bgcolor="rgba(0,0,0,0)", font_color="white")
        st.plotly_chart(fig2, use_container_width=True)


def _setup_breakdown():
    closed = db.get_closed_trades()
    if not closed:
        return
    df = pd.DataFrame(closed)
    if "setup_type" not in df.columns:
        return

    grp = df.groupby("setup_type").agg(
        trades=("id", "count"),
        wins=("pnl_dollars", lambda x: (x > 0).sum()),
        pnl=("pnl_dollars", "sum"),
    ).reset_index()
    grp["win_rate"] = grp["wins"] / grp["trades"] * 100

    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(grp, x="setup_type", y="trades",
                     title="Trades by Setup Type",
                     color_discrete_sequence=["#5C6BC0"])
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font_color="white")
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        fig2 = px.bar(grp, x="setup_type", y="win_rate",
                      title="Win Rate by Setup Type (%)",
                      color_discrete_sequence=["#AB47BC"])
        fig2.add_hline(y=50, line_dash="dash", line_color="gray")
        fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                           plot_bgcolor="rgba(0,0,0,0)", font_color="white")
        st.plotly_chart(fig2, use_container_width=True)


def _trade_journal():
    trades = db.get_all_trades()
    if not trades:
        st.info("No trades logged yet. The bot will populate this table automatically via TradingView alerts.")
        return

    df = pd.DataFrame(trades)

    # Filters row
    fc1, fc2, fc3, fc4 = st.columns(4)
    with fc1:
        sym_opts = ["All"] + sorted(df["symbol"].unique().tolist())
        sym_f = st.selectbox("Symbol", sym_opts, key="tv_sym")
    with fc2:
        side_opts = ["All", "long", "short"]
        side_f = st.selectbox("Side", side_opts, key="tv_side")
    with fc3:
        stat_opts = ["All", "open", "closed"]
        stat_f = st.selectbox("Status", stat_opts, key="tv_stat")
    with fc4:
        src_opts = ["All", "auto", "manual"]
        src_f = st.selectbox("Source", src_opts, key="tv_src")

    if sym_f  != "All": df = df[df["symbol"]  == sym_f]
    if side_f != "All": df = df[df["side"]    == side_f]
    if stat_f != "All": df = df[df["status"]  == stat_f]
    if src_f  != "All": df = df[df["source"]  == src_f]

    # Display columns
    show_cols = [
        "trade_number", "symbol", "side", "setup_type",
        "entry_price", "stop_loss", "take_profit",
        "exit_price", "exit_reason", "pnl_dollars",
        "risk_reward", "entry_time", "status", "source", "notes",
    ]
    show_cols = [c for c in show_cols if c in df.columns]
    display   = df[show_cols].copy()

    # Friendly column names
    display.columns = [c.replace("_", " ").title() for c in display.columns]

    # Colour P&L
    def style_pnl(row):
        styles = [""] * len(row)
        if "Pnl Dollars" in row.index:
            val = row["Pnl Dollars"]
            try:
                v = float(val) if val is not None else 0
                styles[list(row.index).index("Pnl Dollars")] = (
                    "color: #26a69a; font-weight: bold" if v > 0
                    else ("color: #ef5350; font-weight: bold" if v < 0 else "")
                )
            except Exception:
                pass
        return styles

    styled = display.style.apply(style_pnl, axis=1).format(
        {
            "Entry Price": "{:.2f}", "Stop Loss": "{:.2f}",
            "Take Profit": "{:.2f}", "Exit Price": "{:.2f}",
            "Pnl Dollars": "${:+,.2f}", "Risk Reward": "{:.2f}",
        },
        na_rep="—"
    )

    st.dataframe(styled, use_container_width=True, hide_index=True)

    # Export
    csv = df.to_csv(index=False)
    st.download_button("⬇️ Export to CSV", csv, "icc_trades.csv", "text/csv")

    # Open trades — close buttons
    open_trades = [t for t in trades if t["status"] == "open"]
    if open_trades:
        st.markdown("### 📂 Open Trades — Manual Close")
        for t in open_trades:
            with st.expander(
                f"#{t['trade_number']} {t['symbol']} {t['side'].upper()} @ {t['entry_price']}"
            ):
                xp = st.number_input("Exit Price", value=float(t["entry_price"]),
                                     key=f"xp_{t['id']}", format="%.2f")
                xr = st.selectbox("Reason", ["tp_hit", "sl_hit", "manual"],
                                  key=f"xr_{t['id']}")
                if st.button("Close Trade", key=f"close_{t['id']}"):
                    db.close_trade(t["id"], xp, xr)
                    st.success(f"Trade #{t['trade_number']} closed.")
                    _refresh()


def _manual_entry_form():
    st.markdown("### ✏️ Log a Manual Trade")
    with st.form("manual_trade_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            symbol    = st.selectbox("Symbol", ["MCG", "MNQ", "SIL", "Other"])
            custom_sym = st.text_input("Custom symbol (if Other)") if symbol == "Other" else ""
            side      = st.radio("Side", ["long", "short"], horizontal=True)
        with c2:
            entry_price = st.number_input("Entry Price", min_value=0.0, format="%.2f")
            stop_loss   = st.number_input("Stop Loss",   min_value=0.0, format="%.2f")
            take_profit = st.number_input("Take Profit", min_value=0.0, format="%.2f", value=0.0)
        with c3:
            exit_price  = st.number_input("Exit Price (0 = still open)", min_value=0.0, format="%.2f", value=0.0)
            exit_reason = st.selectbox("Exit Reason", ["tp_hit", "sl_hit", "manual"])
            quality     = st.slider("Setup Quality ★", 1, 5, 3)

        c4, c5 = st.columns(2)
        with c4:
            entry_time = st.text_input("Entry Time (UTC)", value=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
        with c5:
            exit_time  = st.text_input("Exit Time (UTC, optional)", value="")

        notes = st.text_area("Notes (what you observed about this setup)", height=80)

        submitted = st.form_submit_button("Log Trade", use_container_width=True)

        if submitted:
            sym = custom_sym.upper() if symbol == "Other" and custom_sym else symbol
            data = {
                "symbol":      sym,
                "side":        side,
                "entry_price": entry_price,
                "stop_loss":   stop_loss,
                "take_profit": take_profit if take_profit > 0 else None,
                "exit_price":  exit_price  if exit_price  > 0 else None,
                "exit_reason": exit_reason if exit_price  > 0 else None,
                "entry_time":  entry_time,
                "exit_time":   exit_time   if exit_time   else None,
                "notes":       notes,
                "quality":     quality,
            }
            trade_id = db.insert_manual_trade(data)
            st.success(f"Trade logged (ID {trade_id}).")
            _refresh()


def _settings_panel():
    st.markdown("### ⚙️ Bot Settings")

    with st.expander("Contract Multipliers ($ per 1 full point move, per contract)"):
        c1, c2, c3 = st.columns(3)
        with c1:
            mcg_mult = st.number_input("MCG Micro Gold",
                                       value=float(db.get_setting("MCG_multiplier", "10")),
                                       key="mcg_m", format="%.1f")
        with c2:
            mnq_mult = st.number_input("MNQ Micro Nasdaq",
                                       value=float(db.get_setting("MNQ_multiplier", "2")),
                                       key="mnq_m", format="%.1f")
        with c3:
            sil_mult = st.number_input("SIL Micro Silver",
                                       value=float(db.get_setting("SIL_multiplier", "50")),
                                       key="sil_m", format="%.1f")
        if st.button("Save Multipliers"):
            db.set_setting("MCG_multiplier", str(mcg_mult))
            db.set_setting("MNQ_multiplier", str(mnq_mult))
            db.set_setting("SIL_multiplier", str(sil_mult))
            # Also update in-memory CONTRACT_SPECS
            db.CONTRACT_SPECS["MCG"]["multiplier"] = mcg_mult
            db.CONTRACT_SPECS["MNQ"]["multiplier"] = mnq_mult
            db.CONTRACT_SPECS["SIL"]["multiplier"] = sil_mult
            st.success("Multipliers saved.")

    with st.expander("Webhook Settings"):
        token = st.text_input("Webhook Token (must match Pine Script)",
                              value=db.get_setting("webhook_token", "ICC_BOT_SECRET"),
                              type="password")
        if st.button("Save Token"):
            db.set_setting("webhook_token", token)
            st.success("Token saved.")

        st.markdown("""
**TradingView Alert Setup:**
1. Add the ICC Strategy Pine Script to your chart (MCG / MNQ / SIL, 1H or 15M)
2. Create an alert → set **Webhook URL** to:
   ```
   https://<your-server>:8080/webhook
   ```
3. Set **Message** to `{{strategy.order.alert_message}}`
4. Make sure **Webhook** is selected (requires TradingView Pro/Premium)

**To expose locally (dev):**
```bash
ngrok http 8080
# Use the https://xxxx.ngrok.io/webhook URL in TradingView
```
""")

    with st.expander("Danger Zone"):
        if st.checkbox("I understand this will permanently delete all trade data"):
            if st.button("🗑️ Reset All Trades", type="primary"):
                import sqlite3, os
                if os.path.exists(db.DB_PATH):
                    os.remove(db.DB_PATH)
                    db.init_db()
                    st.success("All trades deleted and database re-initialised.")
                    _refresh()


def _analytics():
    closed = db.get_closed_trades()
    if len(closed) < 2:
        st.info("Analytics appear after at least 2 closed trades.")
        return

    df = pd.DataFrame(closed)
    df["entry_dt"]  = pd.to_datetime(df["entry_time"], errors="coerce")
    df["pnl_dol"]   = df["pnl_dollars"].fillna(0)
    df["winner"]    = df["pnl_dol"] > 0

    # ── Rolling win rate (10-trade window) ──
    df_sorted = df.sort_values("trade_number").reset_index(drop=True)
    df_sorted["roll_wr"] = df_sorted["winner"].rolling(10, min_periods=1).mean() * 100
    fig_wr = px.line(df_sorted, x="trade_number", y="roll_wr",
                     title="Rolling 10-Trade Win Rate (%)",
                     labels={"trade_number": "Trade #", "roll_wr": "Win Rate (%)"},
                     color_discrete_sequence=["#FFD700"])
    fig_wr.add_hline(y=50, line_dash="dash", line_color="gray")
    fig_wr.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                         plot_bgcolor="rgba(0,0,0,0)", font_color="white")
    st.plotly_chart(fig_wr, use_container_width=True)

    c1, c2 = st.columns(2)

    # ── Win vs Loss distribution ──
    with c1:
        wins_dol   = df[df["winner"]]["pnl_dol"].tolist()
        losses_dol = df[~df["winner"]]["pnl_dol"].tolist()
        fig_dist = go.Figure()
        fig_dist.add_trace(go.Histogram(x=wins_dol,   name="Wins",   marker_color="#26a69a", opacity=0.7))
        fig_dist.add_trace(go.Histogram(x=losses_dol, name="Losses", marker_color="#ef5350", opacity=0.7))
        fig_dist.update_layout(barmode="overlay", title="P&L Distribution ($)",
                               paper_bgcolor="rgba(0,0,0,0)",
                               plot_bgcolor="rgba(0,0,0,0)", font_color="white")
        st.plotly_chart(fig_dist, use_container_width=True)

    # ── Day-of-week breakdown ──
    with c2:
        if df["entry_dt"].notna().any():
            df["dow"] = df["entry_dt"].dt.day_name()
            dow_order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
            dow_grp = df.groupby("dow").agg(
                trades=("id","count"),
                wins=("winner","sum"),
            ).reset_index()
            dow_grp["wr"] = dow_grp["wins"] / dow_grp["trades"] * 100
            dow_grp["dow"] = pd.Categorical(dow_grp["dow"], categories=dow_order, ordered=True)
            dow_grp = dow_grp.sort_values("dow")
            fig_dow = px.bar(dow_grp, x="dow", y="wr",
                             title="Win Rate by Day of Week (%)",
                             labels={"dow": "Day", "wr": "Win Rate (%)"},
                             color_discrete_sequence=["#5C6BC0"])
            fig_dow.add_hline(y=50, line_dash="dash", line_color="gray")
            fig_dow.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                  plot_bgcolor="rgba(0,0,0,0)", font_color="white")
            st.plotly_chart(fig_dow, use_container_width=True)

    # ── Key stats table ──
    stats = db.get_stats()
    st.markdown("### 📊 Key Performance Metrics")
    kpi_data = {
        "Metric": ["Win Rate", "Profit Factor", "Avg Win", "Avg Loss",
                   "Best Trade", "Worst Trade", "Max Drawdown", "Avg R:R"],
        "Value":  [
            _pct(stats["win_rate"]),
            f"{min(stats['profit_factor'], 99):.2f}",
            _dollar(stats["avg_win"]),
            _dollar(stats["avg_loss"]),
            _dollar(stats["best_trade"]),
            _dollar(stats["worst_trade"]),
            f"-${stats['max_drawdown']:,.2f}",
            f"{stats['avg_rr']:.2f}:1",
        ],
    }
    st.dataframe(pd.DataFrame(kpi_data), hide_index=True, use_container_width=True)

    # ── Consecutive wins/losses ──
    results = df_sorted["winner"].tolist()
    max_consec_w = max_consec_l = cur_w = cur_l = 0
    for r in results:
        if r:
            cur_w += 1; cur_l = 0
        else:
            cur_l += 1; cur_w = 0
        max_consec_w = max(max_consec_w, cur_w)
        max_consec_l = max(max_consec_l, cur_l)

    cc1, cc2 = st.columns(2)
    with cc1:
        st.metric("Max Consecutive Wins",   max_consec_w)
    with cc2:
        st.metric("Max Consecutive Losses", max_consec_l)


# ─── Main render ───────────────────────────────────────────────────────────────

def render_icc_bot_tab():
    db.init_db()
    stats = db.get_stats()

    _header(stats)
    _stat_cards(stats)
    st.divider()

    overview, journal, analytics, manual, settings = st.tabs([
        "📈 Overview",
        "📋 Trade Journal",
        "🔬 Analytics",
        "✏️ Manual Entry",
        "⚙️ Settings",
    ])

    with overview:
        st.markdown("### Equity Curve")
        _equity_curve(stats)
        st.markdown("### By Symbol")
        _symbol_breakdown()
        st.markdown("### By Setup Type")
        _setup_breakdown()

    with journal:
        _trade_journal()

    with analytics:
        _analytics()

    with manual:
        _manual_entry_form()

    with settings:
        _settings_panel()
