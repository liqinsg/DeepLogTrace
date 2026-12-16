#!/usr/bin/env bash
# =====================================================
# DeepLogTrace — One-click Startup Script
# For MacBook Pro M6 + 32GB
# =====================================================

set -e  # Exit on error
#source ~/projects/DeepLogTrace/venv/bin/activate
# ── Color output ─────────────────────────────────────
BOLD="\033[1m"
GREEN="\033[32m"
CYAN="\033[36m"
YELLOW="\033[33m"
RED="\033[31m"
RESET="\033[0m"

info() { echo -e "${CYAN}➜  $*${RESET}"; }
ok()   { echo -e "${GREEN}✅ $*${RESET}"; }
warn() { echo -e "${YELLOW}⚠️  $*${RESET}"; }
err()  { echo -e "${RED}❌ $*${RESET}"; }

echo -e "\n${BOLD}DeepLogTrace — Intelligent Log Analysis Platform${RESET}"
echo "========================================================"

# ── Step 0: Pull latest data from server ─────────────
if [[ "${SKIP_PULL:-0}" == "1" ]]; then
    warn "Skipping data pull (SKIP_PULL=1)"
elif [[ -x "./pull_logs.sh" ]]; then
    info "Pulling latest logs & trade data from server..."
    if ./pull_logs.sh data; then
        ok "Data pull complete"
    else
        warn "Data pull failed — continuing with existing local data"
    fi
else
    warn "pull_logs.sh not found — skipping data pull"
fi

# ── Step 1: Python check ─────────────────────────────
info "Checking Python environment..."
if ! command -v python3 &> /dev/null; then
    err "Python 3 is required but not installed."
    exit 1
fi

PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
if [[ "$PY_VER" < "3.10" ]]; then
    warn "Python 3.10+ recommended, found $PY_VER"
fi
ok "Python $PY_VER detected"

# ── Step 2: Virtual environment ──────────────────────
if [[ ! -d "venv" ]]; then
    info "Creating virtual environment..."
    python3 -m venv venv
fi

info "Activating virtual environment..."
source venv/bin/activate

# ── Step 3: Dependencies ─────────────────────────────
info "Checking dependencies..."
if ! python -c "import torch, streamlit, chromadb" 2>/dev/null; then
    info "Installing dependencies (this may take a few minutes)..."
    pip install --upgrade pip
    pip install -r requirements.txt
    ok "Dependencies installed"
else
    ok "Dependencies already satisfied"
fi

# ── Step 4: Verify M6 acceleration ────────────────────
info "Verifying GPU acceleration..."
if python -c "import torch; exit(0 if torch.backends.mps.is_available() else 1)"; then
    ok "Apple MPS GPU — AVAILABLE"
else
    warn "MPS not available — will use CPU only"
fi

if python -c "import mlx.core as mx; print(f'MLX device: {mx.default_device()}')"; then
    ok "MLX Metal acceleration — ACTIVE"
fi

# ── Step 5: Create directories ───────────────────────
info "Setting up data directories..."
mkdir -p data/logs data/vector_db models
ok "Directories ready"

# ── Step 6: Launch ───────────────────────────────────
echo -e "\n${BOLD}Choose startup mode:${RESET}"
echo "  1) Launch Streamlit Dashboard only"
echo "  2) Launch FastAPI only"
echo "  3) Launch both (Dashboard + API)"
echo "  0) Exit"
read -p "Enter choice [0-3]: " mode

case $mode in
    1)
        info "Starting Dashboard at http://127.0.0.1:8501 ..."
        streamlit run app/dashboard.py --server.port=8501
        ;;
    2)
        info "Starting API at http://127.0.0.1:8123 ..."
        uvicorn app.api:app --host=127.0.0.1 --port=8123 --reload
        ;;
    3)
        info "Starting both services..."
        echo "   Dashboard: http://127.0.0.1:8501"
        echo "   API:       http://127.0.0.1:8123"
        echo -e "   Press ${BOLD}Ctrl+C${RESET} to stop both\n"
        streamlit run app/dashboard.py --server.port=8501 &
        ST_PID=$!
        uvicorn app.api:app --host=127.0.0.1 --port=8123 --reload &
        API_PID=$!
        wait $ST_PID $API_PID
        ;;
    *)
        info "Exiting. Start manually later with:"
        echo "  streamlit run app/dashboard.py"
        echo "  uvicorn app.api:app --reload"
        exit 0
        ;;
esac
