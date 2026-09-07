"""Generate image_embedding_2 for a small popfile2 backfill test."""

import logging
import os
import traceback
from datetime import datetime, timezone
from io import BytesIO

import numpy as np
import requests
import torch
from dotenv import load_dotenv
from PIL import Image
from supabase import Client, create_client
from transformers import AutoModel, AutoProcessor


TABLE_NAME = "api_animal_data_siglip_b_16_384px"
BACKFILL_LIMIT = 5
EXPECTED_DIMENSION = 768

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def load_configuration() -> tuple[Client, str]:
    """Load environment variables and initialize the Supabase client."""
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    model_name = os.getenv("MODEL_NAME", "google/siglip-base-patch16-384")

    if not supabase_url or not supabase_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in .env")

    return create_client(supabase_url, supabase_key), model_name


def load_model(model_name: str) -> tuple[AutoProcessor, AutoModel, str]:
    """Load the configured SigLIP model using the project's existing settings."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    logger.info("Loading model: %s", model_name)
    logger.info("Using device: %s", device)

    processor = AutoProcessor.from_pretrained(model_name)
    model = AutoModel.from_pretrained(
        model_name,
        torch_dtype=torch.float32,
    ).to(device)
    model.eval()
    logger.info("Model loaded successfully.")
    return processor, model, device


def fetch_backfill_rows(supabase: Client) -> list[dict]:
    """Fetch up to five pending rows that have a popfile2 URL."""
    response = (
        supabase.table(TABLE_NAME)
        .select("desertionno, popfile2, image_embedding_2_status")
        .eq("image_embedding_2_status", "pending")
        .not_.is_("popfile2", "null")
        .order("db_created_at", desc=False)
        .limit(BACKFILL_LIMIT)
        .execute()
    )
    rows = response.data or []
    logger.info("Selected %d pending popfile2 rows.", len(rows))
    return rows


def generate_embedding(
    image_url: str,
    processor: AutoProcessor,
    model: AutoModel,
    device: str,
) -> list[float]:
    """Download an image and generate an L2-normalized 768D embedding."""
    logger.info("Downloading popfile2: %s", image_url)
    response = requests.get(image_url, timeout=30)
    response.raise_for_status()

    with Image.open(BytesIO(response.content)) as image:
        image = image.convert("RGB")

    inputs = processor(images=image, return_tensors="pt")
    inputs = {key: value.to(device) for key, value in inputs.items()}

    with torch.no_grad():
        image_features = model.get_image_features(**inputs)
        normalized_features = torch.nn.functional.normalize(
            image_features,
            p=2,
            dim=-1,
        )

    embedding = normalized_features.cpu().numpy().flatten()
    dimension = len(embedding)
    norm = float(np.linalg.norm(embedding))
    logger.info("Embedding validation: dimension=%d, L2 norm=%.8f", dimension, norm)

    if dimension != EXPECTED_DIMENSION:
        raise ValueError(
            f"Expected embedding dimension {EXPECTED_DIMENSION}, got {dimension}"
        )
    if not np.isfinite(embedding).all():
        raise ValueError("Embedding contains non-finite values")
    if not np.isclose(norm, 1.0, atol=1e-5):
        raise ValueError(f"Expected L2 norm close to 1.0, got {norm}")

    return embedding.tolist()


def update_success(
    supabase: Client,
    desertionno: str,
    embedding: list[float],
) -> None:
    """Persist a successful embedding and clear any previous error."""
    supabase.table(TABLE_NAME).update(
        {
            "image_embedding_2": embedding,
            "image_embedding_2_status": "completed",
            "image_embedding_2_error": None,
            "image_embedding_2_created_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("desertionno", desertionno).execute()


def update_failure(supabase: Client, desertionno: str, error: Exception) -> None:
    """Persist a failed status and a concise error reason."""
    error_message = f"{type(error).__name__}: {error}"
    supabase.table(TABLE_NAME).update(
        {
            "image_embedding_2_status": "failed",
            "image_embedding_2_error": error_message[:2000],
        }
    ).eq("desertionno", desertionno).execute()


def main() -> None:
    supabase, model_name = load_configuration()
    rows = fetch_backfill_rows(supabase)
    if not rows:
        logger.warning("No pending rows with popfile2 were found.")
        return

    processor, model, device = load_model(model_name)
    completed_count = 0
    failed_count = 0

    for row in rows:
        desertionno = row["desertionno"]
        image_url = row.get("popfile2")
        logger.info("Processing desertionno=%s", desertionno)

        try:
            embedding = generate_embedding(image_url, processor, model, device)
            update_success(supabase, desertionno, embedding)
            completed_count += 1
            logger.info("SUCCESS desertionno=%s status=completed", desertionno)
        except Exception as error:
            failed_count += 1
            logger.error(
                "FAILED desertionno=%s error=%s",
                desertionno,
                error,
            )
            logger.debug(traceback.format_exc())
            try:
                update_failure(supabase, desertionno, error)
                logger.info("Recorded failure status for desertionno=%s", desertionno)
            except Exception:
                logger.exception(
                    "Could not record failed status for desertionno=%s",
                    desertionno,
                )

    logger.info(
        "Backfill summary: selected=%d completed=%d failed=%d",
        len(rows),
        completed_count,
        failed_count,
    )


if __name__ == "__main__":
    main()
