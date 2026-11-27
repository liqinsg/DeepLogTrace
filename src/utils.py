"""
DeepLogTrace — Device & GPU Utilities + Platform Helpers
Optimized for Apple Silicon M6 Unified Memory / Linux ARM / x86 CPU
"""

import os
import sys
import platform
from pathlib import Path

# ── Platform Detection ────────────────────────────────────────────────
IS_MAC = platform.system() == "Darwin"
IS_LINUX = platform.system() == "Linux"
IS_ARM = platform.machine() in ("arm64", "aarch64")

# ── PyTorch Device ────────────────────────────────────────────────────
import torch

def get_device():
    """Return best available device: MPS (Apple Silicon) > CPU"""
    if IS_MAC and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")

# ── MLX Detection ─────────────────────────────────────────────────────
def mlx_available() -> bool:
    """Check if MLX is available (macOS only)"""
    if not IS_MAC:
        return False
    try:
        import mlx.core as mx
        return True
    except ImportError:
        return False

def get_mlx_device():
    """Return MLX default device or None if not available"""
    if not IS_MAC:
        return None
    try:
        import mlx.core as mx
        return mx.default_device()
    except ImportError:
        return None

# ── Hardware Summary ──────────────────────────────────────────────────
def device_summary():
    """Print full hardware acceleration status"""
    print("=" * 60)
    print("DeepLogTrace — Hardware & Platform Status")
    print("=" * 60)
    print(f"  Platform:           {platform.system()} {platform.machine()}")
    print(f"  PyTorch version:    {torch.__version__}")
    
    if IS_MAC:
        print(f"  MPS available:      {torch.backends.mps.is_available()}")
        print(f"  MPS built:          {torch.backends.mps.is_built()}")
        print(f"  MLX available:      {mlx_available()}")
        if mlx_available():
            print(f"  MLX device:         {get_mlx_device()}")
    else:
        print("  MPS:                Not applicable (macOS only)")
        print("  MLX:                Not applicable (macOS only)")
    
    print(f"  Active device:      {get_device()}")
    print("=" * 60)

# ── Path Helpers ──────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.resolve()

def get_project_root() -> Path:
    """Return absolute path to project root"""
    return PROJECT_ROOT

def resolve_path(rel_path: str | Path) -> Path:
    """Resolve relative path against project root"""
    return PROJECT_ROOT / rel_path

# ── Startup Guards ─────────────────────────────────────────────────────
def validate_platform() -> dict:
    """Return platform capability summary, no exit"""
    return {
        "is_mac": IS_MAC,
        "is_linux": IS_LINUX,
        "is_arm": IS_ARM,
        "pytorch_device": str(get_device()),
        "mlx_enabled": mlx_available(),
    }

def check_dependencies() -> list[str]:
    """Return list of missing critical dependencies, empty if all OK"""
    missing = []
    try:
        import polars
    except ImportError:
        missing.append("polars")
    try:
        import chromadb
    except ImportError:
        missing.append("chromadb")
    try:
        import fastapi
    except ImportError:
        missing.append("fastapi")
    return missing

# ── Run directly ──────────────────────────────────────────────────────
if __name__ == "__main__":
    device_summary()
    
    missing = check_dependencies()
    if missing:
        print("\n⚠️  Missing dependencies:")
        for pkg in missing:
            print(f"   - {pkg}")
    else:
        print("\n✅ All core dependencies installed")
