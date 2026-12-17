"""Standalone SigLIP 2 GPU image-embedding verification."""

from __future__ import annotations

import os

import argparse
import time
from pathlib import Path

import numpy as np

from siglip2_service import get_siglip2_service


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_IMAGE = Path(os.environ.get("LOCAL_IMAGE_DIR") or BACKEND_DIR / "Local images") / "푸들.png"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify SigLIP 2 CUDA image embedding generation.",
    )
    parser.add_argument(
        "--image",
        type=Path,
        default=DEFAULT_IMAGE,
        help=f"Image path (default: {DEFAULT_IMAGE})",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=3,
        help="Number of warmup runs before the measured run.",
    )
    args = parser.parse_args()

    service = get_siglip2_service()
    print(f"model={service.model_name}")
    print(f"device={service.device}")
    print(f"image={args.image}")

    service.warmup(args.image, runs=args.warmup)

    start = time.perf_counter()
    embedding = service.generate_image_embedding(args.image)
    elapsed_ms = (time.perf_counter() - start) * 1000

    print(f"dimension={embedding.shape[0]}")
    print(f"finite={bool(np.isfinite(embedding).all())}")
    print(f"norm={float(np.linalg.norm(embedding)):.8f}")
    print(f"elapsed_ms={elapsed_ms:.2f}")


if __name__ == "__main__":
    main()
