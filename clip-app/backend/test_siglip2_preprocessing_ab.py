"""Compare raw and Pillow contrast-normalized SigLIP 2 embeddings."""

from __future__ import annotations

import os

import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from siglip2_service import get_siglip2_service


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
IMAGE_DIR = Path(os.environ.get("LOCAL_IMAGE_DIR") or Path(__file__).resolve().parent / "Local images")


def summarize(
    values: list[float],
    suffix: str = "",
) -> dict[str, float | None]:
    if not values:
        return {
            f"mean{suffix}": None,
            f"p50{suffix}": None,
            f"p95{suffix}": None,
        }
    return {
        f"mean{suffix}": float(np.mean(values)),
        f"p50{suffix}": float(np.percentile(values, 50)),
        f"p95{suffix}": float(np.percentile(values, 95)),
    }


def main() -> None:
    image_paths = sorted(
        path
        for path in IMAGE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )
    service = get_siglip2_service()
    if image_paths:
        service.warmup(image_paths[0], runs=1)

    raw_times: list[float] = []
    enhanced_times: list[float] = []
    cosine_scores: list[float] = []
    failures: list[str] = []
    dimensions: set[int] = set()
    finite_results: list[bool] = []
    raw_norms: list[float] = []
    enhanced_norms: list[float] = []

    for image_path in image_paths:
        try:
            image = Image.open(image_path).convert("RGB")
            enhanced_image = ImageOps.autocontrast(image)

            raw_start = time.perf_counter()
            raw_embedding = service.generate_image_embedding_from_image(image)
            raw_times.append((time.perf_counter() - raw_start) * 1000)

            enhanced_start = time.perf_counter()
            enhanced_embedding = service.generate_image_embedding_from_image(
                enhanced_image
            )
            enhanced_times.append((time.perf_counter() - enhanced_start) * 1000)

            dimensions.update(
                [raw_embedding.shape[0], enhanced_embedding.shape[0]]
            )
            finite_results.extend(
                [
                    bool(np.isfinite(raw_embedding).all()),
                    bool(np.isfinite(enhanced_embedding).all()),
                ]
            )
            raw_norms.append(float(np.linalg.norm(raw_embedding)))
            enhanced_norms.append(float(np.linalg.norm(enhanced_embedding)))
            cosine_scores.append(
                float(np.dot(raw_embedding, enhanced_embedding))
            )
        except Exception as error:
            failures.append(f"{image_path.name}: {type(error).__name__}: {error}")

    print(
        {
            "image_directory": str(IMAGE_DIR),
            "image_count": len(image_paths),
            "processed_count": len(raw_times),
            "failure_count": len(failures),
            "failures": failures,
            "dimensions": sorted(dimensions),
            "all_finite": all(finite_results) if finite_results else False,
            "raw_norm_min": min(raw_norms) if raw_norms else None,
            "raw_norm_max": max(raw_norms) if raw_norms else None,
            "enhanced_norm_min": min(enhanced_norms) if enhanced_norms else None,
            "enhanced_norm_max": max(enhanced_norms) if enhanced_norms else None,
            "raw_timing": summarize(raw_times, "_ms"),
            "enhanced_timing": summarize(enhanced_times, "_ms"),
            "raw_vs_enhanced_cosine": summarize(cosine_scores),
        }
    )


if __name__ == "__main__":
    main()
