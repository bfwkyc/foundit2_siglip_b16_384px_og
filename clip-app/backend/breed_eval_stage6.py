"""6단계 정확도 참고 평가 (읽기 전용: DB 읽기와 GPU만 쓴다. 쓰기·내려받기 없음).

사용법:
    python breed_eval_stage6.py --stage-a --out DIR              # 분류 정확도 참고 평가
    python breed_eval_stage6.py --stage-b --out DIR              # 품종 우선순위 적용 전·후 검색 비교
    python breed_eval_stage6.py --validate-rpc 20                # B의 numpy 검색이 실제 검색 RPC와 같은 순서인지(읽기 전용)
    python breed_eval_stage6.py --stage-a --holdout-after 2026-11-02 --out DIR   # 새로 쌓인 공공 행만 따로 떼어 재기

주의: 가진 데이터(공공 996행, 로컬 사진 28장)는 설정을 정할 때 이미 본 데이터라 모든 수치는 낙관적이다.
기획서 §16 6단계의 "따로 떼어 둔 데이터"는 --holdout-after로 새 공공 행이 쌓였을 때 같은 지표를 다시 낼 수 있게 해 둔 장치일 뿐이다.
보호소 라벨은 잡음이 있고(개의 77%가 믹스견) 행 수가 적은 묶음은 구간이 넓다.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import sys
import time
from collections import Counter
from datetime import date

import numpy as np
from dotenv import load_dotenv

import breed_classifier_eval as ev
import breed_eval_metrics as metrics
import breed_priority as bp
import prompt_catalog as pc
from breed_classifier import BreedClassifier
from siglip2_service import get_siglip2_service

logger = logging.getLogger(__name__)
# 운영과 같은 임계값을 쓰려면 환경 변수를 읽기 전에 .env를 불러온다.
load_dotenv(os.path.join(ev.BASE_DIR, ".env"))

SEED = ev.SEED
BOOTSTRAP_ROUNDS = ev.BOOTSTRAP_ROUNDS
MIN_SUPPORT = 5  # macro 평균에 넣는 묶음의 최소 정답 행 수, 혼동 쌍을 "참고"로만 볼 행 수 기준은 SMALL_PAIR_ROWS
SMALL_PAIR_ROWS = 10
RECALL_KS = (1, 5, 20, 50)
MATCH_THRESHOLD = float(os.getenv("SIGLIP2_MATCH_THRESHOLD", "0.1"))
SEARCH_LABEL = {"dog": "개", "cat": "고양이"}
SCENARIOS = ("S0", "S1", "S2", "S3", "S4")
# 두 사진이 사실상 같은 사진(코사인 > 이 값)인 행은 기준(S0)이 1위로 못 틀리므로 우선순위 효과를 가린다(천장 효과). 분포를 본 뒤 정한 값이다.
NEAR_DUPLICATE_COS = 0.99
DISTINCT_COS = 0.95
SCENARIO_TEXT = {
    "S0": "기준: 품종을 고르지 않음(지금 방식, 우선순위 없음)",
    "S1": "정확히 고름: 정답 행의 보호소 라벨 묶음 + 나머지 AI 후보(상한선에 가까운 낙관적 가정)",
    "S2": "AI 1위를 그대로 고름(AI 후보 3개가 순서대로 우선순위)",
    "S3": "잘못 고름(흔한 품종): 같은 축종의 다른 보호소 행의 라벨 묶음을 무작위로(개체 수에 비례해) 고르고 AI 후보가 뒤따름",
    "S4": "잘못 고름(균등): 보호소 동물이 있는 묶음 중 정답이 아닌 것을 균등하게 고르고 AI 후보가 뒤따름",
}
# 구간을 기준(S0) 결과로 골랐다는 경고(요약에 그대로 싣는다)
SPLIT_NOTES = {
    "hard_baseline_rank_gt_1": "구간을 S0 결과로 골랐다: S0의 recall@1은 0으로 정해져 있고 다른 시나리오의 차이와 구간은 부풀려 읽힌다. '기준이 못 찾은 질의에서의 효과'를 보는 용도다.",
    "hard_baseline_rank_gt_5": "구간을 S0 결과로 골랐다: S0의 recall@5는 0으로 정해져 있어 recall@5 차이는 의미가 없다. recall@20 차이만 참고한다.",
}
# 기획 2단계 최종 측정(같은 996행, 참고 문서/reports/261101_품종분류_2단계_평가_결과/4_검토반영_최종측정). 재현성 확인에 쓴다.
STAGE2_REFERENCE = {
    "specific_top1": 0.5488,
    "specific_top3": 0.9207,
    "specific_top5": 0.9329,
    "majority_top3": 0.9827,
    "all_top1": 0.642,
    "all_top3": 0.9722,
    "all_top5": 0.9835,
    "macro_recall3_groups_ge5": 0.9609,
}
REPRODUCTION_TOLERANCE = 0.005


# ---------------------------------------------------------------- 공통

def hit_k(prediction: dict, k: int) -> bool:
    return prediction["group"] in [item["group"] for item in prediction["top"][:k]]


def rate_with_ci(values: list[float], rng: np.random.Generator) -> dict | None:
    result = metrics.bootstrap_mean_ci(values, rng, BOOTSTRAP_ROUNDS)
    if result is None:
        return None
    mean, ci = result
    return {"value": round(mean, 4), "ci95": [round(ci[0], 4), round(ci[1], 4)], "n": len(values)}


def load_rows(breed_catalog: dict, holdout_after: str | None) -> tuple[list[dict], dict]:
    rows = ev.load_public_rows(breed_catalog)
    info = {"rows_with_vectors_labeled": len(rows)}
    if holdout_after:
        # db_created_at(UTC 시각)을 날짜로 바꿔 holdout_after(YYYY-MM-DD)보다 뒤인 행만 새 데이터로 본다. 그 날짜에 만든 행은 제외한다.
        cutoff = date.fromisoformat(holdout_after)
        rows = [row for row in rows if (created := metrics.parse_iso_date(row.get("db_created_at"))) is not None and created > cutoff]
        info.update(
            {
                "holdout_after": holdout_after,
                "holdout_rows": len(rows),
                "date_basis": "UTC, 지정한 날짜 당일에 만든 행은 제외",
                "prior_warning": "보호소 빈도 파일(breed_prior.json)이 이 행들을 포함하지 않아야 평가가 새지 않는다. 파일을 새 행으로 다시 만들었다면 이 평가는 무효다.",
            }
        )
    return rows, info


def key_groups(breed_catalog: dict) -> dict:
    """기획 §15 혼동군에 쓰는 묶음 코드. ev.run_db와 같은 source_code로 찾는다."""
    by_source = {entry["source_code"]: entry["normalized_breed_group_code"] for entry in breed_catalog["entries"]}
    return {
        "maltese": "DOG_MALTESE",
        "bichon": "DOG_BICHON_FRISE",
        "jindo": by_source["000067"],
        "shiba": by_source["000100"],
        "samoyed": by_source["000096"],
        "mixed_dog": "DOG_MIXED",
        "american_shorthair": by_source["000192"],
        "korean_cat": "CAT_KOREAN_DSH",
        "persian": by_source["00214"],
        "mixed_cat": "CAT_MIXED",
    }


# ---------------------------------------------------------------- A. 분류 정확도

def predict_scored(classifier_for_row, rows: list[dict], groups_by_type: dict) -> list[dict]:
    """행마다 축종 예측과 묶음 상위 5(점수 포함). 정답 묶음이 AI 추천 대상이 아닌 행은 채점하지 않는다(top 없음)."""
    predictions = []
    for index, row in enumerate(rows):
        classifier = classifier_for_row(row)
        prediction = {
            "index": index,
            "desertionno": row["desertionno"],
            "type_true": row["animal_type"],
            "type_pred": classifier.classify_animal_type(row["vector1"]).predicted,
            "group": row["group"],
            "colorcd": row["colorcd"],
        }
        if row["group"] in groups_by_type.get(row["animal_type"], ()):
            recommendation = classifier.recommend_breeds(row["vector1"], row["animal_type"], top_k=5)
            prediction["top"] = [
                {"group": item["breed_group_code"], "score": item["score"], "rank_score": item["rank_score"], "logit": item["logit"]}
                for item in recommendation.items
            ]
        predictions.append(prediction)
    return predictions


def pair_stats(scored: list[dict], true_group: str, other_group: str, extra_filter=None) -> dict:
    subset = [p for p in scored if p["group"] == true_group and (extra_filter is None or extra_filter(p))]
    n = len(subset)
    top1_other = sum(p["top"][0]["group"] == other_group for p in subset)
    top3_other = sum(other_group in [t["group"] for t in p["top"][:3]] for p in subset)
    top1_true = sum(p["top"][0]["group"] == true_group for p in subset)
    top3_true = sum(hit_k(p, 3) for p in subset)

    def with_ci(count: int) -> dict:
        interval = metrics.wilson_interval(count, n)
        return {"count": count, "rate": round(count / n, 4) if n else None, "wilson95": [round(interval[0], 4), round(interval[1], 4)] if interval else None}

    return {
        "rows": n,
        "reference_only": n < SMALL_PAIR_ROWS,
        "other_in_top1": with_ci(top1_other),
        "other_in_top3": with_ci(top3_other),
        "true_in_top1": with_ci(top1_true),
        "true_in_top3": with_ci(top3_true),
    }


def required_pairs(scored: list[dict], g: dict) -> dict:
    """기획 §15 필수 혼동군 5쌍(방향별). 보호소 라벨 기준 참고 평가다."""
    white = lambda p: p["colorcd"] in ev.WHITE_COAT_COLORS
    table = {
        "말티즈 → 비숑 프리제": pair_stats(scored, g["maltese"], g["bichon"]),
        "비숑 프리제 → 말티즈": pair_stats(scored, g["bichon"], g["maltese"]),
        "진도견 → 시바": pair_stats(scored, g["jindo"], g["shiba"]),
        "시바 → 진도견": pair_stats(scored, g["shiba"], g["jindo"]),
        "사모예드 → 믹스견": pair_stats(scored, g["samoyed"], g["mixed_dog"]),
        "백색 믹스견 → 사모예드": pair_stats(scored, g["mixed_dog"], g["samoyed"], white),
        "한국 고양이 → 아메리칸 쇼트헤어": pair_stats(scored, g["korean_cat"], g["american_shorthair"]),
        "아메리칸 쇼트헤어 → 한국 고양이": pair_stats(scored, g["american_shorthair"], g["korean_cat"]),
        "믹스묘 → 페르시안(장모 여부는 라벨에 없음)": pair_stats(scored, g["mixed_cat"], g["persian"]),
        "페르시안 → 믹스묘": pair_stats(scored, g["persian"], g["mixed_cat"]),
    }
    return table


def top_confusions(scored: list[dict], limit: int = 10) -> list[dict]:
    support = Counter(p["group"] for p in scored)
    pairs = Counter((p["group"], p["top"][0]["group"]) for p in scored if p["top"][0]["group"] != p["group"])
    return [
        {"true": true, "predicted_top1": pred, "count": count, "true_rows": support[true], "share_of_true": round(count / support[true], 4)}
        for (true, pred), count in pairs.most_common(limit)
    ]


def unknown_analysis(scored: list[dict], name: str) -> dict:
    """상위 1 점수로 unknown 기준을 정할 때의 거동. 점수 두 가지(이미지 점수, 순위 점수)를 비교한다."""
    out = {"rows": len(scored)}
    if not scored:
        return out
    correct1 = [p["top"][0]["group"] == p["group"] for p in scored]
    correct3 = [hit_k(p, 3) for p in scored]
    out["top1_accuracy"] = round(float(np.mean(correct1)), 4)
    out["top3_accuracy"] = round(float(np.mean(correct3)), 4)
    for kind in ("score", "rank_score"):
        values = [p["top"][0][kind] for p in scored]
        thresholds = metrics.quantile_thresholds(values, [i / 20 for i in range(0, 20)])
        curve1 = metrics.coverage_curve(values, correct1, thresholds)
        curve3 = metrics.coverage_curve(values, correct3, thresholds)
        rows = []
        for a, b in zip(curve1, curve3):
            rows.append(
                {
                    "threshold": round(a["threshold"], 4),
                    "coverage": round(a["coverage"], 4),
                    "unknown_rate": round(a["unknown_rate"], 4),
                    "top1_precision": None if a["precision"] is None else round(a["precision"], 4),
                    "top1_false_positive_rate": round(a["false_positive_rate"], 4),
                    "top3_precision": None if b["precision"] is None else round(b["precision"], 4),
                }
            )
        auc1, auc3 = metrics.auroc(values, correct1), metrics.auroc(values, correct3)
        out[kind] = {
            "auroc_top1": None if auc1 is None else round(auc1, 4),
            "auroc_top3": None if auc3 is None else round(auc3, 4),
            "min": round(float(min(values)), 4),
            "median": round(float(np.median(values)), 4),
            "max": round(float(max(values)), 4),
            "curve": rows,
        }
    return out


def calibration_analysis(scored: list[dict]) -> dict:
    if not scored:
        return {}
    scores = [p["top"][0]["score"] for p in scored]
    hit1 = [p["top"][0]["group"] == p["group"] for p in scored]
    hit3 = [hit_k(p, 3) for p in scored]
    return {
        "mean_score": round(float(np.mean(scores)), 4),
        "mean_top1_hit": round(float(np.mean(hit1)), 4),
        "brier_top1": round(metrics.brier(scores, hit1), 4),
        "bins_top1": [{k: round(v, 4) if isinstance(v, float) else v for k, v in b.items()} for b in metrics.calibration_bins(scores, hit1, 10)],
        "bins_top3": [{k: round(v, 4) if isinstance(v, float) else v for k, v in b.items()} for b in metrics.calibration_bins(scores, hit3, 10)],
    }


def accuracy_tables(predictions: list[dict], rng: np.random.Generator, g: dict) -> dict:
    scored = [p for p in predictions if "top" in p]
    specific = [p for p in scored if p["group"] not in ev.MAJORITY_GROUPS]
    majority = [p for p in scored if p["group"] in ev.MAJORITY_GROUPS]
    subsets = {
        "all": scored,
        "specific": specific,
        "majority": majority,
        "dog": [p for p in scored if p["type_true"] == "dog"],
        "cat": [p for p in scored if p["type_true"] == "cat"],
        "dog_specific": [p for p in specific if p["type_true"] == "dog"],
        "cat_specific": [p for p in specific if p["type_true"] == "cat"],
    }
    topk = {name: {f"top{k}": rate_with_ci([float(hit_k(p, k)) for p in subset], rng) for k in (1, 3, 5)} for name, subset in subsets.items() if subset}

    baseline = {}
    for animal_type in ("dog", "cat"):
        order = [group for group, _ in Counter(p["group"] for p in scored if p["type_true"] == animal_type).most_common()]
        of_type = [p for p in scored if p["type_true"] == animal_type]
        baseline[animal_type] = {f"top{k}": round(float(np.mean([p["group"] in order[:k] for p in of_type])), 4) for k in (1, 3)} if of_type else None

    macro = {}
    for animal_type in ("dog", "cat"):
        of_type = [p for p in scored if p["type_true"] == animal_type]
        if of_type:
            result = metrics.macro_prf([p["group"] for p in of_type], [p["top"][0]["group"] for p in of_type], MIN_SUPPORT)
            macro[animal_type] = {
                "macro": {k: round(v, 4) for k, v in result["macro"].items()} if result["macro"] else None,
                "labels_in_macro": result["labels_in_macro"],
                "groups": {label: {k: round(v, 4) if isinstance(v, float) else v for k, v in values.items()} for label, values in sorted(result["groups"].items(), key=lambda kv: -kv[1]["support"])},
                "small_groups": len(result["small"]),
            }

    per_group_recall3 = {}
    support = Counter(p["group"] for p in scored)
    for group, count in support.most_common():
        if count >= MIN_SUPPORT:
            per_group_recall3[group] = {"rows": count, "top1": round(float(np.mean([p["top"][0]["group"] == group for p in scored if p["group"] == group])), 4), "top3": round(float(np.mean([hit_k(p, 3) for p in scored if p["group"] == group])), 4)}

    types = ("dog", "cat", "other")
    confusion = {t: Counter() for t in types}
    for p in predictions:
        if p["type_true"] in confusion:
            confusion[p["type_true"]][p["type_pred"]] += 1
    total = sum(sum(c.values()) for c in confusion.values())
    return {
        "rows": len(predictions),
        "scored_rows": len(scored),
        "unscored_dog_cat_rows": sum(1 for p in predictions if "top" not in p and p["type_true"] in ("dog", "cat")),
        "specific_rows": len(specific),
        "majority_rows": len(majority),
        "animal_type_accuracy": round(sum(confusion[t][t] for t in types) / total, 4) if total else None,
        "topk": topk,
        "frequency_baseline": baseline,
        "macro_prf_top1": macro,
        "per_group_ge5": per_group_recall3,
        "top_confusions": top_confusions(scored),
        "required_pairs": required_pairs(scored, g),
        "unknown": {name: unknown_analysis(subset, name) for name, subset in (("all", scored), ("specific", specific), ("majority", majority))},
        "calibration": {"all": calibration_analysis(scored), "specific": calibration_analysis(specific)},
    }


def compact_variants(results: dict) -> dict:
    table = {}
    for name, summary in results.items():
        breed = summary["breed"]
        table[name] = {
            "specific_top1": breed["specific_top1"],
            "specific_top3": breed["specific_top3"],
            "majority_top3": breed["majority_top3"],
            "all_top3": breed["all_top3"],
            "type_accuracy": summary["animal_type"]["accuracy"],
            "stability_top1": summary["stability"]["top1_agreement"],
            "majority_in_specific_top3": breed["majority_in_specific_top3"],
            "verdict": summary.get("verdict"),
        }
    return table


def reproduction_check(default_summary: dict) -> dict:
    breed = default_summary["breed"]
    actual = {key: breed.get(key) for key in STAGE2_REFERENCE}
    diffs = {key: None if actual[key] is None else round(actual[key] - STAGE2_REFERENCE[key], 4) for key in STAGE2_REFERENCE}
    ok = all(value is not None and abs(value) <= REPRODUCTION_TOLERANCE for value in diffs.values())
    return {"reference": STAGE2_REFERENCE, "actual": actual, "difference": diffs, "tolerance": REPRODUCTION_TOLERANCE, "reproduced": ok}


def run_stage_a(service, classifier: BreedClassifier, breed_catalog: dict, prompt_catalog: dict, holdout_after: str | None) -> dict:
    rng = np.random.default_rng(SEED)
    rows, info = load_rows(breed_catalog, holdout_after)
    g = key_groups(breed_catalog)
    result = {"data": info, "caveat": "설정을 정할 때 본 데이터로 잰 낙관적 값(보호소 라벨은 잡음이 있다)" if not holdout_after else "새로 쌓인 공공 행만의 값(보호소 빈도는 운영 파일 그대로)"}
    if not rows:
        result["note"] = "대상 행이 0개라 지표를 내지 않는다."
        return result
    groups_by_type = ev.eligible_groups(classifier)
    if holdout_after:
        classifier_for_row = lambda row: classifier  # 새 행은 운영 보호소 빈도를 그대로 쓴다(교차 적합 아님)
    else:
        folds = ev.fold_classifiers(classifier, rows)
        classifier_for_row = lambda row: folds[ev.fold_of(row)]
    started = time.perf_counter()
    predictions = predict_scored(classifier_for_row, rows, groups_by_type)
    result["metrics"] = accuracy_tables(predictions, rng, g)
    result["seconds_predict"] = round(time.perf_counter() - started, 1)
    logger.info("A: scored %d of %d rows (%.1fs)", result["metrics"]["scored_rows"], len(rows), result["seconds_predict"])
    if not holdout_after:
        logger.info("A: variant comparison (this takes a few minutes)")
        variants = ev.run_db(service, breed_catalog, prompt_catalog, True)
        result["variants"] = compact_variants(variants)
        result["reproduction"] = reproduction_check(variants["default"])
        result["local"] = ev.run_local(service, classifier)
    return result


# ---------------------------------------------------------------- B. 우선순위 전·후 검색 비교

def unit_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


class Corpus:
    """검색 후보 전체(행마다 사진 1·2 벡터)."""

    def __init__(self, rows: list[dict]):
        dim = rows[0]["vector1"].shape[0]
        self.rows = rows
        self.v1 = unit_rows(np.stack([r["vector1"] for r in rows]))
        self.has2 = np.array([r["vector2"] is not None for r in rows])
        self.v2 = unit_rows(np.stack([r["vector2"] if r["vector2"] is not None else np.zeros(dim, dtype=np.float32) for r in rows]))
        self.ids = np.array([str(r["desertionno"]) for r in rows])
        self.types = np.array([r["animal_type"] or "" for r in rows])
        self.kindcds = [r["kindcd"] for r in rows]

    def scores(self, query: np.ndarray, exclude_slot_of: tuple[int, int] | None = None) -> np.ndarray:
        """질의 벡터와 각 행의 유사도(두 사진 중 큰 값, 검색 RPC와 같다).

        exclude_slot_of=(행 번호, 사진 번호)이면 그 행은 질의가 나온 사진을 빼고 나머지 사진으로만 잰다.
        """
        s1 = self.v1 @ query
        s2 = np.where(self.has2, self.v2 @ query, -np.inf)
        best = np.maximum(s1, s2)
        if exclude_slot_of is not None:
            i, slot = exclude_slot_of
            best[i] = s2[i] if slot == 1 else s1[i]
        return best

    def ordered(self, scores: np.ndarray, animal_type: str) -> list[dict]:
        """임계값을 넘는 같은 축종 행을 (유사도 내림차순, desertionno) 순서로. 운영 쪽 받기 순서와 같다."""
        mask = (self.types == animal_type) & (scores > MATCH_THRESHOLD)
        idx = np.nonzero(mask)[0]
        order = np.lexsort((self.ids[idx], -scores[idx]))
        return [{"desertionno": self.ids[j], "kindcd": self.kindcds[j], "similarity": float(scores[j])} for j in idx[order]]


# 평가용 우선순위 방식(운영은 strict만 쓴다. 나머지는 "이렇게 바꾸면 어떨까"를 오프라인으로 재 보는 용도다).
POLICIES = ("strict", "soft0.02", "soft0.05", "soft0.10", "top5_each")
POLICY_TEXT = {
    "strict": "운영: 묶음1 → 묶음2 → 묶음3 → 나머지(묶음 안과 나머지는 유사도순)",
    "soft0.02": "우선순위 묶음의 행에 유사도 +0.02를 더해 한꺼번에 유사도순",
    "soft0.05": "우선순위 묶음의 행에 유사도 +0.05를 더해 한꺼번에 유사도순",
    "soft0.10": "우선순위 묶음의 행에 유사도 +0.10을 더해 한꺼번에 유사도순",
    "top5_each": "묶음마다 유사도 상위 5개를 순서대로 맨 앞에 두고, 나머지는 모두 유사도순",
}


def reorder(policy: str, ordered: list[dict], groups: list[str], group_by_kindcd: dict) -> list[dict]:
    if not groups:
        return ordered
    if policy == "strict":
        return bp.prioritize_by_breed_groups(ordered, groups, group_by_kindcd)[0]
    if policy.startswith("soft"):
        boost = float(policy[4:])
        priority = set(groups)
        keyed = [(r["similarity"] + (boost if group_by_kindcd.get(r["kindcd"]) in priority else 0.0), r["desertionno"], r) for r in ordered]
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in keyed]
    if policy == "top5_each":
        front, taken = [], set()
        for group in groups:
            members = [r for r in ordered if group_by_kindcd.get(r["kindcd"]) == group][:5]
            front.extend(members)
            taken.update(id(r) for r in members)
        return front + [r for r in ordered if id(r) not in taken]
    raise ValueError(policy)


def target_rank(ordered_rows: list[dict], target_id: str) -> float:
    for position, row in enumerate(ordered_rows, start=1):
        if row["desertionno"] == target_id:
            return float(position)
    return math.inf


def scenario_groups(scenario: str, ai_codes: list[str], row: dict, tables, code_by_kindcd: dict, pools: dict, rng: random.Random) -> list[str]:
    if scenario == "S0":
        return []
    animal_type = row["animal_type"]
    if scenario == "S1":
        pick = code_by_kindcd[row["kindcd"]]
    elif scenario == "S2":
        pick = ai_codes[0]
    elif scenario == "S3":
        # 흔한 품종을 잘못 고르는 경우: 같은 축종의 다른 행 하나를 무작위로(개체 수에 비례) 골라 그 행의 라벨 묶음을 고른다.
        same_type = pools["rows_by_type"][animal_type]
        for _ in range(100):
            other = same_type[rng.randrange(len(same_type))]
            if other["group"] != row["group"]:
                break
        pick = code_by_kindcd[other["kindcd"]]
    else:  # S4: 보호소 동물이 있는 묶음 중 정답이 아닌 것을 균등하게
        choices = [g for g in pools["populated_groups_by_type"][animal_type] if g != row["group"]]
        pick = pools["code_of_group"][rng.choice(choices)]
    codes = [pick] + [c for c in ai_codes if c != pick]
    return bp.priority_groups_from_request(codes, SEARCH_LABEL[animal_type], tables)


def retrieval_queries(corpus: Corpus, classifier_for_row, breed_catalog: dict, limit: int | None) -> list[dict]:
    tables = bp.get_group_tables()
    code_by_kindcd = {e["source_code"]: e["normalized_breed_code"] for e in breed_catalog["entries"]}
    # 잘못 고르기(S3·S4)에 쓰는 보호소 쪽 분포. 품종 코드 전체에서 뽑으면 보호소에 없는 묶음(개 194개 코드 중 33개 묶음만 동물이 있다)이 대부분이라 해가 과소평가된다.
    pools = {
        "rows_by_type": {t: [r for r in corpus.rows if r["animal_type"] == t] for t in SEARCH_LABEL},
        "populated_groups_by_type": {t: sorted({r["group"] for r in corpus.rows if r["animal_type"] == t}) for t in SEARCH_LABEL},
        "code_of_group": {r["group"]: code_by_kindcd[r["kindcd"]] for r in corpus.rows},
    }
    results = []
    row_numbers = [i for i, r in enumerate(corpus.rows) if r["animal_type"] in SEARCH_LABEL and corpus.has2[i]]
    if limit:
        row_numbers = row_numbers[:limit]
    for count, i in enumerate(row_numbers, start=1):
        row = corpus.rows[i]
        animal_type = row["animal_type"]
        classifier = classifier_for_row(row)
        for slot, query in ((1, corpus.v1[i]), (2, corpus.v2[i])):
            ordered = corpus.ordered(corpus.scores(query, (i, slot)), animal_type)
            ai_codes = [item["breed_code"] for item in classifier.recommend_breeds(query, animal_type, top_k=3).items]
            ranks = {}
            policy_ranks = {}
            for scenario in SCENARIOS:
                # 시나리오마다 같은 씨앗. desertionno로 키를 만들어 행이 늘어도 기존 행의 선택이 바뀌지 않는다.
                rng = random.Random(f"{SEED}:{row['desertionno']}:{slot}")
                groups = scenario_groups(scenario, ai_codes, row, tables, code_by_kindcd, pools, rng)
                rows_after = bp.prioritize_by_breed_groups(ordered, groups, tables.group_by_kindcd)[0] if groups else ordered
                ranks[scenario] = target_rank(rows_after, str(row["desertionno"]))
                if scenario != "S0":
                    policy_ranks[scenario] = {policy: target_rank(reorder(policy, ordered, groups, tables.group_by_kindcd), str(row["desertionno"])) for policy in POLICIES}
            results.append(
                {
                    "row": i,
                    "slot": slot,
                    "type": animal_type,
                    "group": row["group"],
                    "majority": row["group"] in ev.MAJORITY_GROUPS,
                    "candidates": len(ordered),
                    "pair_cos": float(corpus.v1[i] @ corpus.v2[i]),
                    "ranks": ranks,
                    "policy_ranks": policy_ranks,
                }
            )
        if count % 200 == 0:
            logger.info("B: %d/%d rows queried", count, len(row_numbers))
    return results


def retrieval_metrics(queries: list[dict]) -> dict:
    out = {}
    for scenario in SCENARIOS:
        ranks = [q["ranks"][scenario] for q in queries]
        out[scenario] = {
            "queries": len(ranks),
            **{f"recall@{k}": None if (v := metrics.recall_at_k(ranks, k)) is None else round(v, 4) for k in RECALL_KS},
            "mrr": round(metrics.mrr(ranks), 4),
            "median_rank_found": metrics.median_rank(ranks),
            "miss_rate": round(metrics.miss_rate(ranks), 4),
        }
    return out


def paired_row_deltas(queries: list[dict], scenario: str, rng: np.random.Generator) -> dict:
    """S0 대비 차이. 한 행의 두 질의를 묶어 행 하나를 한 번으로 센다(같은 동물이라 독립이 아니다)."""
    by_row: dict[int, list[dict]] = {}
    for q in queries:
        by_row.setdefault(q["row"], []).append(q)

    def per_row(metric: str, name: str) -> list[float]:
        values = []
        for items in by_row.values():
            if metric == "recall20":
                values.append(float(np.mean([q["ranks"][name] <= 20 for q in items])))
            elif metric == "recall5":
                values.append(float(np.mean([q["ranks"][name] <= 5 for q in items])))
            else:
                values.append(float(np.mean([0.0 if not math.isfinite(q["ranks"][name]) else 1.0 / q["ranks"][name] for q in items])))
        return values

    out = {"rows": len(by_row)}
    for metric in ("recall5", "recall20", "mrr"):
        result = metrics.paired_bootstrap_diff(per_row(metric, scenario), per_row(metric, "S0"), rng, BOOTSTRAP_ROUNDS)
        out[metric] = None if result is None else {"diff": round(result[0], 4), "ci95": [round(result[1][0], 4), round(result[1][1], 4)]}
    better = sum(q["ranks"][scenario] < q["ranks"]["S0"] for q in queries)
    worse = sum(q["ranks"][scenario] > q["ranks"]["S0"] for q in queries)
    out["queries_better"] = better
    out["queries_worse"] = worse
    out["queries_same"] = len(queries) - better - worse
    # 첫 쪽(20위 안)에서 밀려난 질의: S0에서는 20위 안이었는데 이 시나리오에서는 밖이 된 것
    out["pushed_off_first_page"] = sum(q["ranks"]["S0"] <= 20 < q["ranks"][scenario] for q in queries)
    out["pulled_into_first_page"] = sum(q["ranks"][scenario] <= 20 < q["ranks"]["S0"] for q in queries)
    return out


def policy_table(queries: list[dict], rng: np.random.Generator) -> dict:
    """우선순위 방식(strict 외 평가용 대안)별 지표와 S0 대비 recall@20 차이(행 단위 짝 부트스트랩)."""

    def row_means(subset: list[dict], ranks_of) -> list[float]:
        by_row: dict[int, list[float]] = {}
        for q in subset:
            by_row.setdefault(q["row"], []).append(float(ranks_of(q) <= 20))
        return [float(np.mean(values)) for values in by_row.values()]

    out = {}
    policy_splits = {
        "all": queries,
        # 천장 효과가 작은 구간(두 사진이 사실상 같은 사진인 행을 뺀 것)
        f"distinct_pairs_cos_le_{NEAR_DUPLICATE_COS}": [q for q in queries if q["pair_cos"] <= NEAR_DUPLICATE_COS],
        "dog": [q for q in queries if q["type"] == "dog"],
        "cat": [q for q in queries if q["type"] == "cat"],
    }
    for split, subset in policy_splits.items():
        if not subset:
            continue
        base20 = row_means(subset, lambda q: q["ranks"]["S0"])
        table = {}
        for scenario in SCENARIOS[1:]:
            for policy in POLICIES:
                ranks = [q["policy_ranks"][scenario][policy] for q in subset]
                diff = metrics.paired_bootstrap_diff(row_means(subset, lambda q: q["policy_ranks"][scenario][policy]), base20, rng, BOOTSTRAP_ROUNDS)
                table[f"{scenario}/{policy}"] = {
                    "recall@1": round(metrics.recall_at_k(ranks, 1), 4),
                    "recall@5": round(metrics.recall_at_k(ranks, 5), 4),
                    "recall@20": round(metrics.recall_at_k(ranks, 20), 4),
                    "mrr": round(metrics.mrr(ranks), 4),
                    "delta_recall@20_vs_S0": {"diff": round(diff[0], 4), "ci95": [round(diff[1][0], 4), round(diff[1][1], 4)]},
                }
        out[split] = table
    return out


def run_stage_b(service, classifier: BreedClassifier, breed_catalog: dict, limit: int | None) -> dict:
    rng = np.random.default_rng(SEED)
    rows, info = load_rows(breed_catalog, None)
    corpus = Corpus(rows)
    folds = ev.fold_classifiers(classifier, rows)
    classifier_for_row = lambda row: folds[ev.fold_of(row)]
    started = time.perf_counter()
    queries = retrieval_queries(corpus, classifier_for_row, breed_catalog, limit)
    eligible = ev.eligible_groups(classifier)
    splits = {
        "all": queries,
        # 두 사진이 사실상 같은 사진인 행을 뺀 구간이 천장 효과가 작은 주 결과다(기준을 보고 고른 구간이 아니라 사진 쌍의 모양으로 고른 구간).
        f"distinct_pairs_cos_le_{NEAR_DUPLICATE_COS}": [q for q in queries if q["pair_cos"] <= NEAR_DUPLICATE_COS],
        f"distinct_pairs_cos_le_{DISTINCT_COS}": [q for q in queries if q["pair_cos"] <= DISTINCT_COS],
        f"near_duplicate_pairs_cos_gt_{NEAR_DUPLICATE_COS}": [q for q in queries if q["pair_cos"] > NEAR_DUPLICATE_COS],
        "dog": [q for q in queries if q["type"] == "dog"],
        "cat": [q for q in queries if q["type"] == "cat"],
        "target_majority_label": [q for q in queries if q["majority"]],
        "target_specific_label": [q for q in queries if not q["majority"]],
        # 기준이 이미 거의 완벽해(천장 효과) 우선순위의 이득이 보이지 않으므로, 기준이 1위로 못 찾은 어려운 질의만 따로 본다.
        # 기준 결과로 고른 구간이라 "기준이 못 찾은 경우의 효과"를 보는 용도이고, 전체 효과로 읽으면 안 된다.
        "hard_baseline_rank_gt_1": [q for q in queries if q["ranks"]["S0"] > 1],
        "hard_baseline_rank_gt_5": [q for q in queries if q["ranks"]["S0"] > 5],
    }
    result = {
        "data": {
            **info,
            "queries": len(queries),
            "rows_queried": len({q["row"] for q in queries}),
            "match_threshold": MATCH_THRESHOLD,
            "near_duplicate_cos": NEAR_DUPLICATE_COS,
            "near_duplicate_rows": len({q["row"] for q in queries if q["pair_cos"] > NEAR_DUPLICATE_COS}),
            "rows_label_not_ai_eligible_counted_specific": sum(1 for i in {q["row"] for q in queries} if corpus.rows[i]["group"] not in eligible.get(corpus.rows[i]["animal_type"], ())),
        },
        "scenarios": SCENARIO_TEXT,
        "split_notes": SPLIT_NOTES,
        "caveat": "두 사진이 사실상 같은 사진인 행이 많아(near_duplicate_rows) 전체 구간은 기준(S0)이 이미 높고 우선순위의 이득이 작게 보인다(천장 효과). S1은 정답 묶음을 맨 앞에 두므로 구조상 S0보다 나빠질 수 없다(나빠진 질의 0은 증거가 아니다). S2~S4의 해는 보호소 라벨 잡음에 따라 어느 쪽으로든 틀릴 수 있다.",
        "metrics": {name: retrieval_metrics(subset) for name, subset in splits.items() if subset},
        "policies": POLICY_TEXT,
        "policy_comparison": policy_table(queries, rng),
        "vs_baseline": {
            name: {scenario: paired_row_deltas(subset, scenario, rng) for scenario in SCENARIOS[1:]}
            for name, subset in splits.items()
            if subset
        },
        "seconds": round(time.perf_counter() - started, 1),
    }
    logger.info("B: %d queries (%.1fs)", len(queries), result["seconds"])
    return result


def validate_against_rpc(breed_catalog: dict, count: int) -> dict:
    """numpy 검색(질의 자신 포함)이 실제 검색 RPC(읽기 전용 호출)와 같은 순서·같은 유사도인지 본다."""
    from clip_service import clip_service

    rows, _ = load_rows(breed_catalog, None)
    corpus = Corpus(rows)
    candidates = [i for i, r in enumerate(rows) if r["animal_type"] in SEARCH_LABEL]
    chosen = random.Random(SEED).sample(candidates, min(count, len(candidates)))
    checks = []
    for i in chosen:
        row = rows[i]
        animal_type = row["animal_type"]
        mine = corpus.ordered(corpus.scores(corpus.v1[i]), animal_type)
        real, _ = clip_service.search_public_api_by_embedding_siglip2(
            query_embedding=[float(x) for x in row["vector1"]],
            animal_type=SEARCH_LABEL[animal_type],
            match_threshold=MATCH_THRESHOLD,
            match_count=10000,
        )
        # 저장 벡터를 그대로 보냈으므로 DB와 같은 벡터를 쓴다. 정규화만 다르다(DB의 cosine 거리는 정규화한다).
        top = min(50, len(real), len(mine))
        mine_ids = [m["desertionno"] for m in mine]
        real_ids = [str(r["desertionno"]) for r in real]
        max_diff = max((abs(float(r["similarity"]) - m["similarity"]) for r, m in zip(real[:top], mine[:top])), default=0.0)
        checks.append(
            {
                "row": str(row["desertionno"]),
                "animal_type": animal_type,
                "real_count": len(real),
                "numpy_count": len(mine),
                "same_count": len(real) == len(mine),
                "same_set": set(real_ids) == set(mine_ids),
                "same_top50_order": real_ids[:top] == mine_ids[:top],
                "max_similarity_diff_top50": round(max_diff, 6),
            }
        )
    ok = all(c["same_count"] and c["same_set"] and c["same_top50_order"] and c["max_similarity_diff_top50"] < 1e-3 for c in checks)
    return {"queries": len(checks), "all_equal": ok, "checks": checks}


# ---------------------------------------------------------------- 요약과 실행

def fmt(value, digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def ci_text(item: dict | None) -> str:
    return "-" if not item else f"{item['value']:.3f} [{item['ci95'][0]:.3f}, {item['ci95'][1]:.3f}] (n={item['n']})"


def write_summary(path: str, results: dict) -> None:
    lines = ["# 6단계 정확도 참고 평가 요약", "", "`breed_eval_stage6.py --out`으로 만든다. 직접 고치지 않는다.", ""]
    info = results["classifier"]
    lines.append(f"- 프롬프트 목록 `{info['prompt_catalog_version']}`, 품종 매핑 `{info['breed_mapping_version']}`, 보호소 빈도 `{info['breed_prior_version']}`, 텍스트 캐시 키 `{info['text_cache_key']}`, seed {SEED}, 부트스트랩 {BOOTSTRAP_ROUNDS}회")
    lines.append("- **A의 수치는 설정을 정할 때 이미 본 데이터로 잰 낙관적 값이다. 보호소 라벨에는 잡음이 있다. B는 기준이 높아 이득이 작게 보이고(천장 효과), 해는 라벨 잡음에 따라 어느 쪽으로든 틀릴 수 있다.**")
    if "stage_a" in results:
        a = results["stage_a"]
        lines += ["", "## A. 분류 정확도 (참고)", "", f"- 데이터: {a['data']}", f"- {a['caveat']}"]
        if a.get("note"):
            lines.append(f"- **{a['note']}**")
        if "metrics" in a:
            m = a["metrics"]
            lines += ["", f"채점 행 {m['scored_rows']}개(특정 품종 {m['specific_rows']}, 다수 분류 {m['majority_rows']}), 채점 제외 {m['unscored_dog_cat_rows']}개(정답 묶음이 AI 추천 대상이 아닌 개·고양이 행, macro 지표에 들어가지 않는다), 축종 정확도 {m['animal_type_accuracy']}", "", "| 대상 | Top-1 | Top-3 | Top-5 |", "|---|---|---|---|"]
            for name, values in m["topk"].items():
                lines.append(f"| {name} | {ci_text(values['top1'])} | {ci_text(values['top3'])} | {ci_text(values['top5'])} |")
            lines += ["", "빈도 기준선: " + json.dumps(m["frequency_baseline"], ensure_ascii=False)]
            lines += ["", "### macro Precision/Recall/F1 (Top-1, 정답 5행 이상 묶음)", ""]
            for animal_type, values in m["macro_prf_top1"].items():
                lines.append(f"- {animal_type}: macro {values['macro']} (묶음 {values['labels_in_macro']}개, 작은 묶음 {values['small_groups']}개 제외)")
            lines += ["", "### 필수 혼동군 (보호소 라벨 기준 참고, 10행 미만은 참고만)", "", "| 방향 | 행 수 | 상대가 1위 | 상대가 상위 3 | 정답이 상위 3 |", "|---|---|---|---|---|"]
            for label, v in m["required_pairs"].items():
                mark = " (참고)" if v["reference_only"] else ""
                lines.append(f"| {label}{mark} | {v['rows']} | {fmt(v['other_in_top1']['rate'])} | {fmt(v['other_in_top3']['rate'])} | {fmt(v['true_in_top3']['rate'])} |")
            lines += ["", "### 자주 섞이는 묶음 (Top-1)", "", "| 정답 | 1위로 나온 묶음 | 횟수 | 정답 행 수 | 비율 |", "|---|---|---|---|---|"]
            for item in m["top_confusions"]:
                lines.append(f"| {item['true']} | {item['predicted_top1']} | {item['count']} | {item['true_rows']} | {item['share_of_true']} |")
            lines += ["", "### unknown 기준 후보 (점수 두 가지 비교)", ""]
            for name, u in m["unknown"].items():
                if "score" in u:
                    lines.append(f"- {name}: Top-1 정확도 {u['top1_accuracy']}, 이미지 점수 AUROC(Top-1/Top-3) {u['score']['auroc_top1']}/{u['score']['auroc_top3']}, 순위 점수 AUROC {u['rank_score']['auroc_top1']}/{u['rank_score']['auroc_top3']}")
            lines += ["", "### 보정(Calibration)", ""]
            for name, c in m["calibration"].items():
                if c:
                    lines.append(f"- {name}: 평균 점수 {c['mean_score']}, Top-1 적중률 {c['mean_top1_hit']}, Brier {c['brier_top1']}")
        if "reproduction" in a:
            r = a["reproduction"]
            lines += ["", f"### 2단계 값 재현: {'재현됨' if r['reproduced'] else '**어긋남**'} (허용 ±{r['tolerance']})", "", "| 지표 | 2단계 | 지금 | 차이 |", "|---|---|---|---|"]
            for key in r["reference"]:
                lines.append(f"| {key} | {r['reference'][key]} | {r['actual'][key]} | {r['difference'][key]} |")
        if "variants" in a:
            lines += ["", "### 설정 변형 비교 (기본 대비 판정)", "", "| 변형 | 특정 Top-3 | 다수 Top-3 | 전체 Top-3 | 축종 | 사진 1·2 일치 | 판정 |", "|---|---|---|---|---|---|---|"]
            for name, v in a["variants"].items():
                lines.append(f"| {name} | {v['specific_top3']} | {v['majority_top3']} | {v['all_top3']} | {v['type_accuracy']} | {v['stability_top1']} | {v['verdict'] or '-'} |")
        if "local" in a:
            lines += ["", f"### 로컬 사진: {a['local']['summary']}"]
    if "stage_b" in results:
        b = results["stage_b"]
        lines += ["", "## B. 품종 우선순위 적용 전·후 (같은 동물 두 사진)", "", f"- 질의 {b['data']['queries']}개({b['data']['rows_queried']}행), 임계값 {b['data']['match_threshold']}", f"- {b['caveat']}", ""]
        for key, text in b["scenarios"].items():
            lines.append(f"- {key}: {text}")
        lines += ["", f"- 사실상 같은 사진 쌍(코사인 > {b['data']['near_duplicate_cos']})인 행 {b['data']['near_duplicate_rows']}개. B의 특정 품종 구간에는 채점 제외 {b['data']['rows_label_not_ai_eligible_counted_specific']}행이 포함된다(A와 행 수가 다른 까닭)."]
        for name, per_scenario in b["metrics"].items():
            lines += ["", f"### {name}"]
            if name in b.get("split_notes", {}):
                lines += ["", f"> 주의: {b['split_notes'][name]}"]
            lines += ["", "| 시나리오 | recall@1 | @5 | @20 | @50 | MRR | 중앙 순위 | 못 찾음 |", "|---|---|---|---|---|---|---|---|"]
            for scenario, v in per_scenario.items():
                lines.append(f"| {scenario} | {fmt(v['recall@1'])} | {fmt(v['recall@5'])} | {fmt(v['recall@20'])} | {fmt(v['recall@50'])} | {fmt(v['mrr'])} | {v['median_rank_found']} | {fmt(v['miss_rate'])} |")
            lines += ["", "S0 대비(행 단위 짝 부트스트랩. S1의 '나빠진 질의 0'과 '밀려남 0'은 S1이 정답 묶음을 맨 앞에 두는 구조 때문이다):", "", "| 시나리오 | Δrecall@5 | Δrecall@20 | ΔMRR | 좋아진 질의 | 나빠진 질의 | 첫 쪽에서 밀려남 | 첫 쪽으로 올라옴 |", "|---|---|---|---|---|---|---|---|"]
            for scenario, d in b["vs_baseline"][name].items():
                cell = lambda x: "-" if not x else f"{x['diff']:+.3f} [{x['ci95'][0]:+.3f}, {x['ci95'][1]:+.3f}]"
                lines.append(f"| {scenario} | {cell(d['recall5'])} | {cell(d['recall20'])} | {cell(d['mrr'])} | {d['queries_better']} | {d['queries_worse']} | {d['pushed_off_first_page']} | {d['pulled_into_first_page']} |")
        if "policy_comparison" in b:
            lines += ["", "### 우선순위 방식 비교 (평가용, 운영은 strict만 쓴다)", ""]
            for key, text in b["policies"].items():
                lines.append(f"- {key}: {text}")
            for split, table in b["policy_comparison"].items():
                lines += ["", f"#### {split}", "", "| 시나리오/방식 | recall@1 | @5 | @20 | MRR | Δrecall@20 (S0 대비) |", "|---|---|---|---|---|---|"]
                for name, v in table.items():
                    d = v["delta_recall@20_vs_S0"]
                    lines.append(f"| {name} | {fmt(v['recall@1'])} | {fmt(v['recall@5'])} | {fmt(v['recall@20'])} | {fmt(v['mrr'])} | {d['diff']:+.3f} [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}] |")
    if "rpc_validation" in results:
        v = results["rpc_validation"]
        lines += ["", f"## numpy 검색과 실제 검색 RPC 일치: {'일치' if v['all_equal'] else '**어긋남**'} ({v['queries']}개 질의)"]
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="6단계 정확도 참고 평가 (읽기 전용)")
    parser.add_argument("--stage-a", action="store_true", help="분류 정확도 참고 평가")
    parser.add_argument("--stage-b", action="store_true", help="품종 우선순위 전·후 검색 비교")
    parser.add_argument("--validate-rpc", type=int, default=0, metavar="N", help="numpy 검색이 실제 검색 RPC와 같은지 N개 질의로 확인")
    parser.add_argument("--holdout-after", metavar="YYYY-MM-DD", help="db_created_at이 이 날짜 뒤인 공공 행만으로 A를 잰다")
    parser.add_argument("--limit-rows", type=int, default=0, metavar="N", help="B에서 앞의 N행만 질의(빠른 점검용)")
    parser.add_argument("--out", help="results.json과 summary.md를 쓸 폴더")
    args = parser.parse_args()
    if not (args.stage_a or args.stage_b or args.validate_rpc):
        parser.error("--stage-a, --stage-b, --validate-rpc 중 하나가 필요합니다")
    if args.holdout_after:
        if not args.stage_a:
            parser.error("--holdout-after는 --stage-a와 함께 씁니다")
        if args.stage_b:
            parser.error("--holdout-after는 A에만 적용됩니다. B는 전체 공공 행으로 재므로 따로 실행하세요")
        try:
            date.fromisoformat(args.holdout_after)
        except ValueError:
            parser.error("--holdout-after는 YYYY-MM-DD 형식이어야 합니다(예: 2026-11-02)")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    breed_catalog = pc.load_json(pc.BREED_CATALOG_PATH)
    prompt_catalog = pc.load_json(pc.PROMPT_CATALOG_PATH)
    results = {}
    if args.validate_rpc and not (args.stage_a or args.stage_b):
        results["rpc_validation"] = validate_against_rpc(breed_catalog, args.validate_rpc)
        print(json.dumps({k: v for k, v in results["rpc_validation"].items() if k != "checks"}, ensure_ascii=False))
        bad = [c for c in results["rpc_validation"]["checks"] if not (c["same_count"] and c["same_set"] and c["same_top50_order"])]
        for check in bad[:5]:
            print("어긋남:", check)
        return 0 if results["rpc_validation"]["all_equal"] else 1

    service = get_siglip2_service()
    classifier = BreedClassifier(service, breed_catalog, prompt_catalog)
    results["classifier"] = classifier.info()
    if args.stage_a:
        results["stage_a"] = run_stage_a(service, classifier, breed_catalog, prompt_catalog, args.holdout_after)
    if args.stage_b:
        results["stage_b"] = run_stage_b(service, classifier, breed_catalog, args.limit_rows or None)
    if args.validate_rpc:
        results["rpc_validation"] = validate_against_rpc(breed_catalog, args.validate_rpc)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8", newline="\n") as file:
            json.dump(results, file, ensure_ascii=False, indent=2)
        write_summary(os.path.join(args.out, "summary.md"), results)
        logger.info("Wrote results.json and summary.md to %s", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
