"""Benchmark the default SigLIP 2 FP16 inference path."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from siglip2_service import get_siglip2_service


IMAGE_DIR = Path(os.environ.get("LOCAL_IMAGE_DIR") or Path(__file__).resolve().parent / "Local images")
WARMUP_RUNS = 10
MEASURED_RUNS = 30


def percentile(values: list[float], value: float) -> float:
    return float(np.percentile(values, value))


def main() -> None:
    image_paths = sorted(
        path
        for path in IMAGE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in {
            ".jpg",
            ".jpeg",
            ".png",
            ".webp",
            ".bmp",
        }
    )
    if not image_paths:
        raise FileNotFoundError(f"No supported images found in {IMAGE_DIR}")

    image_path = image_paths[0]
    service = get_siglip2_service()
    image = Image.open(image_path).convert("RGB")

    for _ in range(WARMUP_RUNS):
        inputs = service.processor(images=image, return_tensors="pt")
        inputs = {
            key: value.to(service.device)
            for key, value in inputs.items()
        }
        with torch.inference_mode(), torch.autocast(
            device_type="cuda",
            dtype=torch.float16,
        ):
            features = service.model.get_image_features(**inputs)
            features = torch.nn.functional.normalize(
                features.float(),
                p=2,
                dim=-1,
            )
        _ = features.cpu().numpy()
    torch.cuda.synchronize()

    torch.cuda.reset_peak_memory_stats()
    preprocessing_times: list[float] = []
    gpu_times: list[float] = []
    cpu_conversion_times: list[float] = []
    end_to_end_times: list[float] = []
    final_vector = None

    for _ in range(MEASURED_RUNS):
        end_to_end_start = time.perf_counter()
        preprocessing_start = time.perf_counter()
        inputs = service.processor(images=image, return_tensors="pt")
        inputs = {
            key: value.to(service.device)
            for key, value in inputs.items()
        }
        preprocessing_times.append(
            (time.perf_counter() - preprocessing_start) * 1000
        )

        gpu_start = torch.cuda.Event(enable_timing=True)
        gpu_end = torch.cuda.Event(enable_timing=True)
        gpu_start.record()
        with torch.inference_mode(), torch.autocast(
            device_type="cuda",
            dtype=torch.float16,
        ):
            features = service.model.get_image_features(**inputs)
            features = torch.nn.functional.normalize(
                features.float(),
                p=2,
                dim=-1,
            )
        gpu_end.record()
        gpu_end.synchronize()
        gpu_times.append(gpu_start.elapsed_time(gpu_end))

        cpu_start = time.perf_counter()
        final_vector = features.detach().float().cpu().numpy().reshape(-1)
        cpu_conversion_times.append(
            (time.perf_counter() - cpu_start) * 1000
        )
        end_to_end_times.append(
            (time.perf_counter() - end_to_end_start) * 1000
        )

    print(
        {
            "image": str(image_path),
            "dimension": int(final_vector.shape[0]),
            "finite": bool(np.isfinite(final_vector).all()),
            "norm": float(np.linalg.norm(final_vector)),
            "warmup_runs": WARMUP_RUNS,
            "measured_runs": MEASURED_RUNS,
            "preprocessing_ms": {
                "p50": percentile(preprocessing_times, 50),
                "p95": percentile(preprocessing_times, 95),
            },
            "gpu_inference_ms": {
                "p50": percentile(gpu_times, 50),
                "p95": percentile(gpu_times, 95),
            },
            "cpu_conversion_ms": {
                "p50": percentile(cpu_conversion_times, 50),
                "p95": percentile(cpu_conversion_times, 95),
            },
            "end_to_end_embedding_ms": {
                "p50": percentile(end_to_end_times, 50),
                "p95": percentile(end_to_end_times, 95),
            },
            "peak_gpu_memory_mb": torch.cuda.max_memory_allocated() / 1024**2,
        }
    )


if __name__ == "__main__":
    main()
