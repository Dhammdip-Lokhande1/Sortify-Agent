#!/usr/bin/env bash
# =====================================================
#  Sortify — One-command launcher for Mac/Linux
#  Usage: bash run.sh
# =====================================================

set -e

echo ""
echo " ========================================"
echo "  ⚡ Sortify — Local Concierge Agent"
echo " ========================================"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "[ERROR] python3 not found. Install Python 3.10+ from https://python.org"
    exit 1
fi

PYTHON=$(command -v python3)
echo "[INFO] Using Python: $($PYTHON --version)"

# Create venv if needed
if [ ! -d ".venv" ]; then
    echo "[INFO] Creating virtual environment..."
    $PYTHON -m venv .venv
fi

# Activate
source .venv/bin/activate

# Install deps
echo "[INFO] Installing dependencies..."
pip install -q -r requirements.txt

# Open browser after delay
(sleep 2 && open http://localhost:8765 2>/dev/null || xdg-open http://localhost:8765 2>/dev/null || true) &

echo "[INFO] Starting Sortify at http://localhost:8765"
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8765 --reload
