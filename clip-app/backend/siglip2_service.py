"""SigLIP 2 image-only embedding service.

This module is intentionally separate from the legacy CLIPService so the
768-dimensional SigLIP 1 search path remains available for rollback.
The weights are pinned to one Hugging Face revision (SIGLIP2_MODEL_REVISION).
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from dotenv import load_dotenv
from transformers import AutoModel, AutoProcessor


logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")

SIGLIP2_MODEL_NAME = os.getenv(
    "SIGLIP2_MODEL_NAME",
    "google/siglip2-so400m-patch16-384",
)
# Same commit as data/prompt_catalog.json, so stored image vectors and prompt vectors share one set of weights.
SIGLIP2_MODEL_REVISION = os.getenv(
    "SIGLIP2_MODEL_REVISION",
    "dd658faac399427308559e2c3ac1e99cbe43845d",
)
SIGLIP2_EMBEDDING_DIM = 1152


class SigLIP2Service:
    """Generate normalized image-only SigLIP 2 embeddings on CUDA."""

    def __init__(self) -> None:
        if not torch.cuda.is_available():
            raise RuntimeError(
                "SigLIP 2 requires CUDA. "
                "Run the WSL2 CUDA verification before starting this service."
            )

        self.device = torch.device("cuda")
        self.model_name = SIGLIP2_MODEL_NAME
        self.revision = SIGLIP2_MODEL_REVISION

        logger.info("Loading SigLIP 2 model: %s (revision %s)", self.model_name, self.revision)
        logger.info("Using device: %s", self.device)

        self.model = AutoModel.from_pretrained(
            self.model_name,
            revision=self.revision,
            torch_dtype=torch.float16,
            low_cpu_mem_usage=True,
        ).to(self.device)
        self.processor = AutoProcessor.from_pretrained(self.model_name, revision=self.revision)
        self.model.eval()

        logger.info(
            "SigLIP 2 model loaded: model=%s revision=%s dtype=%s device=%s",
            self.model_name,
            self.revision,
            torch.float16,
            self.device,
        )

    def generate_image_embedding(self, image_path: str | Path) -> np.ndarray:
        """Return one L2-normalized image-only embedding as float32."""
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {path}")

        try:
            image = Image.open(path).convert("RGB")
        except Exception as exc:
            raise ValueError(f"Failed to open image: {path}") from exc

        return self.generate_image_embedding_from_image(image)

    def generate_image_embedding_from_image(self, image: Image.Image) -> np.ndarray:
        """Return an embedding from an already downloaded PIL image."""
        inputs = self.processor(images=image, return_tensors="pt")
        inputs = {
            key: value.to(self.device)
            for key, value in inputs.items()
        }

        with torch.inference_mode(), torch.autocast(
            device_type="cuda",
            dtype=torch.float16,
        ):
            image_features = self.model.get_image_features(**inputs)

        embedding = torch.nn.functional.normalize(
            image_features.float(),
            p=2,
            dim=-1,
        ).flatten()

        result = embedding.cpu().numpy().astype(np.float32, copy=False)
        if result.shape != (SIGLIP2_EMBEDDING_DIM,):
            raise ValueError(
                "Unexpected SigLIP 2 embedding dimension: "
                f"expected={SIGLIP2_EMBEDDING_DIM}, actual={result.shape[0]}"
            )
        if not np.isfinite(result).all():
            raise ValueError("SigLIP 2 embedding contains NaN or Inf")

        return result

    def warmup(self, image_path: str | Path, runs: int = 3) -> None:
        """Warm up the fixed-shape inference path before benchmarking."""
        if runs < 1:
            return

        for _ in range(runs):
            self.generate_image_embedding(image_path)
        torch.cuda.synchronize()


@lru_cache(maxsize=1)
def get_siglip2_service() -> SigLIP2Service:
    """Return the process-local SigLIP 2 singleton."""
    return SigLIP2Service()
