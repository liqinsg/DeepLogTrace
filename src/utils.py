"""
DeepLogTrace — Device & GPU Utilities
Optimized for Apple Silicon M6 Unified Memory
"""

import torch
import sys

def get_device():
    """Return best available device: MPS > CPU"""
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")

def device_summary():
    """Print M6 acceleration status"""
    print("=" * 50)
    print("DeepLogTrace — Hardware Acceleration Status")
    print("=" * 50)
    print(f"  PyTorch version:     {torch.__version__}")
    print(f"  MPS available:       {torch.backends.mps.is_available()}")
    print(f"  MPS built:           {torch.backends.mps.is_built()}")

    try:
        import mlx.core as mx
        print(f"  MLX device:          {mx.default_device()}")
    except ImportError:
        print("  MLX:                 Not installed")

    print(f"  Active device:       {get_device()}")
    print("=" * 50)

if __name__ == "__main__":
    device_summary()
