"""
DeepLogTrace — Configuration
Optimized for MacBook Pro M6 + 32GB Unified Memory
"""

import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = DATA_DIR / "logs"
DB_DIR = DATA_DIR / "vector_db"
MODELS_DIR = BASE_DIR / "models"

# Ensure directories exist
for d in [LOGS_DIR, DB_DIR, MODELS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── Device & Performance ────────────────────────────
USE_MPS = True               # Enable Metal GPU acceleration
USE_MLX = True               # Prefer MLX for LLM inference
BATCH_SIZE = 64              # Optimized for 32GB unified memory
MAX_SEQ_LENGTH = 512         # Aligned with M6 cache efficiency

# Memory allocation guide (32GB total):
# - macOS & system reserve: ~6–8GB
# - LLM model weights:       ~16–20GB (27B Q4)
# - Vector DB + cache:       ~3–5GB
# - Working tensors/buffer:  ~3–4GB
# - Safety buffer:           ~2GB

# ── Model Selection ─────────────────────────────────
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # Fast, lightweight
# Alternative: "BAAI/bge-small-en-v1.5"

LLM_MODEL = "mlx-community/Qwen2.5-7B-Instruct-4bit"
# Upgrade option (32GB only): "mlx-community/Qwen3-27B-Instruct-4bit"
LLM_MAX_TOKENS = 1024
LLM_TEMPERATURE = 0.1

# ── Anomaly Detection ──────────────────────────────
ANOMALY_THRESHOLD = 0.02     # Reconstruction error threshold
TRAIN_SPLIT_RATIO = 0.85

# ── API & Dashboard ────────────────────────────────
API_HOST = "127.0.0.1"
API_PORT = 8123
DASHBOARD_PORT = 8501

# ── Log Parsing ─────────────────────────────────────
SUPPORTED_LOG_EXTENSIONS = [".log", ".txt", ".json"]
TIMESTAMP_PATTERNS = [
    r"\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}",
    r"\d{2}/\d{2}/\d{4}:\d{2}:\d{2}:\d{2}",
]
