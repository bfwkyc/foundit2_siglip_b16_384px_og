"""6단계 정확도 평가의 순수 계산 함수 (numpy만 쓴다. DB·모델·네트워크 없음).

breed_eval_stage6.py가 불러 쓰고, test_breed_eval_metrics.py가 작은 가짜 데이터로 시험한다.
순위(rank)는 1부터 센다. 정답을 찾지 못한 질의(임계값 아래 등)는 순위를 math.inf로 둔다.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Sequence

import numpy as np


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    """이항 비율의 Wilson 95% 구간. 행 수가 적어도 0~1을 벗어나지 않는다. total이 0이면 None."""
    if total <= 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def bootstrap_mean_ci(values: Sequence[float], rng: np.random.Generator, rounds: int = 1000) -> tuple[float, list[float]] | None:
    """평균과 부트스트랩 95% 구간(백분위)."""
    array = np.asarray(values, dtype=float)
    if array.size == 0:
        return None
    index = rng.integers(0, array.size, size=(rounds, array.size))
    means = array[index].mean(axis=1)
    return float(array.mean()), [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def paired_bootstrap_diff(a: Sequence[float], b: Sequence[float], rng: np.random.Generator, rounds: int = 1000) -> tuple[float, list[float]] | None:
    """mean(a - b)와 짝 부트스트랩 95% 구간. a와 b는 같은 길이(같은 질의끼리 짝)."""
    x = np.asarray(a, dtype=float)
    y = np.asarray(b, dtype=float)
    if x.shape != y.shape:
        raise ValueError("paired arrays must have the same length")
    return bootstrap_mean_ci(x - y, rng, rounds)


def recall_at_k(ranks: Sequence[float], k: int) -> float | None:
    """순위가 k 이하인 질의의 비율. 못 찾은 질의(inf)는 미적중으로 센다."""
    array = np.asarray(ranks, dtype=float)
    if array.size == 0:
        return None
    return float((array <= k).mean())


def mrr(ranks: Sequence[float]) -> float | None:
    """평균 역순위. 못 찾은 질의(inf)는 0."""
    array = np.asarray(ranks, dtype=float)
    if array.size == 0:
        return None
    with np.errstate(divide="ignore"):
        reciprocal = np.where(np.isfinite(array), 1.0 / array, 0.0)
    return float(reciprocal.mean())


def median_rank(ranks: Sequence[float]) -> float | None:
    """찾은 질의만의 중앙 순위(못 찾은 질의는 miss rate로 따로 본다)."""
    found = [r for r in ranks if math.isfinite(r)]
    return float(np.median(found)) if found else None


def miss_rate(ranks: Sequence[float]) -> float | None:
    array = np.asarray(ranks, dtype=float)
    if array.size == 0:
        return None
    return float((~np.isfinite(array)).mean())


def macro_prf(true: Sequence[str], predicted: Sequence[str], min_support: int = 5) -> dict:
    """묶음별 Precision/Recall/F1과 macro 평균.

    macro 평균은 정답 행이 min_support개 이상인 묶음만 평균한다(작은 묶음은 small에 따로 담는다).
    Precision의 분모는 그 묶음으로 예측한 모든 행이다(정답이 작은 묶음인 행 포함).
    """
    if len(true) != len(predicted):
        raise ValueError("true and predicted must have the same length")
    support: dict[str, int] = {}
    predicted_count: dict[str, int] = {}
    correct: dict[str, int] = {}
    for t, p in zip(true, predicted):
        support[t] = support.get(t, 0) + 1
        predicted_count[p] = predicted_count.get(p, 0) + 1
        if t == p:
            correct[t] = correct.get(t, 0) + 1

    def prf(label: str) -> dict:
        tp = correct.get(label, 0)
        precision = tp / predicted_count[label] if predicted_count.get(label) else 0.0
        recall = tp / support[label]
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {"support": support[label], "precision": precision, "recall": recall, "f1": f1}

    groups = {label: prf(label) for label in support}
    big = {label: values for label, values in groups.items() if values["support"] >= min_support}
    macro = None
    if big:
        macro = {key: float(np.mean([values[key] for values in big.values()])) for key in ("precision", "recall", "f1")}
    return {"groups": big, "small": {label: values for label, values in groups.items() if label not in big}, "macro": macro, "labels_in_macro": len(big)}


def auroc(scores: Sequence[float], positives: Sequence[bool]) -> float | None:
    """점수로 정답(True)과 오답(False)을 가르는 정도(Mann–Whitney). 동점은 절반으로 센다. 한쪽이 비면 None."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(positives, dtype=bool)
    positive, negative = s[y], s[~y]
    if positive.size == 0 or negative.size == 0:
        return None
    order = np.argsort(np.concatenate([positive, negative]), kind="mergesort")
    values = np.concatenate([positive, negative])[order]
    ranks = np.empty(values.size, dtype=float)
    i = 0
    while i < values.size:
        j = i
        while j + 1 < values.size and values[j + 1] == values[i]:
            j += 1
        ranks[i : j + 1] = (i + j) / 2 + 1  # 동점은 평균 순위
        i = j + 1
    rank_sum = ranks[np.argsort(order)][: positive.size].sum()
    return float((rank_sum - positive.size * (positive.size + 1) / 2) / (positive.size * negative.size))


def coverage_curve(scores: Sequence[float], correct: Sequence[bool], thresholds: Sequence[float]) -> list[dict]:
    """임계값 이상이면 '예측으로 남기고', 미만이면 unknown으로 본다.

    coverage = 예측으로 남은 비율, precision = 남은 것 중 정답 비율, unknown_rate = 1 - coverage,
    false_positive_rate = 전체 중 '틀렸는데 예측으로 남은' 비율.
    """
    s = np.asarray(scores, dtype=float)
    c = np.asarray(correct, dtype=bool)
    total = s.size
    rows = []
    for threshold in thresholds:
        kept = s >= threshold
        kept_count = int(kept.sum())
        rows.append(
            {
                "threshold": float(threshold),
                "coverage": kept_count / total if total else None,
                "precision": float(c[kept].mean()) if kept_count else None,
                "unknown_rate": 1 - kept_count / total if total else None,
                "false_positive_rate": float((kept & ~c).sum()) / total if total else None,
            }
        )
    return rows


def quantile_thresholds(scores: Sequence[float], quantiles: Sequence[float]) -> list[float]:
    array = np.asarray(scores, dtype=float)
    return [float(np.quantile(array, q)) for q in quantiles] if array.size else []


def calibration_bins(scores: Sequence[float], hits: Sequence[bool], bins: int = 10) -> list[dict]:
    """점수가 낮은 순으로 같은 개수씩 나눈 구간의 평균 점수와 실제 적중률."""
    s = np.asarray(scores, dtype=float)
    h = np.asarray(hits, dtype=float)
    if s.size == 0:
        return []
    order = np.argsort(s, kind="mergesort")
    out = []
    for chunk in np.array_split(order, min(bins, s.size)):
        if chunk.size:
            out.append({"n": int(chunk.size), "mean_score": float(s[chunk].mean()), "hit_rate": float(h[chunk].mean()), "min_score": float(s[chunk].min()), "max_score": float(s[chunk].max())})
    return out


def brier(scores: Sequence[float], hits: Sequence[bool]) -> float | None:
    s = np.asarray(scores, dtype=float)
    h = np.asarray(hits, dtype=float)
    return float(np.mean((s - h) ** 2)) if s.size else None


def parse_iso_date(value) -> date | None:
    """ISO 시각(또는 날짜) 문자열을 UTC 날짜로. 읽을 수 없으면 None. 시간대가 없으면 UTC로 본다."""
    if value is None:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return moment.date()
