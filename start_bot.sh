#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# start_bot.sh — Launch the ICC Strategy Bot (webhook server + Streamlit)
#
# Usage:
#   chmod +x start_bot.sh
#   ./start_bot.sh
#
# Optionally expose the webhook to TradingView via ngrok:
#   ngrok http 8080
#   → use the https://xxxx.ngrok.io/webhook URL in your TradingView alerts
# ─────────────────────────────────────────────────────────────────────────────

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

WEBHOOK_PORT=8080
STREAMLIT_PORT=8501
PID_FILE=".bot_pids"

cleanup() {
    echo ""
    echo "Shutting down..."
    if [ -f "$PID_FILE" ]; then
        while IFS= read -r pid; do
            kill "$pid" 2>/dev/null || true
        done < "$PID_FILE"
        rm -f "$PID_FILE"
    fi
    echo "Done."
}
trap cleanup EXIT INT TERM

echo "══════════════════════════════════════════"
echo "  ICC Strategy Bot"
echo "══════════════════════════════════════════"

# Install deps if needed
pip install -q -r requirements.txt

echo ""
echo "Starting webhook server on port $WEBHOOK_PORT..."
uvicorn webhook_server:app \
    --host 0.0.0.0 \
    --port "$WEBHOOK_PORT" \
    --log-level info &
WEBHOOK_PID=$!
echo "$WEBHOOK_PID" >> "$PID_FILE"
echo "  Webhook PID: $WEBHOOK_PID"

sleep 1

echo ""
echo "Starting Streamlit dashboard on port $STREAMLIT_PORT..."
streamlit run app.py \
    --server.port "$STREAMLIT_PORT" \
    --server.headless true &
STREAMLIT_PID=$!
echo "$STREAMLIT_PID" >> "$PID_FILE"
echo "  Streamlit PID: $STREAMLIT_PID"

echo ""
echo "══════════════════════════════════════════"
echo "  Dashboard  → http://localhost:$STREAMLIT_PORT"
echo "  Webhook    → http://localhost:$WEBHOOK_PORT/webhook"
echo "  Health     → http://localhost:$WEBHOOK_PORT/health"
echo ""
echo "  To expose webhook to TradingView:"
echo "    ngrok http $WEBHOOK_PORT"
echo "══════════════════════════════════════════"
echo ""
echo "Press Ctrl+C to stop both servers."

wait
