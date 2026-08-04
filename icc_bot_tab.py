"""ICC Strategy Bot — Streamlit dashboard tab."""

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import icc_database as db

PAPER_TARGET = db.PAPER_TARGET

# ─── Global dark-theme CSS overrides ──────────────────────────────────────────
_CSS = """
<style>
/* Make st.metric labels and values visible on dark background */
[data-testid="stMetricLabel"] p {
    color: #b0bec5 !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
[data-testid="stMetricValue"] {
    color: #ffffff !important;
    font-size: 1.6rem !important;
    font-weight: 700 !important;
}
/* Metric card background */
[data-testid="metric-container"] {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    padding: 12px 16px !important;
}
/* Progress bar colour */
[data-testid="stProgress"] > div > div {
    background: linear-gradient(90deg, #FFD700, #FF9800) !important;
}
/* Streamlit button overrides for dark theme */
[data-testid="stButton"] > button {
    border-radius: 6px;
    font-weight: 600;
    transition: opacity 0.15s;
}
[data-testid="stButton"] > button:hover { opacity: 0.85; }
/* Tab strip inside the ICC bot section */
.icc-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    padding: 1rem;
    margin-bottom: 0.5rem;
}
</style>
"""


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def _dollar(v: float) -> str:
    sign = "+" if v >= 0 else ""
    return f"{sign}${v:,.2f}"


def _refresh():
    st.rerun()


def _badge(label: str, color: str, text_color: str = "#000") -> str:
    return (f"<span style='background:{color};color:{text_color};"
            f"padding:4px 12px;border-radius:20px;font-weight:700;"
            f"font-size:0.85rem;letter-spacing:0.05em'>{label}</span>")


# ─── Sub-sections ──────────────────────────────────────────────────────────────

def _header(stats: dict):
    mode  = db.get_setting("mode", "paper")
    n     = stats["closed"]
    is_paper = mode == "paper"

    c1, c2 = st.columns([4, 1])
    with c1:
        badge_html = _badge("📄 PAPER TRADING", "#FF9800") if is_paper else _badge("💰 LIVE TRADING", "#26a69a")
        st.markdown(f"## ⚙️ ICC Strategy Bot &nbsp; {badge_html}", unsafe_allow_html=True)
    with c2:
        st.write("")  # vertical alignment spacer
        if is_paper:
            if st.button("Switch to LIVE", use_container_width=True, type="primary"):
                db.set_setting("mode", "live")
                st.toast("Switched to LIVE mode!")
                _refresh()
        else:
            if st.button("Back to Paper", use_container_width=True):
                db.set_setting("mode", "paper")
                st.toast("Switched to Paper mode.")
                _refresh()

    # Progress bar
    if is_paper:
        remaining = PAPER_TARGET - n
        pct = min(n / PAPER_TARGET, 1.0)
        st.markdown(
            f"**Trade {n} of {PAPER_TARGET}** &nbsp;—&nbsp; "
            f"{'🎯 All 300 done — ready to go live!' if remaining <= 0 else f'{remaining} remaining before live capital'}",
            unsafe_allow_html=True
        )
        st.progress(pct)
    else:
        st.markdown(f"**Live mode** · {n} total trades logged")

    st.divider()


def _card(label: str, value: str, value_color: str = "#ffffff") -> str:
    return (
        f"<div style='background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.10);"
        f"border-radius:10px;padding:16px 20px;'>"
        f"<div style='color:#90a4ae;font-size:0.72rem;font-weight:600;text-transform:uppercase;"
        f"letter-spacing:0.08em;margin-bottom:6px'>{label}</div>"
        f"<div style='color:{value_color};font-size:1.65rem;font-weight:700;line-height:1'>{value}</div>"
        f"</div>"
    )


def _stat_cards(stats: dict):
    pnl = stats["total_pnl"]
    pnl_color = "#26a69a" if pnl >= 0 else "#ef5350"
    pf = stats["profit_factor"]

    row1 = "".join([
        _card("Win Rate",     _pct(stats["win_rate"])),
        _card("Avg R:R",      f"{stats['avg_rr']:.2f} : 1"),
        _card("Total P&L",    _dollar(pnl), pnl_color),
        _card("Max Drawdown", f"-${stats['max_drawdown']:,.2f}", "#ef5350" if stats["max_drawdown"] > 0 else "#ffffff"),
    ])
    row2 = "".join([
        _card("Closed Trades",  str(stats["closed"])),
        _card("Open Trades",    str(stats["open"])),
        _card("Profit Factor",  f"{min(pf, 99):.2f}"),
        _card("Best / Worst",   f"{_dollar(stats['best_trade'])} / {_dollar(stats['worst_trade'])}"),
    ])

    grid_style = "display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px"
    st.markdown(
        f"<div style='{grid_style}'>{row1}</div>"
        f"<div style='{grid_style}'>{row2}</div>",
        unsafe_allow_html=True
    )


def _equity_curve(stats: dict):
    curve = stats.get("equity_curve", [])
    if not curve:
        st.info("No closed trades yet — equity curve will appear here once your first paper trade closes.")
        return
    df = pd.DataFrame(curve)
    fig = px.area(
        df, x="trade", y="equity",
        title="Equity Curve (Cumulative P&L $)",
        labels={"trade": "Trade #", "equity": "Cumulative P&L ($)"},
        color_discrete_sequence=["#26a69a"],
    )
    fig.add_hline(y=0, line_dash="dash", line_color="#546e7a")
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#cfd8dc",
        showlegend=False,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    fig.update_xaxes(gridcolor="rgba(255,255,255,0.06)")
    fig.update_yaxes(gridcolor="rgba(255,255,255,0.06)")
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
                     title="P&L by Symbol ($)", labels={"pnl": "P&L ($)", "symbol": ""})
        _dark_layout(fig)
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        df["wr_pct"] = df["win_rate"] * 100
        fig2 = px.bar(df, x="symbol", y="wr_pct",
                      title="Win Rate by Symbol (%)",
                      labels={"wr_pct": "Win Rate (%)", "symbol": ""},
                      color_discrete_sequence=["#FFD700"])
        fig2.add_hline(y=50, line_dash="dash", line_color="#546e7a")
        _dark_layout(fig2)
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
        fig = px.bar(grp, x="setup_type", y="trades", title="Trades by Setup Type",
                     labels={"setup_type": "", "trades": "Count"},
                     color_discrete_sequence=["#5C6BC0"])
        _dark_layout(fig)
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        fig2 = px.bar(grp, x="setup_type", y="win_rate",
                      title="Win Rate by Setup Type (%)",
                      labels={"setup_type": "", "win_rate": "Win Rate (%)"},
                      color_discrete_sequence=["#AB47BC"])
        fig2.add_hline(y=50, line_dash="dash", line_color="#546e7a")
        _dark_layout(fig2)
        st.plotly_chart(fig2, use_container_width=True)


def _dark_layout(fig):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#cfd8dc",
        coloraxis_showscale=False,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    fig.update_xaxes(gridcolor="rgba(255,255,255,0.06)")
    fig.update_yaxes(gridcolor="rgba(255,255,255,0.06)")


def _trade_journal():
    trades = db.get_all_trades()
    if not trades:
        st.info("No trades logged yet. TradingView alerts will populate this table automatically once the bot is live.")
        return

    df = pd.DataFrame(trades)

    fc1, fc2, fc3, fc4 = st.columns(4)
    sym_f  = fc1.selectbox("Symbol", ["All"] + sorted(df["symbol"].unique().tolist()), key="tv_sym")
    side_f = fc2.selectbox("Side",   ["All", "long", "short"], key="tv_side")
    stat_f = fc3.selectbox("Status", ["All", "open", "closed"], key="tv_stat")
    src_f  = fc4.selectbox("Source", ["All", "auto", "manual"], key="tv_src")

    if sym_f  != "All": df = df[df["symbol"]  == sym_f]
    if side_f != "All": df = df[df["side"]    == side_f]
    if stat_f != "All": df = df[df["status"]  == stat_f]
    if src_f  != "All": df = df[df["source"]  == src_f]

    show = ["trade_number","symbol","side","setup_type","entry_price","stop_loss",
            "take_profit","exit_price","exit_reason","pnl_dollars","risk_reward",
            "entry_time","status","source","notes"]
    show = [c for c in show if c in df.columns]
    display = df[show].copy()
    display.columns = [c.replace("_", " ").title() for c in display.columns]

    def _style(row):
        styles = [""] * len(row)
        if "Pnl Dollars" in row.index:
            try:
                v = float(row["Pnl Dollars"]) if row["Pnl Dollars"] is not None else 0
                idx = list(row.index).index("Pnl Dollars")
                styles[idx] = "color:#26a69a;font-weight:700" if v > 0 else ("color:#ef5350;font-weight:700" if v < 0 else "")
            except Exception:
                pass
        return styles

    styled = display.style.apply(_style, axis=1).format(
        {"Entry Price": "{:.2f}", "Stop Loss": "{:.2f}", "Take Profit": "{:.2f}",
         "Exit Price": "{:.2f}", "Pnl Dollars": "${:+,.2f}", "Risk Reward": "{:.2f}"},
        na_rep="—"
    )
    st.dataframe(styled, use_container_width=True, hide_index=True)
    st.download_button("⬇️ Export CSV", df.to_csv(index=False), "icc_trades.csv", "text/csv")

    # Manual close for open trades
    open_trades = [t for t in trades if t["status"] == "open"]
    if open_trades:
        st.markdown("---")
        st.markdown("### 📂 Close Open Trades")
        for t in open_trades:
            with st.expander(f"#{t['trade_number']} · {t['symbol']} {t['side'].upper()} @ {t['entry_price']:.2f}"):
                xp = st.number_input("Exit Price", value=float(t["entry_price"]),
                                     key=f"xp_{t['id']}", format="%.2f")
                xr = st.selectbox("Reason", ["tp_hit", "sl_hit", "manual"], key=f"xr_{t['id']}")
                if st.button("Close Trade", key=f"close_{t['id']}", type="primary"):
                    db.close_trade(t["id"], xp, xr)
                    st.success(f"Trade #{t['trade_number']} closed.")
                    _refresh()


def _manual_entry_form():
    st.markdown("### ✏️ Log a Manual Trade")
    st.caption("Use this to record trades you spotted and entered by hand on TradingView.")

    with st.form("manual_trade_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            symbol = st.selectbox("Symbol", ["MCG", "MNQ", "SIL", "Other"])
            custom = st.text_input("Custom symbol") if symbol == "Other" else ""
            side   = st.radio("Side", ["long", "short"], horizontal=True)
        with c2:
            ep = st.number_input("Entry Price",   min_value=0.0, format="%.2f")
            sl = st.number_input("Stop Loss",     min_value=0.0, format="%.2f")
            tp = st.number_input("Take Profit",   min_value=0.0, format="%.2f", value=0.0)
        with c3:
            xp      = st.number_input("Exit Price (0 = still open)", min_value=0.0, format="%.2f", value=0.0)
            xr      = st.selectbox("Exit Reason", ["tp_hit", "sl_hit", "manual"])
            quality = st.slider("Setup Quality ★", 1, 5, 3)

        c4, c5 = st.columns(2)
        entry_time = c4.text_input("Entry Time (UTC)", value=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"))
        exit_time  = c5.text_input("Exit Time (UTC, blank if open)", value="")
        notes = st.text_area("Notes", placeholder="What made this a valid ICC setup? What did you observe?", height=80)

        if st.form_submit_button("Log Trade", use_container_width=True, type="primary"):
            sym = custom.upper() if symbol == "Other" and custom else symbol
            trade_id = db.insert_manual_trade({
                "symbol":      sym,
                "side":        side,
                "entry_price": ep,
                "stop_loss":   sl,
                "take_profit": tp   if tp > 0   else None,
                "exit_price":  xp   if xp > 0   else None,
                "exit_reason": xr   if xp > 0   else None,
                "entry_time":  entry_time,
                "exit_time":   exit_time if exit_time else None,
                "notes":       notes,
                "quality":     quality,
            })
            st.success(f"Trade logged (ID {trade_id}).")
            _refresh()


def _analytics():
    closed = db.get_closed_trades()
    if len(closed) < 2:
        st.info("Analytics appear once you have at least 2 closed trades.")
        return

    df = pd.DataFrame(closed)
    df["entry_dt"] = pd.to_datetime(df["entry_time"], errors="coerce")
    df["pnl_dol"]  = df["pnl_dollars"].fillna(0)
    df["winner"]   = df["pnl_dol"] > 0
    df_s = df.sort_values("trade_number").reset_index(drop=True)
    df_s["roll_wr"] = df_s["winner"].rolling(10, min_periods=1).mean() * 100

    # Rolling win rate
    fig_wr = px.line(df_s, x="trade_number", y="roll_wr",
                     title="Rolling 10-Trade Win Rate (%)",
                     labels={"trade_number": "Trade #", "roll_wr": "Win Rate (%)"},
                     color_discrete_sequence=["#FFD700"])
    fig_wr.add_hline(y=50, line_dash="dash", line_color="#546e7a")
    _dark_layout(fig_wr)
    st.plotly_chart(fig_wr, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        wins_dol   = df[df["winner"]]["pnl_dol"].tolist()
        losses_dol = df[~df["winner"]]["pnl_dol"].tolist()
        fig_d = go.Figure()
        fig_d.add_trace(go.Histogram(x=wins_dol,   name="Wins",   marker_color="#26a69a", opacity=0.75))
        fig_d.add_trace(go.Histogram(x=losses_dol, name="Losses", marker_color="#ef5350", opacity=0.75))
        fig_d.update_layout(barmode="overlay", title="P&L Distribution ($)",
                            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                            font_color="#cfd8dc", margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig_d, use_container_width=True)

    with c2:
        if df["entry_dt"].notna().any():
            df["dow"] = df["entry_dt"].dt.day_name()
            order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
            grp = df.groupby("dow").agg(trades=("id","count"), wins=("winner","sum")).reset_index()
            grp["wr"] = grp["wins"] / grp["trades"] * 100
            grp["dow"] = pd.Categorical(grp["dow"], categories=order, ordered=True)
            grp = grp.sort_values("dow")
            fig_d2 = px.bar(grp, x="dow", y="wr", title="Win Rate by Day (%)",
                            labels={"dow": "", "wr": "Win Rate (%)"},
                            color_discrete_sequence=["#5C6BC0"])
            fig_d2.add_hline(y=50, line_dash="dash", line_color="#546e7a")
            _dark_layout(fig_d2)
            st.plotly_chart(fig_d2, use_container_width=True)

    # KPI table
    stats = db.get_stats()
    st.markdown("### 📊 Key Performance Metrics")
    kpi = {
        "Metric": ["Win Rate","Profit Factor","Avg Win","Avg Loss",
                   "Best Trade","Worst Trade","Max Drawdown","Avg R:R"],
        "Value":  [_pct(stats["win_rate"]), f"{min(stats['profit_factor'],99):.2f}",
                   _dollar(stats["avg_win"]), _dollar(stats["avg_loss"]),
                   _dollar(stats["best_trade"]), _dollar(stats["worst_trade"]),
                   f"-${stats['max_drawdown']:,.2f}", f"{stats['avg_rr']:.2f}:1"],
    }
    st.dataframe(pd.DataFrame(kpi), hide_index=True, use_container_width=True)

    # Consecutive streaks
    results = df_s["winner"].tolist()
    max_w = max_l = cur_w = cur_l = 0
    for r in results:
        if r: cur_w += 1; cur_l = 0
        else: cur_l += 1; cur_w = 0
        max_w = max(max_w, cur_w); max_l = max(max_l, cur_l)
    cc1, cc2 = st.columns(2)
    cc1.metric("Max Consecutive Wins",   max_w)
    cc2.metric("Max Consecutive Losses", max_l)


def _settings_panel():
    st.markdown("### ⚙️ Bot Settings")

    with st.expander("Contract Multipliers  ($ per 1 full point move, per contract)"):
        st.caption("MCG: 10 oz gold · MNQ: $2/pt · SIL: ~$50/pt (adjust to your broker spec)")
        c1, c2, c3 = st.columns(3)
        mcg = c1.number_input("MCG Micro Gold",    value=float(db.get_setting("MCG_multiplier","10")),  format="%.1f")
        mnq = c2.number_input("MNQ Micro Nasdaq",  value=float(db.get_setting("MNQ_multiplier","2")),   format="%.1f")
        sil = c3.number_input("SIL Micro Silver",  value=float(db.get_setting("SIL_multiplier","50")),  format="%.1f")
        if st.button("Save Multipliers", type="primary"):
            db.set_setting("MCG_multiplier", str(mcg)); db.CONTRACT_SPECS["MCG"]["multiplier"] = mcg
            db.set_setting("MNQ_multiplier", str(mnq)); db.CONTRACT_SPECS["MNQ"]["multiplier"] = mnq
            db.set_setting("SIL_multiplier", str(sil)); db.CONTRACT_SPECS["SIL"]["multiplier"] = sil
            st.success("Multipliers saved.")

    with st.expander("Webhook & TradingView Setup"):
        token = st.text_input("Webhook Token (must match Pine Script input)",
                              value=db.get_setting("webhook_token","ICC_BOT_SECRET"), type="password")
        if st.button("Save Token", type="primary"):
            db.set_setting("webhook_token", token)
            st.success("Token saved.")
        st.markdown("""
**Quick-start steps:**
1. Paste `icc_strategy.pine` into TradingView Pine Editor → Add to chart (MCG, MNQ, or SIL on 1H / 15M)
2. Click the bell (Alerts) → Create Alert:
   - Condition: `ICC Strategy — Paper Bot` → `alert() function calls`
   - Frequency: `Once Per Bar Close`
   - Webhook URL: `https://<your-server>:8080/webhook`
   - Message: `{{strategy.order.alert_message}}`
3. Repeat for each symbol
4. Requires **TradingView Pro/Premium** for webhook alerts

**Local dev (ngrok):**
```bash
ngrok http 8080   # copy the https URL → use as webhook
./start_bot.sh    # starts webhook server + dashboard together
```
""")

    with st.expander("⚠️ Danger Zone"):
        import os
        if st.checkbox("I understand this permanently deletes all trade data"):
            if st.button("🗑️ Reset All Trades", type="primary"):
                if os.path.exists(db.DB_PATH):
                    os.remove(db.DB_PATH)
                    db.init_db()
                    st.success("Database reset.")
                    _refresh()


# ─── Main entry point ──────────────────────────────────────────────────────────

def render_icc_bot_tab():
    st.markdown(_CSS, unsafe_allow_html=True)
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
        st.markdown("#### Equity Curve")
        _equity_curve(stats)
        if stats["closed"] > 0:
            st.markdown("#### By Symbol")
            _symbol_breakdown()
            st.markdown("#### By Setup Type")
            _setup_breakdown()

    with journal:
        _trade_journal()

    with analytics:
        _analytics()

    with manual:
        _manual_entry_form()

    with settings:
        _settings_panel()
