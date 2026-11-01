"""SigLIP 2 zero-shot animal-type and breed recommendation (stage 2 of the breed plan).

Prompt texts come from data/prompt_catalog.json and data/breed_catalog.json.
Their text embeddings are computed once with the already loaded SigLIP 2 model and
kept in memory, so classifying a stored 1152-dimensional image vector needs no GPU.
Scores are sigmoid(cos * exp(logit_scale) + logit_bias); they are internal values,
not calibrated probabilities, and are never part of the public result.
Breed groups are ranked by image logit plus a shelter-label prior (data/breed_prior.json).
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import threading
import time

import numpy as np
import tokenizers
import torch
import transformers

import prompt_catalog as pc
from siglip2_service import SIGLIP2_EMBEDDING_DIM, get_siglip2_service


logger = logging.getLogger(__name__)

TEXT_BATCH_SIZE = 128
NORM_TOLERANCE = 1e-3
GROUP_SCORES = ("best_member", "group_prototype")
# Classes that plan §9.3 aggregates with max over their sub-prompts (the "plan" aggregation).
PLAN_MAX_CLASSES = ("CAT_KOREAN_DSH", "DOG_MIXED", "CAT_MIXED")


def sigmoid(logit: float) -> float:
    return 1.0 / (1.0 + math.exp(-logit))


class AnimalTypeResult:
    """Animal-type prediction for one image vector.

    Not a dataclass on purpose: Flask serializes dataclasses whole, which would expose the internal scores.
    Callers choose public_dict() or internal_dict().
    """

    def __init__(self, ranked: list[tuple[str, float]], meta: dict) -> None:
        self.ranked = ranked
        self.meta = meta

    @property
    def predicted(self) -> str:
        return self.ranked[0][0]

    def public_dict(self) -> dict:
        return {
            "ai_predicted_animal_type": self.predicted,
            "animal_type_candidates": [animal_type for animal_type, _ in self.ranked],
        }

    def internal_dict(self) -> dict:
        return {
            "ai_predicted_animal_type": self.predicted,
            "animal_type_logits": {animal_type: round(logit, 4) for animal_type, logit in self.ranked},
            "animal_type_scores": {animal_type: round(sigmoid(logit), 6) for animal_type, logit in self.ranked},
            **self.meta,
        }


class BreedRecommendation:
    """Top breed groups for one image vector and a user-confirmed animal type (not a dataclass, see AnimalTypeResult)."""

    def __init__(self, animal_type: str, status: str, items: list[dict], meta: dict) -> None:
        self.animal_type = animal_type
        self.status = status
        self.items = items
        self.meta = meta

    def public_dict(self) -> dict:
        return {
            "animal_type": self.animal_type,
            "status": self.status,
            "breed_recommendations": [
                {
                    "rank": item["rank"],
                    "breed_code": item["breed_code"],
                    "breed_group_code": item["breed_group_code"],
                    "name_ko": item["name_ko"],
                    "status": "predicted",
                }
                for item in self.items
            ],
        }

    def internal_dict(self) -> dict:
        top = self.items[0] if self.items else None
        return {
            "ai_predicted_breed_code": top["breed_code"] if top else None,
            "ai_breed_score": top["score"] if top else None,
            "ai_breed_status": self.status,
            "ai_breed_recommendations": self.items,
            **self.meta,
        }


class BreedClassifier:
    """Zero-shot classifier built on the shared SigLIP 2 service."""

    def __init__(
        self,
        service=None,
        breed_catalog: dict | None = None,
        prompt_catalog: dict | None = None,
        *,
        breed_template_set: str | None = None,
        animal_type_template_set: str | None = None,
        normalization: str | None = None,
        aggregation: str | None = None,
        group_score: str = "best_member",
        group_prior_weight: float | None = None,
        breed_prior: dict | None = None,
    ) -> None:
        self.service = service or get_siglip2_service()
        started = time.perf_counter()
        self.breed_catalog = breed_catalog or pc.load_json(pc.BREED_CATALOG_PATH)
        self.prompt_catalog = copy.deepcopy(prompt_catalog or pc.load_json(pc.PROMPT_CATALOG_PATH))

        errors = pc.check_prompt_catalog(self.prompt_catalog, self.breed_catalog)
        if errors:
            raise ValueError(f"Prompt catalog is not valid: {errors[:5]}")

        revision = getattr(self.service.model.config, "_commit_hash", None)
        if revision != self.prompt_catalog["model"]["revision"]:
            raise RuntimeError(
                "SigLIP 2 weights differ from the prompt catalog: "
                f"loaded={revision} expected={self.prompt_catalog['model']['revision']}"
            )

        aggregation_spec = self.prompt_catalog["aggregation"]
        self.aggregation = aggregation or aggregation_spec["breed"]
        self.animal_type_aggregation = aggregation_spec["animal_type"]
        self.topk = aggregation_spec["topk"]
        self.group_score = group_score
        if self.aggregation not in pc.BREED_AGGREGATIONS:
            raise ValueError(f"aggregation must be one of {pc.BREED_AGGREGATIONS}")
        if self.group_score not in GROUP_SCORES:
            raise ValueError(f"group_score must be one of {GROUP_SCORES}")
        prior_spec = aggregation_spec["group_prior"]
        self.group_prior_weight = prior_spec["weight"] if group_prior_weight is None else group_prior_weight
        self.group_prior_alpha = prior_spec["smoothing_alpha"]

        self.texts = pc.build_prompt_texts(
            self.breed_catalog,
            self.prompt_catalog,
            breed_template_set,
            animal_type_template_set,
            normalization,
        )
        self.template_sets = {
            "breed": breed_template_set or self.prompt_catalog["templates"]["breed"]["default"],
            "animal_type": animal_type_template_set or self.prompt_catalog["templates"]["animal_type"]["default"],
        }
        self.breed_codes = {animal_type: [] for animal_type in pc.BREED_ANIMAL_TYPES}
        for code, spec in self.texts["breeds"].items():
            self.breed_codes[spec["animal_type"]].append(code)
        # Checked before the GPU work so that a stale prior file fails fast.
        self._set_group_prior(breed_prior or pc.load_json(pc.BREED_PRIOR_PATH))

        model = self.service.model
        self.logit_scale = float(model.logit_scale.detach().float().exp())
        self.logit_bias = float(model.logit_bias.detach().float())

        unique_texts = sorted(
            {text for spec in self.texts["breeds"].values() for item in spec["names"] for text in item["texts"]}
            | {text for spec in self.texts["animal_types"].values() for item in spec["names"] for text in item["texts"]}
        )
        vectors = dict(zip(unique_texts, self._encode_texts(unique_texts)))

        self.animal_type_names = {
            animal_type: self._name_vectors(spec["names"], vectors)
            for animal_type, spec in self.texts["animal_types"].items()
        }
        self.breed_names = {}
        self.breed_prototypes = {}
        for code, spec in self.texts["breeds"].items():
            name_vectors = self._name_vectors(spec["names"], vectors)
            self.breed_names[code] = name_vectors
            self.breed_prototypes[code] = self._normalize(name_vectors.mean(axis=0))

        self.text_count = len(unique_texts)
        self.text_cache_key = self._cache_key()
        self.build_seconds = round(time.perf_counter() - started, 3)
        logger.info(
            "Breed classifier ready: prompt_catalog=%s breed_mapping=%s texts=%d aggregation=%s cache_key=%s build=%.2fs",
            self.prompt_catalog["prompt_catalog_version"],
            self.prompt_catalog["breed_mapping_version"],
            self.text_count,
            self.aggregation,
            self.text_cache_key,
            self.build_seconds,
        )

    @staticmethod
    def _normalize(vector: np.ndarray) -> np.ndarray:
        return (vector / np.linalg.norm(vector)).astype(np.float32)

    def _encode_texts(self, texts: list[str]) -> np.ndarray:
        """Encode texts exactly as the model was trained: lowercase, padded to 64 tokens, no attention mask."""
        processor = self.service.processor
        max_length = self.prompt_catalog["text"]["max_length"]
        lengths = [len(ids) for ids in processor.tokenizer(texts)["input_ids"]]
        too_long = [text for text, length in zip(texts, lengths) if length > max_length]
        if too_long:
            raise ValueError(f"{len(too_long)} prompts exceed {max_length} tokens, e.g. {too_long[0]!r}")

        batches = []
        for start in range(0, len(texts), TEXT_BATCH_SIZE):
            inputs = processor(
                text=texts[start:start + TEXT_BATCH_SIZE],
                padding="max_length",
                max_length=max_length,
                truncation=True,
                return_tensors="pt",
            )
            with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.float16):
                features = self.service.model.get_text_features(input_ids=inputs["input_ids"].to(self.service.device))
            features = torch.nn.functional.normalize(features.float(), p=2, dim=-1)
            batches.append(features.cpu().numpy().astype(np.float32, copy=False))
        result = np.concatenate(batches)
        if result.shape != (len(texts), SIGLIP2_EMBEDDING_DIM) or not np.isfinite(result).all():
            raise ValueError("Unexpected SigLIP 2 text embeddings")
        return result

    def _name_vectors(self, names: list[dict], vectors: dict[str, np.ndarray]) -> np.ndarray:
        """One vector per name: the normalized mean of its template embeddings."""
        return np.stack([self._normalize(np.mean([vectors[text] for text in item["texts"]], axis=0)) for item in names])

    def _set_group_prior(self, breed_prior: dict, check_counts_pin: bool = True) -> None:
        """Per ranked group: weight * log((count + alpha) / (total + alpha * groups)) within the animal type."""
        errors = pc.check_breed_prior(breed_prior, self.prompt_catalog, self.breed_catalog, check_counts_pin)
        if errors:
            raise ValueError(f"Breed prior is not valid: {errors[:5]}")
        self.breed_prior = breed_prior
        self.group_prior = {
            animal_type: pc.group_log_prior(
                breed_prior["counts"][animal_type],
                sorted({self.texts["breeds"][code]["group"] for code in codes}),
                self.group_prior_alpha,
                self.group_prior_weight,
            )
            for animal_type, codes in self.breed_codes.items()
        }

    def with_group_prior(self, breed_prior: dict) -> BreedClassifier:
        """For evaluation only: a copy that shares the text vectors but scores with other (unpinned) prior counts."""
        clone = copy.copy(self)
        clone._set_group_prior(breed_prior, check_counts_pin=False)
        return clone

    def _cache_key(self) -> str:
        payload = {
            "model": self.prompt_catalog["model"],
            "prompt_catalog_version": self.prompt_catalog["prompt_catalog_version"],
            "prompt_catalog_sha256": hashlib.sha256(
                json.dumps(self.prompt_catalog, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "breed_mapping_version": self.prompt_catalog["breed_mapping_version"],
            "breed_source_sha256": self.prompt_catalog["breed_source_sha256"],
            "template_sets": self.template_sets,
            "normalization": self.texts["normalization"],
            "transformers": transformers.__version__,
            "tokenizers": tokenizers.__version__,
            "torch": torch.__version__,
            "dtype": "float16",
            "max_length": self.prompt_catalog["text"]["max_length"],
            "batch_size": TEXT_BATCH_SIZE,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def info(self) -> dict:
        return {
            "prompt_catalog_version": self.prompt_catalog["prompt_catalog_version"],
            "breed_mapping_version": self.prompt_catalog["breed_mapping_version"],
            "model_revision": self.prompt_catalog["model"]["revision"],
            "text_cache_key": self.text_cache_key,
            "text_count": self.text_count,
            "breed_classes": {animal_type: len(codes) for animal_type, codes in self.breed_codes.items()},
            "aggregation": self.aggregation,
            "group_score": self.group_score,
            "breed_prior_version": self.breed_prior["breed_prior_version"],
            "group_prior_weight": self.group_prior_weight,
            "template_sets": self.template_sets,
            "normalization": self.texts["normalization"],
            "build_seconds": self.build_seconds,
        }

    def _meta(self) -> dict:
        return {
            "prompt_catalog_version": self.prompt_catalog["prompt_catalog_version"],
            "breed_mapping_version": self.prompt_catalog["breed_mapping_version"],
            "breed_prior_version": self.breed_prior["breed_prior_version"],
            "text_cache_key": self.text_cache_key,
            "aggregation": self.aggregation,
        }

    @staticmethod
    def _as_unit_vector(embedding) -> np.ndarray:
        if not isinstance(embedding, (list, tuple, np.ndarray)):
            raise ValueError("embedding must be a list, tuple or numpy array; parse stored vectors first")
        vector = np.asarray(embedding, dtype=np.float32)
        if vector.shape != (SIGLIP2_EMBEDDING_DIM,):
            raise ValueError(f"embedding must have shape ({SIGLIP2_EMBEDDING_DIM},), got {vector.shape}")
        if not np.isfinite(vector).all():
            raise ValueError("embedding contains NaN or Inf")
        norm = float(np.linalg.norm(vector))
        if abs(norm - 1.0) > NORM_TOLERANCE:
            raise ValueError(f"embedding must be L2-normalized, got norm {norm:.4f}")
        return vector / norm

    def _logits(self, vectors: np.ndarray, image: np.ndarray) -> np.ndarray:
        return (vectors @ image) * self.logit_scale + self.logit_bias

    def _aggregate(self, method: str, name_logits: np.ndarray) -> float:
        if method == "max":
            return float(name_logits.max())
        if method == "mean":
            return float(name_logits.mean())
        if method == "topk_mean":
            return float(np.sort(name_logits)[::-1][: self.topk].mean())
        if method == "log_mean_exp":
            peak = float(name_logits.max())
            return peak + math.log(float(np.exp(name_logits - peak).mean()))
        raise ValueError(f"unknown aggregation {method!r}")

    def _class_logit(self, code: str, image: np.ndarray) -> float:
        if self.aggregation == "prototype":
            return float(self._logits(self.breed_prototypes[code][None, :], image)[0])
        method = self.aggregation
        if method == "plan":
            method = "max" if code in PLAN_MAX_CLASSES else "topk_mean"
        return self._aggregate(method, self._logits(self.breed_names[code], image))

    def classify_animal_type(self, embedding) -> AnimalTypeResult:
        """Rank dog, cat and other for an L2-normalized SigLIP 2 image vector."""
        image = self._as_unit_vector(embedding)
        logits = {
            animal_type: self._aggregate(self.animal_type_aggregation, self._logits(names, image))
            for animal_type, names in self.animal_type_names.items()
        }
        ranked = sorted(logits.items(), key=lambda pair: pair[1], reverse=True)
        return AnimalTypeResult(ranked=ranked, meta={**self._meta(), "aggregation": self.animal_type_aggregation})

    def recommend_breeds(self, embedding, animal_type: str, top_k: int | None = None) -> BreedRecommendation:
        """Return the top breed groups for a user-confirmed animal type ('other' has no breeds)."""
        image = self._as_unit_vector(embedding)
        if animal_type not in pc.ANIMAL_TYPES:
            raise ValueError(f"animal_type must be one of {pc.ANIMAL_TYPES}")
        if animal_type == "other":
            return BreedRecommendation(animal_type=animal_type, status="not_applicable", items=[], meta=self._meta())

        if top_k is None:
            top_k = self.prompt_catalog["aggregation"]["top_k"]
        codes = self.breed_codes[animal_type]
        groups = {code: self.texts["breeds"][code]["group"] for code in codes}
        if not 1 <= top_k <= len(set(groups.values())):
            raise ValueError("top_k is out of range")

        class_logits = {code: self._class_logit(code, image) for code in codes}
        members = {}
        for code in sorted(codes, key=lambda key: class_logits[key], reverse=True):
            members.setdefault(groups[code], []).append(code)

        if self.group_score == "group_prototype":
            group_logits = {
                group: float(self._logits(self._normalize(np.mean([self.breed_prototypes[c] for c in group_codes], axis=0))[None, :], image)[0])
                for group, group_codes in members.items()
            }
        else:
            group_logits = {group: class_logits[group_codes[0]] for group, group_codes in members.items()}

        prior = self.group_prior[animal_type]
        rank_scores = {group: logit + prior[group] for group, logit in group_logits.items()}
        ranked_groups = sorted(rank_scores, key=lambda group: rank_scores[group], reverse=True)[:top_k]
        items = []
        for rank, group in enumerate(ranked_groups, start=1):
            best = members[group][0]
            items.append(
                {
                    "rank": rank,
                    "breed_code": best,
                    "breed_group_code": group,
                    "name_ko": self.texts["breeds"][best]["name_ko"],
                    "logit": round(group_logits[group], 4),
                    "score": round(sigmoid(group_logits[group]), 6),
                    "prior": round(prior[group], 4),
                    "rank_score": round(rank_scores[group], 4),
                    "members": [{"breed_code": code, "logit": round(class_logits[code], 4)} for code in members[group]],
                }
            )
        return BreedRecommendation(animal_type=animal_type, status="predicted", items=items, meta=self._meta())


_classifier: BreedClassifier | None = None
_classifier_error: Exception | None = None
_classifier_lock = threading.Lock()


def get_breed_classifier() -> BreedClassifier:
    """Return the process-local classifier, building it once even under concurrent first calls.

    A failed build is remembered and raised again without re-encoding; fix the data files and restart the process.
    """
    global _classifier, _classifier_error
    if _classifier is None:
        with _classifier_lock:
            if _classifier is None:
                if _classifier_error is not None:
                    raise RuntimeError("Breed classifier failed to build earlier") from _classifier_error
                try:
                    _classifier = BreedClassifier()
                except Exception as error:
                    _classifier_error = error
                    raise
    return _classifier


def get_breed_classifier_status() -> dict:
    """State of the process-local classifier for health checks; never builds it."""
    if _classifier is not None:
        return {"ready": True, **_classifier.info()}
    if _classifier_error is not None:
        # Only the exception type: health is public, and messages can carry server paths.
        return {"ready": False, "error": type(_classifier_error).__name__}
    return {"ready": False, "error": None}
