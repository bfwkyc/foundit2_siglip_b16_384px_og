"""모델 교체 전(SigLIP 1)·후(SigLIP 2)를 같은 시험으로 비교한다 (2026-11-07). 읽기 전용(DB 읽기, GPU).

"옛 서비스의 실제 정확도"가 아니라 "옛 모델을 같은 방식으로 썼다면"의 모델 대 모델 비교다. 옛 서비스에는 품종 맞히기가 없었다.

비교 대상: 공공 테이블에서 두 모델의 숫자(벡터)가 모두 있는 기존 행(2026-11-07 기준 1,234마리).
- 같은 동물 찾기: 한 동물의 사진 a로 검색해 같은 동물의 사진 b가 몇 위에 나오는지. 임계값 없이 순위만 본다.
- 품종 맞히기: 같은 문장 목록·같은 점수 계산·같은 정답(보호소 품종 묶음)·같은 보호소 빈도 prior(교차 적합).
  운영 분류기(breed_classifier.py)는 SigLIP 2 전용이라, 같은 수식의 점수 계산을 여기에 따로 두고 SigLIP 2에서 운영 분류기와
  결과가 같은지 확인한 뒤 SigLIP 1에 쓴다.
- 참고: 같은 GPU·같은 사진의 처리 시간과 모델 크기, 정답을 아는 로컬 사진 19장.

실행 (WSL, GPU):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend && source .venv/bin/activate
    python model_swap_compare.py --out "<결과 폴더>"                 # 전체
    python model_swap_compare.py --out "<결과 폴더>" --part retrieval --limit-rows 100   # 일부로 빠르게
    python model_swap_compare.py --out "<결과 폴더>" --validate-rpc 10     # 실제 검색 RPC와 같은 순서인지 확인(읽기)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

import breed_eval_metrics as metrics
import prompt_catalog as pc

logger = logging.getLogger("model_swap_compare")

SEED = 20261101
BOOTSTRAP_ROUNDS = 1000
RECALL_KS = (1, 5, 20, 50)
NEAR_DUPLICATE_COS = 0.99
DISTINCT_COS = 0.95
PUBLIC_TABLE = "api_animal_data_siglip_b_16_384px"
DB_PAGE_SIZE = 200
SEARCH_LABEL = {"dog": "개", "cat": "고양이"}
MAJORITY_GROUPS = ("DOG_MIXED", "CAT_KOREAN_DSH", "CAT_MIXED")
SIGLIP1_NAME = "google/siglip-base-patch16-384"
PROMPT_SETS = ("pets", "typed")                     # 문장 틀 세트(운영 카탈로그의 두 세트)
SCORER_SETS = ("pets", "typed", "draft")            # draft = 2단계 측정 전 '이전 기본 설정'(breed_classifier_eval.variant_configs의 previous_default)
PRIOR_MODES = ("on", "off")
# (문장 세트, 보호소 빈도). draft는 이전 기본 설정이 보호소 빈도를 쓰지 않으므로 끔만 잰다.
CONFIGS = (("pets", "on"), ("pets", "off"), ("typed", "on"), ("typed", "off"), ("draft", "off"))
CONFIG_TITLE = {
    "pets": "표준 문장(pets, 문장 틀만 표준)",
    "typed": "운영 문장(typed, SigLIP 2로 고른 것)",
    "draft": "이전 기본 설정(draft: 표준 문장, 토종 4종 추천 대상, mixed-breed cat 켬 — 2단계 측정 전 값)",
}
MODELS = ("siglip1", "siglip2")
MODEL_LABEL = {"siglip1": "SigLIP 1(교체 전)", "siglip2": "SigLIP 2(교체 후)"}
SPLIT_LEGEND = {
    "all": "두 사진이 모두 있는 모든 동물",
    "distinct_both_le_0.99": "두 모델 모두에서 같은 동물의 두 사진 코사인이 0.99 이하인 동물(쉬운 문제를 뺀 주 결과)",
    "distinct_both_le_0.95": "두 모델 모두에서 0.95 이하인 동물(더 엄격한 구간)",
    "below_own_median_both": "각 모델 자신의 중앙값 이하인 동물(모델마다 코사인 크기가 달라 각자 자기 기준으로 자른 구간)",
    "near_duplicate_either_gt_0.99": "어느 한 모델에서라도 0.99를 넘는 동물(거의 같은 사진)",
    "dog_*, cat_*": "같은 구간을 개·고양이로 나눈 것(_all은 전체, _distinct는 0.99 이하)",
}
FAIRNESS_NOTES = [
    "문장 틀만 표준(`pets`)이다. 품종 이름 목록·보조 문구·집계 방식(prototype)·축종 판별 문장은 운영 설정이고, 이것들은 SigLIP 2로 측정해 같은 공공 행(2단계 평가의 996행, 이번 비교 행에 포함)에서 골랐다. 그래서 `pets`도 `typed`도 SigLIP 2에 유리할 수 있다.",
    "그 영향을 줄이려고 측정 전 초안 설정(`draft`: 표준 문장, 보호소 빈도 끔, 토종 4종 추천 대상, mixed-breed cat 켬)도 같이 잰다. 집계 방식과 축종 판별 문장은 초안에도 그대로라 그 영향은 남는다.",
    "기존 공공 동물 중 두 모델의 숫자가 모두 있는 동물만 비교한다(새로 받은 동물은 옛 모델 숫자가 없다).",
    "보호소 사진 기준이다. 사용자가 직접 찍은 사진 기준은 재지 못했다.",
    "정답은 보호소가 입력한 품종 묶음이라 잡음이 있다.",
    "같은 동물의 사진 2장이 거의 같으면 두 모델 모두 점수가 높게 나온다(천장 효과). 그래서 그런 동물을 뺀 구간을 주 결과로 쓴다.",
    "이미지 숫자는 저장된 값 그대로다(옛 모델은 fp32, 새 모델은 운영 방식 fp16). 옛 모델의 문장 숫자는 옛 서비스의 문장 경로(fp32)가 아니라 운영과 같은 fp16 autocast로 만들었다. fp32 문장 숫자로 다시 잰 값은 따로 표로 둔다.",
    "비교 행은 서비스 후보보다 적어 실제보다 쉬운 문제이고, 같은 동물 찾기에서 정답 동물은 질의 사진을 뺀 사진 한 장만 남아 실제 검색보다 정답에 불리하다. 절대값이 아니라 두 모델의 차이를 본다.",
    "두 모델의 코사인은 크기를 직접 비교할 수 없다. 구간 분할은 각 모델의 코사인으로 각각 자른다.",
    "같은 동물에 대한 두 모델의 결과는 독립이 아니다. 모델별 구간을 겹쳐 보고 판단하지 말고 '차이'의 짝 구간을 본다. 비교 항목이 많아 구간이 0을 벗어난 것이 한두 개는 우연일 수 있다.",
    "이것은 '옛 서비스의 실제 정확도'가 아니라 '옛 모델을 같은 방식으로 썼다면'의 모델 대 모델 비교다. 옛 서비스에는 품종 맞히기가 없었다.",
]


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·GPU 없음, test_model_swap_compare.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def parse_vector(value) -> np.ndarray | None:
    """PostgREST가 돌려주는 vector(문자열 '[...]' 또는 리스트)를 float32 배열로."""
    if value is None:
        return None
    return np.asarray(json.loads(value) if isinstance(value, str) else value, dtype=np.float32)


def unit(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    return (vector / (norm if norm > 0 else 1.0)).astype(np.float32)


def unit_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


def fold_of(row: dict) -> int:
    """보호소 빈도를 두 쪽으로 나누는 해시(운영 평가 도구와 같은 규칙)."""
    return int(hashlib.sha256(str(row["id"]).encode("utf-8")).hexdigest(), 16) % 2


class Corpus:
    """검색 후보 전체(행마다 사진 1·2 벡터). 두 사진 중 큰 유사도를 쓴다(검색 RPC와 같다)."""

    def __init__(self, ids: list[str], types: list[str], v1: np.ndarray, v2: np.ndarray | None, has2: np.ndarray):
        self.ids = np.array([str(i) for i in ids])
        self.types = np.array([t or "" for t in types])
        self.v1 = unit_rows(np.asarray(v1, dtype=np.float32))
        self.has2 = np.asarray(has2, dtype=bool)
        v2 = np.zeros_like(self.v1) if v2 is None else np.asarray(v2, dtype=np.float32)
        self.v2 = unit_rows(v2)
        self.type_index = {t: np.nonzero(self.types == t)[0] for t in set(self.types.tolist())}

    def scores(self, query: np.ndarray, exclude: tuple[int, int] | None = None) -> np.ndarray:
        """질의와 각 행의 유사도. exclude=(행 번호, 사진 번호)면 그 행은 질의가 나온 사진을 빼고 나머지 사진으로만 잰다."""
        s1 = self.v1 @ query
        s2 = np.where(self.has2, self.v2 @ query, -np.inf)
        best = np.maximum(s1, s2)
        if exclude is not None:
            i, slot = exclude
            best[i] = s2[i] if slot == 1 else s1[i]
        return best

    def target_rank(self, scores: np.ndarray, row_index: int) -> float:
        """같은 축종 행 중 row_index 행의 순위(1부터). 순서는 (유사도 내림차순, 번호 오름차순)이다."""
        idx = self.type_index[self.types[row_index]]
        sc = scores[idx]
        target = scores[row_index]
        better = (sc > target) | ((sc == target) & (self.ids[idx] < self.ids[row_index]))
        return float(1 + better.sum())

    def ordered_ids(self, scores: np.ndarray, animal_type: str) -> list[str]:
        idx = self.type_index.get(animal_type, np.array([], dtype=int))
        order = np.lexsort((self.ids[idx], -scores[idx]))
        return [str(self.ids[j]) for j in idx[order]]


def retrieval_queries(corpus: Corpus, row_indices: list[int]) -> list[dict]:
    """각 행의 사진 1·2를 질의로, 같은 행의 다른 사진을 정답으로 한 순위."""
    out = []
    for i in row_indices:
        for slot, query in ((1, corpus.v1[i]), (2, corpus.v2[i])):
            scores = corpus.scores(query, (i, slot))
            out.append({"row": i, "slot": slot, "rank": corpus.target_rank(scores, i), "type": str(corpus.types[i])})
    return out


def pair_cosines(corpus: Corpus, row_indices: list[int]) -> dict[int, float]:
    return {i: float(corpus.v1[i] @ corpus.v2[i]) for i in row_indices}


def split_rows(row_indices: list[int], types: dict[int, str], cos1: dict[int, float], cos2: dict[int, float]) -> dict[str, list[int]]:
    """분할: 전체 / 두 모델 모두에서 두 사진이 거의 같지 않은 행(주 결과) / 더 엄격한 구간 / 거의 같은 행 / 개·고양이."""
    distinct = [i for i in row_indices if cos1[i] <= NEAR_DUPLICATE_COS and cos2[i] <= NEAR_DUPLICATE_COS]
    strict = [i for i in row_indices if cos1[i] <= DISTINCT_COS and cos2[i] <= DISTINCT_COS]
    near = [i for i in row_indices if cos1[i] > NEAR_DUPLICATE_COS or cos2[i] > NEAR_DUPLICATE_COS]
    splits = {
        "all": list(row_indices),
        "distinct_both_le_0.99": distinct,
        "distinct_both_le_0.95": strict,
        "near_duplicate_either_gt_0.99": near,
    }
    if row_indices:   # 코사인 크기가 모델마다 다르므로 각 모델 자신의 중앙값으로 자른 구간(크기에 의존하지 않는 확인용)
        median1 = float(np.median([cos1[i] for i in row_indices]))
        median2 = float(np.median([cos2[i] for i in row_indices]))
        splits["below_own_median_both"] = [i for i in row_indices if cos1[i] <= median1 and cos2[i] <= median2]
    else:
        splits["below_own_median_both"] = []
    for animal_type in ("dog", "cat"):
        splits[f"{animal_type}_all"] = [i for i in row_indices if types[i] == animal_type]
        splits[f"{animal_type}_distinct"] = [i for i in distinct if types[i] == animal_type]
    return splits


def retrieval_summary(queries: list[dict]) -> dict:
    ranks = [q["rank"] for q in queries]
    return {
        "queries": len(ranks),
        **{f"recall@{k}": None if (v := metrics.recall_at_k(ranks, k)) is None else round(v, 4) for k in RECALL_KS},
        "mrr": None if (m := metrics.mrr(ranks)) is None else round(m, 4),
        "median_rank": metrics.median_rank(ranks),
    }


def per_row_metric(queries: list[dict], rows: list[int], metric: str) -> dict[int, float]:
    """행마다 두 질의의 평균(recall@k 또는 mrr)."""
    by_row: dict[int, list[float]] = {}
    for q in queries:
        by_row.setdefault(q["row"], []).append(q["rank"])
    wanted = set(rows)
    result = {}
    for row, ranks in by_row.items():
        if row not in wanted:
            continue
        if metric == "mrr":
            result[row] = float(metrics.mrr(ranks))
        else:
            result[row] = float(metrics.recall_at_k(ranks, int(metric.split("@")[1])))
    return result


def retrieval_paired_diff(queries1: list[dict], queries2: list[dict], rows: list[int], metric: str, rng: np.random.Generator) -> dict | None:
    """SigLIP 2 − SigLIP 1의 행 단위 짝 부트스트랩(95% 구간)."""
    a = per_row_metric(queries2, rows, metric)
    b = per_row_metric(queries1, rows, metric)
    keys = sorted(set(a) & set(b))
    result = metrics.paired_bootstrap_diff([a[k] for k in keys], [b[k] for k in keys], rng, BOOTSTRAP_ROUNDS)
    if result is None:
        return None
    mean, (low, high) = result
    return {"rows": len(keys), "diff": round(mean, 4), "ci": [round(low, 4), round(high, 4)]}


class ZeroShotScorer:
    """운영 BreedClassifier와 같은 수식의 제로샷 품종 점수 계산(prototype 집계). 모델 호출 없이 문장 벡터를 받아 쓴다."""

    def __init__(self, texts: dict, vectors: dict[str, np.ndarray], logit_scale: float, logit_bias: float, spec: dict):
        if spec["breed"] != "prototype":
            raise ValueError("이 비교는 운영 설정(prototype 집계)만 지원한다")
        self.scale = float(logit_scale)
        self.bias = float(logit_bias)
        self.animal_type_aggregation = spec["animal_type"]
        self.topk = spec["topk"]
        self.breed_codes = {t: [] for t in pc.BREED_ANIMAL_TYPES}
        for code, item in texts["breeds"].items():
            self.breed_codes[item["animal_type"]].append(code)
        self.groups = {code: item["group"] for code, item in texts["breeds"].items()}
        self.animal_type_names = {t: self._name_vectors(s["names"], vectors) for t, s in texts["animal_types"].items()}
        self.breed_prototypes = {}
        for code, item in texts["breeds"].items():
            names = self._name_vectors(item["names"], vectors)
            self.breed_prototypes[code] = self._normalize(names.mean(axis=0))
        self.groups_by_type = {t: sorted({self.groups[c] for c in codes}) for t, codes in self.breed_codes.items()}

    @staticmethod
    def _normalize(vector: np.ndarray) -> np.ndarray:
        return (vector / np.linalg.norm(vector)).astype(np.float32)

    def _name_vectors(self, names: list[dict], vectors: dict[str, np.ndarray]) -> np.ndarray:
        return np.stack([self._normalize(np.mean([vectors[text] for text in item["texts"]], axis=0)) for item in names])

    def _logits(self, matrix: np.ndarray, image: np.ndarray) -> np.ndarray:
        return (matrix @ image) * self.scale + self.bias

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

    def animal_type(self, image: np.ndarray) -> list[tuple[str, float]]:
        logits = {t: self._aggregate(self.animal_type_aggregation, self._logits(names, image)) for t, names in self.animal_type_names.items()}
        return sorted(logits.items(), key=lambda pair: pair[1], reverse=True)

    def recommend_groups(self, image: np.ndarray, animal_type: str, prior: dict[str, float], top_k: int) -> list[str]:
        codes = self.breed_codes[animal_type]
        class_logits = {code: float(self._logits(self.breed_prototypes[code][None, :], image)[0]) for code in codes}
        members: dict[str, list[str]] = {}
        for code in sorted(codes, key=lambda key: class_logits[key], reverse=True):
            members.setdefault(self.groups[code], []).append(code)
        group_logits = {group: class_logits[group_codes[0]] for group, group_codes in members.items()}
        rank_scores = {group: logit + prior[group] for group, logit in group_logits.items()}
        return sorted(rank_scores, key=lambda group: rank_scores[group], reverse=True)[:top_k]


def fold_counts(labeled_rows: list[dict]) -> dict[int, dict[str, Counter]]:
    """쪽마다, 다른 쪽 행으로만 센 축종별 묶음 개수(보호소 빈도 교차 적합)."""
    out = {}
    for fold in (0, 1):
        counts = {t: Counter() for t in pc.ANIMAL_TYPES}
        for row in labeled_rows:
            if fold_of(row) != fold and row["animal_type"] in counts:
                counts[row["animal_type"]][row["group"]] += 1
        out[fold] = counts
    return out


def fold_priors(counts: dict[int, dict[str, Counter]], groups_by_type: dict[str, list[str]], alpha: float, weight: float) -> dict[int, dict[str, dict[str, float]]]:
    return {
        fold: {t: pc.group_log_prior(dict(by_type[t]), groups_by_type[t], alpha, weight) for t in pc.BREED_ANIMAL_TYPES}
        for fold, by_type in counts.items()
    }


def predict_rows(scorer: ZeroShotScorer, labeled_rows: list[dict], priors: dict, key: str) -> list[dict]:
    """행마다 축종 예측과, 정답 묶음이 AI 추천 대상이면 상위 5 묶음."""
    predictions = []
    for row in labeled_rows:
        image = unit(row[key][0])
        item = {"id": row["id"], "type_true": row["animal_type"], "type_pred": scorer.animal_type(image)[0][0], "group": row["group"]}
        if row["animal_type"] in pc.BREED_ANIMAL_TYPES and row["group"] in scorer.groups_by_type[row["animal_type"]]:
            item["groups"] = scorer.recommend_groups(image, row["animal_type"], priors[fold_of(row)][row["animal_type"]], 5)
        predictions.append(item)
    return predictions


def hit(prediction: dict, k: int) -> float:
    return float(prediction["group"] in prediction["groups"][:k])


def accuracy_table(predictions: list[dict]) -> dict:
    scored = [p for p in predictions if "groups" in p]
    subsets = {
        "all": scored,
        "dog": [p for p in scored if p["type_true"] == "dog"],
        "cat": [p for p in scored if p["type_true"] == "cat"],
        "specific": [p for p in scored if p["group"] not in MAJORITY_GROUPS],
        "majority": [p for p in scored if p["group"] in MAJORITY_GROUPS],
        "dog_specific": [p for p in scored if p["type_true"] == "dog" and p["group"] not in MAJORITY_GROUPS],
        "cat_specific": [p for p in scored if p["type_true"] == "cat" and p["group"] not in MAJORITY_GROUPS],
    }
    table = {}
    for name, items in subsets.items():
        entry = {"n": len(items)}
        for k in (1, 3, 5):
            successes = int(sum(hit(p, k) for p in items))
            interval = metrics.wilson_interval(successes, len(items))
            entry[f"top{k}"] = round(successes / len(items), 4) if items else None
            entry[f"top{k}_ci"] = [round(interval[0], 4), round(interval[1], 4)] if interval else None
        table[name] = entry
    type_rows = [p for p in predictions if p["type_true"] in pc.ANIMAL_TYPES]
    table["type_accuracy"] = round(sum(p["type_pred"] == p["type_true"] for p in type_rows) / len(type_rows), 4) if type_rows else None
    table["rows"] = len(predictions)
    table["scored_rows"] = len(scored)
    return table


def paired_hit_diff(predictions2: list[dict], predictions1: list[dict], k: int, rng: np.random.Generator, subset: str = "all") -> dict | None:
    """SigLIP 2 − SigLIP 1의 상위 k 적중 차이(같은 행끼리 짝 부트스트랩 95% 구간)."""
    b = {p["id"]: p for p in predictions1 if "groups" in p}
    pairs = []
    for p in predictions2:
        if "groups" not in p or p["id"] not in b:
            continue
        if subset == "dog" and p["type_true"] != "dog":
            continue
        if subset == "cat" and p["type_true"] != "cat":
            continue
        if subset == "specific" and p["group"] in MAJORITY_GROUPS:
            continue
        pairs.append((hit(p, k), hit(b[p["id"]], k)))
    if not pairs:
        return None
    result = metrics.paired_bootstrap_diff([x for x, _ in pairs], [y for _, y in pairs], rng, BOOTSTRAP_ROUNDS)
    mean, (low, high) = result
    return {"rows": len(pairs), "diff": round(mean, 4), "ci": [round(low, 4), round(high, 4)]}


def frequency_baseline(labeled_rows: list[dict], counts: dict[int, dict[str, Counter]], groups_by_type: dict[str, list[str]]) -> dict:
    """모델 없이 '많이 나온 묶음 순서'로 추천했을 때의 상위 1·3 적중(다른 쪽 행의 빈도, 교차 적합).

    모델 표와 같은 행·같은 묶음만 쓴다: 정답이 AI 추천 대상 묶음인 행만 채점하고, 순위에도 추천 대상 묶음만 넣는다."""
    out = {}
    for animal_type in pc.BREED_ANIMAL_TYPES:
        hits1, hits3, n = 0, 0, 0
        eligible = set(groups_by_type[animal_type])
        for row in labeled_rows:
            if row["animal_type"] != animal_type or row["group"] not in eligible:
                continue
            ranked = [group for group, _ in counts[fold_of(row)][animal_type].most_common() if group in eligible]
            n += 1
            hits1 += row["group"] in ranked[:1]
            hits3 += row["group"] in ranked[:3]
        out[animal_type] = {"n": n, "top1": round(hits1 / n, 4) if n else None, "top3": round(hits3 / n, 4) if n else None}
    return out


def unique_texts(texts: dict) -> list[str]:
    """운영 분류기와 같은 순서(정렬한 중복 없는 문장 목록)."""
    return sorted(
        {text for item in texts["breeds"].values() for name in item["names"] for text in name["texts"]}
        | {text for item in texts["animal_types"].values() for name in item["names"] for text in name["texts"]}
    )


# ----------------------------------------------------------------------------------------------
# 입출력 (DB·GPU)
# ----------------------------------------------------------------------------------------------
def get_client():
    import breed_classifier_eval as ev

    return ev.supabase_client()


def load_rows(breed_catalog: dict, limit_rows: int | None = None) -> list[dict]:
    """두 모델의 사진 1 벡터가 모두 있는 공공 행."""
    client = get_client()
    group_by_source = {entry["source_code"]: entry["normalized_breed_group_code"] for entry in breed_catalog["entries"]}
    columns = "desertionno, kindcd, upkindcd, image_embedding, image_embedding_2, image_embedding_siglip2, image_embedding_2_siglip2"
    rows, start = [], 0
    while True:
        page = (
            client.table(PUBLIC_TABLE).select(columns)
            .not_.is_("image_embedding", "null").not_.is_("image_embedding_siglip2", "null")
            .order("desertionno").range(start, start + DB_PAGE_SIZE - 1).execute().data
        ) or []
        for r in page:
            rows.append(
                {
                    "id": str(r["desertionno"]),
                    "kindcd": r["kindcd"],
                    "animal_type": pc.UPKIND_TO_ANIMAL_TYPE.get(r["upkindcd"]),
                    "group": group_by_source.get(r["kindcd"]),
                    "s1": [parse_vector(r["image_embedding"]), parse_vector(r.get("image_embedding_2"))],
                    "s2": [parse_vector(r["image_embedding_siglip2"]), parse_vector(r.get("image_embedding_2_siglip2"))],
                }
            )
        if len(page) < DB_PAGE_SIZE or (limit_rows and len(rows) >= limit_rows):
            break
        start += DB_PAGE_SIZE
    if limit_rows:
        rows = rows[:limit_rows]
    logger.info("Loaded %d rows with both SigLIP 1 and SigLIP 2 vectors", len(rows))
    return rows


def build_corpus(rows: list[dict], key: str) -> Corpus:
    dim = rows[0][key][0].shape[0]
    v1 = np.stack([r[key][0] for r in rows])
    v2 = np.stack([r[key][1] if r[key][1] is not None else np.zeros(dim, dtype=np.float32) for r in rows])
    has2 = np.array([r[key][1] is not None for r in rows])
    return Corpus([r["id"] for r in rows], [r["animal_type"] or "" for r in rows], v1, v2, has2)


def run_retrieval(rows: list[dict]) -> dict:
    started = time.perf_counter()
    corpora = {"siglip1": build_corpus(rows, "s1"), "siglip2": build_corpus(rows, "s2")}
    row_indices = [i for i, r in enumerate(rows) if r["animal_type"] in SEARCH_LABEL and r["s1"][1] is not None and r["s2"][1] is not None]
    types = {i: rows[i]["animal_type"] for i in row_indices}
    cos = {m: pair_cosines(corpora[m], row_indices) for m in MODELS}
    splits = split_rows(row_indices, types, cos["siglip1"], cos["siglip2"])
    queries = {m: retrieval_queries(corpora[m], row_indices) for m in MODELS}
    rng = np.random.default_rng(SEED)
    result = {"rows_with_two_photos": len(row_indices), "splits": {}}
    for name, split_indices in splits.items():
        wanted = set(split_indices)
        entry = {"rows": len(split_indices), "models": {}, "paired_diff": {}}
        for m in MODELS:
            entry["models"][m] = retrieval_summary([q for q in queries[m] if q["row"] in wanted])
        for metric in ("recall@1", "recall@5", "recall@20", "mrr"):
            entry["paired_diff"][metric] = retrieval_paired_diff(queries["siglip1"], queries["siglip2"], split_indices, metric, rng)
        result["splits"][name] = entry
    result["pair_cosine_mean"] = {m: round(float(np.mean(list(cos[m].values()))), 4) for m in MODELS}   # 모델이 달라 크기를 직접 비교할 수 없는 참고 값
    result["rows_with_photo2"] = {m: int(corpora[m].has2.sum()) for m in MODELS}
    result["elapsed_seconds"] = round(time.perf_counter() - started, 2)
    return result


def load_siglip1():
    """옛 모델(SigLIP 1)을 GPU에 올린다. (모델, processor, 장치, revision)."""
    import torch
    from transformers import AutoModel, AutoProcessor

    device = torch.device("cuda")
    processor = AutoProcessor.from_pretrained(SIGLIP1_NAME)
    model = AutoModel.from_pretrained(SIGLIP1_NAME).to(device)
    model.eval()
    return {"model": model, "processor": processor, "device": device, "revision": getattr(model.config, "_commit_hash", None)}


def encode_texts(bundle, texts: list[str], max_length: int, batch_size: int, fp16: bool = True) -> np.ndarray:
    """운영과 같은 방식: 소문자(이미 정규화됨), 64토큰으로 채움, 마스크 없음, fp16 autocast, 길이 1로 정규화.

    fp16=False는 옛 모델(fp32 가중치)의 문장 숫자를 autocast 없이 만들어 정밀도 영향만 확인하는 용도다."""
    import torch

    processor, model, device = bundle["processor"], bundle["model"], bundle["device"]
    lengths = [len(ids) for ids in processor.tokenizer(texts)["input_ids"]]
    if any(length > max_length for length in lengths):
        raise ValueError("문장이 최대 길이를 넘는다")
    batches = []
    for start in range(0, len(texts), batch_size):
        inputs = processor(text=texts[start:start + batch_size], padding="max_length", max_length=max_length, truncation=True, return_tensors="pt")
        with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.float16, enabled=fp16):
            features = model.get_text_features(input_ids=inputs["input_ids"].to(device))
        features = torch.nn.functional.normalize(features.float(), p=2, dim=-1)
        batches.append(features.cpu().numpy().astype(np.float32, copy=False))
    return np.concatenate(batches)


def siglip1_image_vector(bundle, image) -> np.ndarray:
    import torch

    inputs = bundle["processor"](images=image, return_tensors="pt")
    with torch.inference_mode():
        features = bundle["model"].get_image_features(pixel_values=inputs["pixel_values"].to(bundle["device"]))
    return torch.nn.functional.normalize(features.float(), p=2, dim=-1).flatten().cpu().numpy().astype(np.float32)


def build_scorer(bundle, breed_catalog: dict, prompt_catalog: dict, prompt_set: str, batch_size: int, fp16: bool = True) -> ZeroShotScorer:
    texts = pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set=prompt_set)
    listed = unique_texts(texts)
    vectors = dict(zip(listed, encode_texts(bundle, listed, prompt_catalog["text"]["max_length"], batch_size, fp16=fp16)))
    model = bundle["model"]
    scale = float(model.logit_scale.detach().float().exp())
    bias = float(model.logit_bias.detach().float())
    return ZeroShotScorer(texts, vectors, scale, bias, prompt_catalog["aggregation"])


def siglip2_bundle(service):
    return {"model": service.model, "processor": service.processor, "device": service.device, "revision": getattr(service.model.config, "_commit_hash", None)}


def parity_with_production(service, breed_catalog: dict, labeled_rows: list[dict], scorer: ZeroShotScorer, alpha: float, weight: float) -> dict:
    """SigLIP 2에서 이 파일의 점수 계산이 운영 분류기와 모든 행에서 같은 결과인지 본다(상위 3 묶음, 축종)."""
    import breed_classifier_eval as ev
    from breed_classifier import BreedClassifier

    production = BreedClassifier(service=service, breed_catalog=breed_catalog)
    class_rows = [{"desertionno": r["id"], "animal_type": r["animal_type"], "group": r["group"]} for r in labeled_rows]
    classifiers = ev.fold_classifiers(production, class_rows)
    priors = fold_priors(fold_counts(labeled_rows), scorer.groups_by_type, alpha, weight)
    mismatches, compared, type_mismatches = [], 0, 0
    for row in labeled_rows:
        image = unit(row["s2"][0])
        classifier = classifiers[fold_of(row)]
        if classifier.classify_animal_type(row["s2"][0]).predicted != scorer.animal_type(image)[0][0]:
            type_mismatches += 1
        if row["animal_type"] in pc.BREED_ANIMAL_TYPES:
            mine = scorer.recommend_groups(image, row["animal_type"], priors[fold_of(row)][row["animal_type"]], 3)
            real = [item["breed_group_code"] for item in classifier.recommend_breeds(row["s2"][0], row["animal_type"], top_k=3).items]
            compared += 1
            if mine != real:
                mismatches.append({"id": row["id"], "mine": mine, "production": real})
    return {"compared": compared, "mismatched": len(mismatches), "type_mismatched": type_mismatches, "examples": mismatches[:5],
            "all_equal": not mismatches and type_mismatches == 0}


def run_breed(rows: list[dict], service, siglip1, breed_catalog: dict, prompt_catalog: dict, check_parity: bool = True) -> dict:
    import breed_classifier_eval as ev
    from breed_classifier import TEXT_BATCH_SIZE

    started = time.perf_counter()
    labeled = [r for r in rows if r["group"] and r["animal_type"] in pc.ANIMAL_TYPES]
    spec = prompt_catalog["aggregation"]
    alpha, weight = spec["group_prior"]["smoothing_alpha"], spec["group_prior"]["weight"]
    bundles = {"siglip1": siglip1, "siglip2": siglip2_bundle(service)}
    keys = {"siglip1": "s1", "siglip2": "s2"}
    counts = fold_counts(labeled)
    result = {"labeled_rows": len(labeled), "configs": {}, "parity": None}
    # draft = 2단계 보고서의 '이전 기본 설정'. 그 정의가 바뀌면 이 비교의 뜻도 바뀌므로 멈춘다.
    overrides, edits = {name: (o, e) for name, o, e in ev.variant_configs()}["previous_default"]
    if overrides != {"breed_template_set": "pets", "group_prior_weight": 0.0}:
        raise RuntimeError(f"previous_default 정의가 달라졌다: {overrides}")
    draft_breed, draft_prompt = ev.apply_edits(breed_catalog, prompt_catalog, edits)
    catalogs = {"pets": (breed_catalog, prompt_catalog, "pets"), "typed": (breed_catalog, prompt_catalog, "typed"), "draft": (draft_breed, draft_prompt, "pets")}
    scorers = {}
    for scorer_set in SCORER_SETS:
        for m in MODELS:
            breed_c, prompt_c, template_set = catalogs[scorer_set]
            scorers[(m, scorer_set)] = build_scorer(bundles[m], breed_c, prompt_c, template_set, TEXT_BATCH_SIZE)
    groups_by_type = scorers[("siglip2", "typed")].groups_by_type
    if check_parity:
        result["parity"] = parity_with_production(service, breed_catalog, labeled, scorers[("siglip2", "typed")], alpha, weight)
        if not result["parity"]["all_equal"]:
            logger.error("점수 계산이 운영 분류기와 다르다: %s", result["parity"])
            result["parity_failed"] = True
            return result
    result["configs"] = breed_configs(scorers, labeled, counts, alpha, weight, keys)
    result["frequency_baseline"] = frequency_baseline(labeled, counts, groups_by_type)
    # 민감도: 옛 모델의 문장 숫자를 fp32(옛 서비스의 문장 경로와 같은 정밀도)로 만들어 다시 잰다
    fp32 = {}
    for prompt_set in PROMPT_SETS:
        scorer32 = build_scorer(siglip1, breed_catalog, prompt_catalog, prompt_set, TEXT_BATCH_SIZE, fp16=False)
        priors = fold_priors(counts, scorer32.groups_by_type, alpha, weight)
        fp32[f"{prompt_set}_prior_on"] = accuracy_table(predict_rows(scorer32, labeled, priors, "s1"))
    result["siglip1_fp32_text"] = fp32
    result["elapsed_seconds"] = round(time.perf_counter() - started, 2)
    return result


def breed_configs(scorers: dict, labeled: list[dict], counts: dict, alpha: float, weight: float, keys: dict[str, str], configs: tuple = CONFIGS) -> dict:
    """(문장 세트, prior 켬/끔) 조합마다 두 모델의 정확도표와 짝 부트스트랩 차이. scorers[(모델, 문장 세트)]."""
    rng = np.random.default_rng(SEED)
    results = {}
    subsets = ("all", "dog", "cat", "specific")
    for prompt_set, prior_mode in configs:
        groups_by_type = scorers[("siglip2", prompt_set)].groups_by_type   # 두 모델이 같은 문장 목록을 쓰므로 묶음 목록도 같다
        priors = fold_priors(counts, groups_by_type, alpha, weight if prior_mode == "on" else 0.0)
        predictions = {m: predict_rows(scorers[(m, prompt_set)], labeled, priors, keys[m]) for m in MODELS}
        results[f"{prompt_set}_prior_{prior_mode}"] = {
            "models": {m: accuracy_table(predictions[m]) for m in MODELS},
            "paired_diff_top3": {s: paired_hit_diff(predictions["siglip2"], predictions["siglip1"], 3, rng, s) for s in subsets},
            "paired_diff_top1": {s: paired_hit_diff(predictions["siglip2"], predictions["siglip1"], 1, rng, s) for s in subsets},
        }
    return results


def run_extras(service, siglip1, breed_catalog: dict, prompt_catalog: dict) -> dict:
    """참고: 같은 GPU·같은 사진의 처리 시간과 모델 크기, 정답을 아는 로컬 사진."""
    import torch
    from PIL import Image

    import breed_classifier_eval as ev
    from breed_classifier import TEXT_BATCH_SIZE

    bundles = {"siglip1": siglip1, "siglip2": siglip2_bundle(service)}
    paths = [os.path.join(ev.LOCAL_IMAGES_DIR, name) for name in sorted(ev.LOCAL_LABELS)]
    images = [Image.open(path).convert("RGB") for path in paths]
    out = {"models": {}, "local_photos": {"n": len(images), "configs": {}}}
    deployed_autocast = {"siglip1": False, "siglip2": True}   # 옛 서비스: fp32 가중치·autocast 없음 / 지금 서비스: fp16 가중치·autocast 켬
    for m, bundle in bundles.items():
        model = bundle["model"]
        inputs = [bundle["processor"](images=image, return_tensors="pt")["pixel_values"].to(bundle["device"]) for image in images[:8]]
        timing = {}
        for label, use_autocast in (("autocast_on", True), ("autocast_off", False)):
            for pixel in inputs[:3]:
                with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.float16, enabled=use_autocast):
                    model.get_image_features(pixel_values=pixel)
            torch.cuda.synchronize()
            start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
            times = []
            for _ in range(10):
                for pixel in inputs:
                    start.record()
                    with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.float16, enabled=use_autocast):
                        model.get_image_features(pixel_values=pixel)
                    end.record()
                    torch.cuda.synchronize()
                    times.append(start.elapsed_time(end))
            timing[f"{label}_ms_mean"] = round(float(np.mean(times)), 2)
            timing[f"{label}_ms_median"] = round(float(np.median(times)), 2)
        deployed = "autocast_on" if deployed_autocast[m] else "autocast_off"
        timing["as_deployed_ms_mean"] = timing[f"{deployed}_ms_mean"]
        timing["as_deployed_ms_median"] = timing[f"{deployed}_ms_median"]
        out["models"][m] = {
            "parameters_total_millions": round(sum(p.numel() for p in model.parameters()) / 1e6, 1),
            "parameters_vision_millions": round(sum(p.numel() for p in model.vision_model.parameters()) / 1e6, 1),
            "weights_dtype": str(next(model.parameters()).dtype).replace("torch.", ""),
            "image_forward_ms": timing,
            "revision": bundle["revision"],
        }
    # 옛 모델의 문장 숫자를 운영 방식(fp16 autocast)으로 만든 것이 정밀도 때문에 불리하지 않았는지: fp32와의 코사인
    texts = unique_texts(pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set="pets"))
    max_length = prompt_catalog["text"]["max_length"]
    half = encode_texts(siglip1, texts, max_length, TEXT_BATCH_SIZE, fp16=True)
    full = encode_texts(siglip1, texts, max_length, TEXT_BATCH_SIZE, fp16=False)
    cosines = (half * full).sum(axis=1)
    out["siglip1_text_precision"] = {"texts": len(texts), "cosine_min": round(float(cosines.min()), 6), "cosine_mean": round(float(cosines.mean()), 6)}
    spec = prompt_catalog["aggregation"]
    alpha, weight = spec["group_prior"]["smoothing_alpha"], spec["group_prior"]["weight"]
    prior_file = pc.load_json(pc.BREED_PRIOR_PATH)
    vectors = {"siglip1": [siglip1_image_vector(siglip1, image) for image in images],
               "siglip2": [service.generate_image_embedding_from_image(image) for image in images]}
    for prompt_set in PROMPT_SETS:
        for m, bundle in bundles.items():
            scorer = build_scorer(bundle, breed_catalog, prompt_catalog, prompt_set, TEXT_BATCH_SIZE)
            priors = {t: pc.group_log_prior(prior_file["counts"][t], scorer.groups_by_type[t], alpha, weight) for t in pc.BREED_ANIMAL_TYPES}
            top1 = top3 = 0
            for name, vector in zip(sorted(ev.LOCAL_LABELS), vectors[m]):
                accepted = ev.LOCAL_LABELS[name]
                animal_type = "dog" if accepted[0].startswith("DOG_") else "cat"
                groups = scorer.recommend_groups(unit(vector), animal_type, priors[animal_type], 3)
                top1 += any(group in groups[:1] for group in accepted)
                top3 += any(group in groups[:3] for group in accepted)
            out["local_photos"]["configs"].setdefault(f"{prompt_set}_prior_on", {})[m] = {"top1": int(top1), "top3": int(top3), "n": len(images)}
    return out


def validate_rpc(rows: list[dict], count: int) -> dict:
    """numpy 검색(질의 자신 포함)이 실제 검색 RPC(읽기 호출만)와 같은 순서·같은 유사도인지 본다. 두 모델 모두.

    서비스 객체(clip_service)를 만들지 않는다: 그 생성자가 저장소 버킷이 없으면 만들 수 있어서 읽기 전용이 아니다.
    호출 인자와 쪽 단위 받기(유사도 내림차순, desertionno)는 운영 검색 함수(search_public_api_by_embedding_siglip2)와 같다."""
    from rpc_paging import DEFAULT_PAGE_SIZE, fetch_all_pages

    corpora = {"siglip1": build_corpus(rows, "s1"), "siglip2": build_corpus(rows, "s2")}
    key = {"siglip1": "s1", "siglip2": "s2"}
    rpc_name = {"siglip1": "match_api_animal_data_siglip_b_16_384px", "siglip2": "match_api_animal_data_siglip2"}
    ids = set(corpora["siglip2"].ids.tolist())
    candidates = [i for i, r in enumerate(rows) if r["animal_type"] in SEARCH_LABEL]
    chosen = random.Random(SEED).sample(candidates, min(count, len(candidates)))
    client = get_client()
    page_size = int(os.getenv("SUPABASE_API_MAX_ROWS", str(DEFAULT_PAGE_SIZE)))

    def rpc_rows(name: str, params: dict) -> list:
        def fetch_page(start: int, end: int):
            return client.rpc(name, params).order("similarity", desc=True).order("desertionno").range(start, end).execute().data

        return fetch_all_pages(fetch_page, params["match_count"], page_size)

    checks = {m: [] for m in MODELS}
    for i in chosen:
        animal_type = rows[i]["animal_type"]
        for m in MODELS:
            vector = [float(x) for x in rows[i][key[m]][0]]
            mine_scores = corpora[m].scores(corpora[m].v1[i])
            mine_ids = corpora[m].ordered_ids(mine_scores, animal_type)
            params = {"query_embedding": vector, "match_threshold": -1.0, "match_count": 100000,
                      "p_org_name_prefix": None, "p_animal_type": SEARCH_LABEL[animal_type]}
            if m == "siglip1":
                params["embedding_dim"] = 768
            real = [r for r in rpc_rows(rpc_name[m], params) if str(r["desertionno"]) in ids]   # 새로 받은 행(옛 모델 숫자 없음)은 비교에서 뺀다
            real_ids = [str(r["desertionno"]) for r in real]
            top = min(50, len(real_ids), len(mine_ids))
            by_id = {str(r["desertionno"]): float(r["similarity"]) for r in real}
            index = {str(corpora[m].ids[j]): j for j in range(len(corpora[m].ids))}
            max_diff = max((abs(by_id[x] - float(mine_scores[index[x]])) for x in mine_ids[:top] if x in by_id), default=0.0)
            checks[m].append({"row": rows[i]["id"], "type": animal_type, "real_count": len(real_ids), "numpy_count": len(mine_ids),
                              "same_set": set(real_ids) == set(mine_ids), "same_top50_order": real_ids[:top] == mine_ids[:top],
                              "max_similarity_diff_top50": round(max_diff, 6)})
    ok = all(c["same_set"] and c["same_top50_order"] and c["max_similarity_diff_top50"] < 1e-3 for m in MODELS for c in checks[m])
    return {"queries": len(chosen), "all_equal": ok, "checks": checks}


# ----------------------------------------------------------------------------------------------
# 요약 글
# ----------------------------------------------------------------------------------------------
def fmt(value, digits: int = 3) -> str:
    return "-" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))


def ci_text(item: dict | None) -> str:
    if not item:
        return "-"
    return f"{item['diff']:+.3f} [{item['ci'][0]:+.3f}, {item['ci'][1]:+.3f}]"


def write_summary(path: str, results: dict) -> None:
    lines = ["# 모델 교체 전·후 비교 요약 (SigLIP 1 → SigLIP 2)", "", "`model_swap_compare.py --out`으로 만든다. 직접 고치지 않는다.", ""]
    lines += ["## 읽는 법과 한계", ""] + [f"- {note}" for note in FAIRNESS_NOTES] + [""]
    info = results["settings"]
    lines.append(f"- 설정: 프롬프트 목록 `{info['prompt_catalog_version']}`, 씨앗 {info['seed']}, 부트스트랩 {info['bootstrap_rounds']}회, 대상 {info['rows']}행")
    lines.append("")
    if "retrieval" in results:
        retrieval = results["retrieval"]
        lines += ["## A. 같은 동물 찾기 (사진 a로 검색해 같은 동물의 사진 b가 몇 위인지, 임계값 없이 순위만)", ""]
        lines.append(f"두 사진이 모두 있는 동물 {retrieval['rows_with_two_photos']}마리. 후보 중 사진 2가 있는 행 수: " + ", ".join(f"{MODEL_LABEL[m]} {n}" for m, n in retrieval["rows_with_photo2"].items())
                     + ". 두 사진의 평균 코사인(참고, 모델이 달라 크기를 직접 비교할 수 없다): " + ", ".join(f"{MODEL_LABEL[m]} {fmt(v)}" for m, v in retrieval["pair_cosine_mean"].items()))
        lines += ["", "| 구간 | 동물 수 | 모델 | recall@1 | recall@5 | recall@20 | recall@50 | MRR | 중앙 순위 |", "|---|---|---|---|---|---|---|---|---|"]
        for name, entry in retrieval["splits"].items():
            for m in MODELS:
                r = entry["models"][m]
                lines.append(f"| {name} | {entry['rows']} | {MODEL_LABEL[m]} | {fmt(r['recall@1'])} | {fmt(r['recall@5'])} | {fmt(r['recall@20'])} | {fmt(r['recall@50'])} | {fmt(r['mrr'])} | {fmt(r['median_rank'], 1)} |")
        lines += ["", "모델 차이(SigLIP 2 − SigLIP 1, 행 단위 짝 부트스트랩 95% 구간):", "", "| 구간 | recall@1 | recall@5 | recall@20 | MRR |", "|---|---|---|---|---|"]
        for name, entry in retrieval["splits"].items():
            d = entry["paired_diff"]
            lines.append(f"| {name} | {ci_text(d['recall@1'])} | {ci_text(d['recall@5'])} | {ci_text(d['recall@20'])} | {ci_text(d['mrr'])} |")
        lines += ["", "구간 이름 풀이:", ""] + [f"- `{name}`: {text}" for name, text in SPLIT_LEGEND.items()] + [""]
    if "breed" in results:
        breed = results["breed"]
        lines += ["## B. 품종 맞히기 (같은 문장 목록·같은 점수 계산·같은 정답·같은 보호소 빈도 prior)", ""]
        if breed.get("parity"):
            p = breed["parity"]
            lines.append(f"- 점수 계산 일치 확인(SigLIP 2, 운영 분류기와 비교): {p['compared']}행 중 상위 3 묶음 불일치 {p['mismatched']}행, 축종 불일치 {p['type_mismatched']}행 → {'일치' if p['all_equal'] else '불일치'}")
        base = breed.get("frequency_baseline")
        if base:
            lines.append("- 빈도 기준선(모델 없이 많이 나온 묶음 순서, 운영 문장 표와 같은 행·같은 묶음만): " + ", ".join(f"{t} 상위 1 {fmt(v['top1'])}·상위 3 {fmt(v['top3'])}(n={v['n']})" for t, v in base.items()))
        lines.append("")
        for name, config in breed.get("configs", {}).items():
            title = CONFIG_TITLE[name.split("_")[0]] + (", 보호소 빈도 켬" if name.endswith("on") else ", 보호소 빈도 끔")
            lines += [f"### {title}", "", "| 대상 | 모델 | n | 상위 1 | 상위 3 | 상위 5 |", "|---|---|---|---|---|---|"]
            for subset in ("all", "dog", "cat", "specific", "majority", "dog_specific", "cat_specific"):
                for m in MODELS:
                    t = config["models"][m][subset]
                    lines.append(f"| {subset} | {MODEL_LABEL[m]} | {t['n']} | {fmt(t['top1'])} | {fmt(t['top3'])} [{fmt((t['top3_ci'] or [None, None])[0])}, {fmt((t['top3_ci'] or [None, None])[1])}] | {fmt(t['top5'])} |")
            lines.append("")
            lines.append("축종(개/고양이/기타) 판별 정확도: " + ", ".join(f"{MODEL_LABEL[m]} {fmt(config['models'][m]['type_accuracy'])}" for m in MODELS))
            lines += ["", "상위 3 적중 차이(SigLIP 2 − SigLIP 1, 짝 부트스트랩 95% 구간): " + ", ".join(f"{s} {ci_text(v)}" for s, v in config["paired_diff_top3"].items()),
                      "상위 1 적중 차이: " + ", ".join(f"{s} {ci_text(v)}" for s, v in config["paired_diff_top1"].items()), ""]
        fp32 = breed.get("siglip1_fp32_text")
        if fp32:
            lines += ["### 민감도: 옛 모델(SigLIP 1)의 문장 숫자를 fp32로 만든 경우(보호소 빈도 켬)", "", "| 문장 | 대상 | n | 상위 1 | 상위 3 | 상위 5 |", "|---|---|---|---|---|---|"]
            for name, table in fp32.items():
                for subset in ("all", "dog", "cat"):
                    t3 = table[subset]
                    lines.append(f"| {name.split('_')[0]} | {subset} | {t3['n']} | {fmt(t3['top1'])} | {fmt(t3['top3'])} | {fmt(t3['top5'])} |")
            lines.append("")
    if "extras" in results:
        extra = results["extras"]
        lines += ["## C. 참고: 같은 GPU·같은 사진(8장)의 이미지 1장 처리와 모델 크기", "",
                  "모델 계산만 잰 값이다(사진 내려받기·전처리 제외, 같은 GPU에서 서비스 서버가 켜져 있었고 SigLIP 1을 먼저 쟀다). '운영 방식'은 옛 서비스(fp32 가중치, autocast 없음)와 지금 서비스(fp16 가중치, autocast 켬) 그대로다.", "",
                  "| 모델 | 전체 파라미터(백만) | 이미지 부분(백만) | 가중치 형식 | 운영 방식 1장 평균(ms) | 운영 방식 1장 중앙값(ms) | autocast 켬 평균(ms) | autocast 끔 평균(ms) |", "|---|---|---|---|---|---|---|---|"]
        for m in MODELS:
            e = extra["models"][m]
            t = e["image_forward_ms"]
            lines.append(f"| {MODEL_LABEL[m]} | {e['parameters_total_millions']} | {e['parameters_vision_millions']} | {e['weights_dtype']} | {t['as_deployed_ms_mean']} | {t['as_deployed_ms_median']} | {t['autocast_on_ms_mean']} | {t['autocast_off_ms_mean']} |")
        precision = extra.get("siglip1_text_precision")
        if precision:
            lines += ["", f"- 옛 모델의 문장 숫자 {precision['texts']}개를 fp16 autocast(운영 방식)와 fp32로 각각 만들어 비교: 코사인 최소 {precision['cosine_min']}, 평균 {precision['cosine_mean']} (1에 가까울수록 같다)"]
        lines += ["", f"## D. 참고: 정답을 아는 로컬 사진 {extra['local_photos']['n']}장 (품종 정답 묶음이 상위 1·3에 나온 장수)", "", "| 문장 | 모델 | 상위 1 | 상위 3 |", "|---|---|---|---|"]
        for config, by_model in extra["local_photos"]["configs"].items():
            for m in MODELS:
                lines.append(f"| {config} | {MODEL_LABEL[m]} | {by_model[m]['top1']}/{by_model[m]['n']} | {by_model[m]['top3']}/{by_model[m]['n']} |")
        lines.append("")
    if "rpc_validation" in results:
        v = results["rpc_validation"]
        lines += ["## 검증: numpy 검색과 실제 검색 RPC", "", f"- {v['queries']}개 질의 × 두 모델, 모두 같은 순서: {v['all_equal']}", ""]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="모델 교체 전·후 비교(SigLIP 1 vs SigLIP 2), 읽기 전용")
    parser.add_argument("--out", required=True, help="결과 폴더(results.json, summary.md)")
    parser.add_argument("--part", choices=("retrieval", "breed", "extras", "all"), default="all")
    parser.add_argument("--limit-rows", type=int, default=None, metavar="N", help="앞의 N행만(빠른 시험용)")
    parser.add_argument("--validate-rpc", type=int, default=0, metavar="N", help="실제 검색 RPC와 같은 순서인지 N개 질의로 확인(읽기)")
    parser.add_argument("--skip-parity", action="store_true", help="운영 분류기와의 일치 확인을 건너뜀(권장하지 않음)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    os.makedirs(args.out, exist_ok=True)

    breed_catalog = pc.load_json(pc.BREED_CATALOG_PATH)
    prompt_catalog = pc.load_json(pc.PROMPT_CATALOG_PATH)
    rows = load_rows(breed_catalog, args.limit_rows)
    results = {"settings": {"prompt_catalog_version": prompt_catalog["prompt_catalog_version"], "seed": SEED, "bootstrap_rounds": BOOTSTRAP_ROUNDS,
                            "rows": len(rows), "limit_rows": args.limit_rows, "fairness_notes": FAIRNESS_NOTES}}
    if args.part in ("retrieval", "all"):
        results["retrieval"] = run_retrieval(rows)
    if args.validate_rpc:
        results["rpc_validation"] = validate_rpc(rows, args.validate_rpc)
    if args.part in ("breed", "extras", "all"):
        from siglip2_service import get_siglip2_service

        service = get_siglip2_service()
        siglip1 = load_siglip1()
        results["settings"]["models"] = {"siglip1": {"name": SIGLIP1_NAME, "revision": siglip1["revision"]},
                                         "siglip2": {"name": service.model_name, "revision": service.revision}}
        if args.part in ("breed", "all"):
            results["breed"] = run_breed(rows, service, siglip1, breed_catalog, prompt_catalog, check_parity=not args.skip_parity)
        if args.part in ("extras", "all") and not results.get("breed", {}).get("parity_failed"):
            results["extras"] = run_extras(service, siglip1, breed_catalog, prompt_catalog)
    Path(args.out, "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    write_summary(os.path.join(args.out, "summary.md"), results)
    logger.info("Wrote results.json and summary.md to %s", args.out)
    if results.get("breed", {}).get("parity_failed"):
        return 2
    if "rpc_validation" in results and not results["rpc_validation"]["all_equal"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
