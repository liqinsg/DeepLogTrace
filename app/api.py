"""
DeepLogTrace — FastAPI Service Layer
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ── Platform detection ─────────────────────────────────────
import platform
IS_MAC = platform.system() == "Darwin"
IS_LINUX = platform.system() == "Linux"

# ── API instance ─────────────────────────────────────────────
app = FastAPI(
    title="DeepLogTrace API",
    description="Intelligent Log Analysis & Root Cause Tracing",
    version="0.1.0"
)

# ── Response Models ─────────────────────────────────────────
class HealthResponse(BaseModel):
    status: str
    platform: str
    mlx_available: bool
    version: str

class LogQueryRequest(BaseModel):
    query: str
    limit: int = 10

class LogEntry(BaseModel):
    timestamp: Optional[str] = None
    level: Optional[str] = None
    message: str
    source: Optional[str] = None

# ── Routes ───────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def root():
    return {
        "name": "DeepLogTrace API",
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Service health & platform info"""
    mlx_avail = False
    if IS_MAC:
        try:
            import mlx.core as mx
            mlx_avail = True
        except ImportError:
            pass
    else:
        try:
            import mlx.core as mx
            mlx_avail = True
        except ImportError:
            pass

    return HealthResponse(
        status="ok",
        platform=f"{platform.system()} {platform.machine()}",
        mlx_available=mlx_avail,
        version="0.1.0"
    )

@app.get("/api/logs")
async def list_logs(limit: int = 100):
    """List available log files (placeholder)"""
    from config.settings import LOGS_DIR
    files = []
    if LOGS_DIR.exists():
        for f in sorted(LOGS_DIR.glob("*"))[:limit]:
            if f.is_file():
                files.append({
                    "name": f.name,
                    "size": f.stat().st_size,
                    "modified": f.stat().st_mtime
                })
    return {"count": len(files), "files": files}

@app.post("/api/ingest")
async def ingest_logs():
    """Trigger log ingestion — coming soon"""
    return {"status": "placeholder", "message": "Ingestion endpoint ready for implementation"}

@app.post("/api/search")
async def search_logs(request: LogQueryRequest):
    """Semantic search — coming soon"""
    return {
        "query": request.query,
        "limit": request.limit,
        "results": [],
        "note": "Search endpoint ready — connect src/search.py when ready"
    }

@app.post("/api/anomalies")
async def detect_anomalies():
    """Anomaly detection — coming soon"""
    return {
        "status": "placeholder",
        "anomalies": [],
        "note": "Anomaly endpoint ready — connect src/anomaly.py when ready"
    }

# ── Run directly ────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8123, reload=True)
