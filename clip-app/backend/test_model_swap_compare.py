"""model_swap_compare.py 순수 함수 단위 시험 (DB·GPU·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_model_swap_compare.py   (실패가 있으면 종료 코드 1)
"""
import hashlib
import json
import math
import os
import sys
import tempfile
from collections import Counter

import numpy as np

import model_swap_compare as ms
import prompt_catalog as pc

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def _raises(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


# ---- 벡터 읽기·정규화
check("parse_vector: 문자열", np.allclose(ms.parse_vector("[0.5, -1, 2]"), [0.5, -1.0, 2.0]) and ms.parse_vector("[1]").dtype == np.float32)
check("parse_vector: 리스트", np.allclose(ms.parse_vector([1, 2]), [1.0, 2.0]))
check("parse_vector: None", ms.parse_vector(None) is None)
check("unit: 길이 1", close(float(np.linalg.norm(ms.unit(np.array([3.0, 4.0], dtype=np.float32)))), 1.0))
check("unit: 0 벡터는 그대로(0 나누기 없음)", np.allclose(ms.unit(np.zeros(3, dtype=np.float32)), 0.0))
matrix = ms.unit_rows(np.array([[3.0, 4.0], [0.0, 0.0]], dtype=np.float32))
check("unit_rows: 행마다 정규화, 0 행은 0", np.allclose(matrix[0], [0.6, 0.8]) and np.allclose(matrix[1], 0.0))

# ---- fold_of: 운영 평가 도구(sha256 반분)와 같은 규칙
expected_fold = int(hashlib.sha256("20250101-00001".encode("utf-8")).hexdigest(), 16) % 2
check("fold_of: sha256 반분 규칙", ms.fold_of({"id": "20250101-00001"}) == expected_fold)
check("fold_of: 숫자 id도 문자열로 해시", ms.fold_of({"id": 7}) == int(hashlib.sha256(b"7").hexdigest(), 16) % 2)
try:
    import breed_classifier_eval as ev
    check("fold_of: 운영 평가 도구(breed_classifier_eval.fold_of, 키 desertionno)와 모든 행에서 같다", all(ms.fold_of({"id": str(i)}) == ev.fold_of({"desertionno": str(i)}) for i in range(500)))
except ImportError as error:   # torch 등이 없는 환경
    print("SKIP fold_of 대조:", error)
check("fold_of: 0 또는 1 둘 다 나온다", {ms.fold_of({"id": str(i)}) for i in range(50)} == {0, 1})

# ---- 검색 순위: 질의 자신의 사진 제외, 두 사진 중 큰 값, 동점은 desertionno 오름차순
E = np.eye(4, dtype=np.float32)
# 행 0·1은 개, 행 2는 고양이. 행 0: 사진1=e0, 사진2=e1. 행 1: 사진1=e1(=행 0 사진2와 같음), 사진2 없음. 행 2: 고양이 e0.
corpus = ms.Corpus(
    ids=["a", "b", "c"],
    types=["dog", "dog", "cat"],
    v1=np.stack([E[0], E[1], E[0]]),
    v2=np.stack([E[1], np.zeros(4, dtype=np.float32), np.zeros(4, dtype=np.float32)]),
    has2=np.array([True, False, False]),
)
scores = corpus.scores(E[0])
check("scores: 두 사진 중 큰 값, 사진 2가 없으면 사진 1만", np.allclose(scores, [1.0, 0.0, 1.0]))
check("scores: 사진 2 없는 행의 사진 2는 -inf로 취급(0으로 오인하지 않음)", ms.Corpus(["x"], ["dog"], E[:1], None, np.array([False])).scores(-E[0])[0] == -1.0)
own = corpus.scores(E[0], exclude=(0, 1))   # 행 0의 사진 1로 질의: 행 0은 사진 2(e1)로만 잰다
check("scores: 질의가 나온 사진은 그 행에서 뺀다(자기 자신 1.0 방지)", close(float(own[0]), 0.0), str(own))
own2 = corpus.scores(E[1], exclude=(0, 2))  # 행 0의 사진 2로 질의: 행 0은 사진 1(e0)로만 잰다
check("scores: 사진 2로 질의하면 사진 1로 잰다", close(float(own2[0]), 0.0) and close(float(own2[1]), 1.0), str(own2))
check("target_rank: 같은 축종 안에서만 센다(고양이 행은 세지 않음)", corpus.target_rank(corpus.scores(E[0]), 0) == 1.0)   # 행 0의 점수 1.0, 행 2는 고양이라 안 센다
tie = ms.Corpus(["b", "a", "c"], ["dog", "dog", "dog"], np.stack([E[0], E[0], E[0]]), None, np.array([False, False, False]))
tie_scores = tie.scores(E[0])
check("target_rank: 동점은 desertionno 작은 쪽이 앞", tie.target_rank(tie_scores, 0) == 2.0 and tie.target_rank(tie_scores, 1) == 1.0 and tie.target_rank(tie_scores, 2) == 3.0)
check("ordered_ids: (유사도 내림차순, id 오름차순)이며 target_rank와 일치", tie.ordered_ids(tie_scores, "dog") == ["a", "b", "c"])
better = ms.Corpus(["x", "y", "z"], ["dog", "dog", "dog"], np.stack([E[0], E[1], E[2]]), None, np.array([False] * 3))
check("target_rank: 더 비슷한 행이 있으면 뒤로", better.target_rank(better.scores(np.array([0.1, 0.9, 0.0, 0.0], dtype=np.float32)), 0) == 2.0)
check("ordered_ids: 없는 축종은 빈 목록", better.ordered_ids(better.scores(E[0]), "cat") == [])

# ---- retrieval_queries: 같은 행의 다른 사진이 정답이고, 자기 사진은 후보에서 빠진다
pairs = ms.Corpus(
    ids=["a", "b"], types=["dog", "dog"],
    v1=np.stack([E[0], E[2]]), v2=np.stack([E[0], E[3]]),
    has2=np.array([True, True]),
)
queries = ms.retrieval_queries(pairs, [0, 1])
check("retrieval_queries: 행마다 사진 1·2 두 질의", len(queries) == 4 and sorted(q["slot"] for q in queries) == [1, 1, 2, 2])
check("retrieval_queries: 같은 동물의 다른 사진이 정확히 같으면 1위", [q["rank"] for q in queries if q["row"] == 0] == [1.0, 1.0])
check("retrieval_queries: 점수가 0으로 동점이면 id가 작은 행이 앞서 2위(동점 처리)",
      [q["rank"] for q in queries if q["row"] == 1] == [2.0, 2.0])   # 행 1은 점수 0.0, 행 0도 질의 e2·e3와 0.0이라 동점 → id "a" < "b"라 행 0이 앞

# ---- 분할
indices = [0, 1, 2, 3]
types = {0: "dog", 1: "dog", 2: "cat", 3: "cat"}
cos1 = {0: 0.999, 1: 0.90, 2: 0.98, 3: 0.50}
cos2 = {0: 0.80, 1: 0.99, 2: 0.995, 3: 0.60}
splits = ms.split_rows(indices, types, cos1, cos2)
check("split: all", splits["all"] == [0, 1, 2, 3])
check("split: 두 모델 모두 0.99 이하(경계 포함)만 주 결과", splits["distinct_both_le_0.99"] == [1, 3], str(splits["distinct_both_le_0.99"]))
check("split: 더 엄격한 구간(0.95 이하)", splits["distinct_both_le_0.95"] == [3])
check("split: 어느 한쪽이라도 0.99 초과면 거의 같은 행", splits["near_duplicate_either_gt_0.99"] == [0, 2])
check("split: 주 결과와 거의 같은 행이 서로 겹치지 않고 합치면 전체", set(splits["distinct_both_le_0.99"]) | set(splits["near_duplicate_either_gt_0.99"]) == set(indices)
      and not set(splits["distinct_both_le_0.99"]) & set(splits["near_duplicate_either_gt_0.99"]))
check("split: 각 모델 자신의 중앙값 이하(크기에 의존하지 않는 구간)", splits["below_own_median_both"] == [3], str(splits["below_own_median_both"]))
edge = ms.split_rows([0, 1, 2], {0: "dog", 1: "dog", 2: "dog"}, {0: 0.95, 1: 0.9500001, 2: 0.5}, {0: 0.95, 1: 0.5, 2: 0.99})
check("split: 0.95 경계값은 포함, 그 위는 제외", edge["distinct_both_le_0.95"] == [0], str(edge["distinct_both_le_0.95"]))
check("split: 빈 입력도 깨지지 않는다", ms.split_rows([], {}, {}, {})["below_own_median_both"] == [] and ms.split_rows([], {}, {}, {})["all"] == [])
check("split: 구간 이름 풀이가 모든 구간 이름을 설명한다", all(name in ms.SPLIT_LEGEND for name in splits if not name.startswith(("dog_", "cat_"))) and "dog_*, cat_*" in ms.SPLIT_LEGEND)
check("split: 개·고양이 구간", splits["dog_all"] == [0, 1] and splits["cat_all"] == [2, 3] and splits["dog_distinct"] == [1] and splits["cat_distinct"] == [3])

# ---- 요약 지표
summary = ms.retrieval_summary([{"rank": 1.0}, {"rank": 3.0}, {"rank": 30.0}, {"rank": 80.0}])
check("retrieval_summary: recall@k", summary["recall@1"] == 0.25 and summary["recall@5"] == 0.5 and summary["recall@20"] == 0.5 and summary["recall@50"] == 0.75)
check("retrieval_summary: MRR·중앙 순위·질의 수", close(summary["mrr"], round((1 + 1 / 3 + 1 / 30 + 1 / 80) / 4, 4)) and summary["median_rank"] == 16.5 and summary["queries"] == 4)
check("per_row_metric: 행마다 두 질의의 평균", ms.per_row_metric([{"row": 0, "rank": 1.0}, {"row": 0, "rank": 9.0}, {"row": 1, "rank": 2.0}], [0, 1], "recall@5") == {0: 0.5, 1: 1.0})
check("per_row_metric: 지정한 행만", set(ms.per_row_metric([{"row": 0, "rank": 1.0}, {"row": 1, "rank": 1.0}], [1], "mrr")) == {1})

rng = np.random.default_rng(1)
same = [{"row": i, "slot": s, "rank": float(1 + (i % 3))} for i in range(30) for s in (1, 2)]
diff_same = ms.retrieval_paired_diff(same, same, list(range(30)), "mrr", rng)
check("paired_diff: 같은 결과면 차이 0", diff_same["diff"] == 0.0 and diff_same["ci"] == [0.0, 0.0] and diff_same["rows"] == 30)
worse = [{"row": q["row"], "slot": q["slot"], "rank": q["rank"] + 4} for q in same]
diff = ms.retrieval_paired_diff(worse, same, list(range(30)), "recall@5", np.random.default_rng(1))   # queries1=나쁜 쪽, queries2=좋은 쪽 → 차이 = 좋은 − 나쁜
check("paired_diff: SigLIP 2(두 번째)가 더 좋으면 양수", diff["diff"] > 0 and diff["ci"][0] <= diff["diff"] <= diff["ci"][1], str(diff))
check("paired_diff: 행이 없으면 None", ms.retrieval_paired_diff([], [], [], "mrr", np.random.default_rng(1)) is None)

# ---- 제로샷 점수 계산(작은 가짜 벡터로)
TEXTS = {
    "breeds": {
        "DOG_A": {"animal_type": "dog", "group": "G_A", "names": [{"texts": ["a1", "a2"]}]},
        "DOG_A2": {"animal_type": "dog", "group": "G_A", "names": [{"texts": ["a3"]}]},
        "DOG_B": {"animal_type": "dog", "group": "G_B", "names": [{"texts": ["b1"]}]},
        "CAT_C": {"animal_type": "cat", "group": "G_C", "names": [{"texts": ["c1"]}]},
        "CAT_D": {"animal_type": "cat", "group": "G_D", "names": [{"texts": ["d1"]}]},
    },
    "animal_types": {
        "dog": {"names": [{"texts": ["dog1"]}]},
        "cat": {"names": [{"texts": ["cat1"]}]},
        "other": {"names": [{"texts": ["other1"]}]},
    },
}
V = {
    "a1": [1, 0, 0, 0], "a2": [1, 0, 0, 0], "a3": [0.8, 0.6, 0, 0], "b1": [0, 1, 0, 0],
    "c1": [0, 0, 1, 0], "d1": [0, 0, 0, 1],
    "dog1": [1, 1, 0, 0], "cat1": [0, 0, 1, 1], "other1": [-1, -1, -1, -1],
}
VECTORS = {k: ms.unit(np.array(v, dtype=np.float32)) for k, v in V.items()}
SPEC = {"breed": "prototype", "animal_type": "max", "topk": 2}
scorer = ms.ZeroShotScorer(TEXTS, VECTORS, logit_scale=10.0, logit_bias=-5.0, spec=SPEC)
check("scorer: 축종별 묶음 목록(정렬·중복 없음)", scorer.groups_by_type == {"dog": ["G_A", "G_B"], "cat": ["G_C", "G_D"]})
check("scorer: 품종 prototype은 길이 1", all(close(float(np.linalg.norm(v)), 1.0, 1e-5) for v in scorer.breed_prototypes.values()))
check("scorer: prototype 외 집계는 ValueError", _raises(lambda: ms.ZeroShotScorer(TEXTS, VECTORS, 10.0, -5.0, {**SPEC, "breed": "max"})))
animal = scorer.animal_type(ms.unit(np.array([1, 0.1, 0, 0], dtype=np.float32)))
check("animal_type: 점수 높은 순서, 개가 1위", animal[0][0] == "dog" and [t for t, _ in animal][-1] == "other", str(animal))
check("animal_type: 점수 = 크기×코사인+편향", close(animal[0][1], 10.0 * float(ms.unit(np.array([1, 0.1, 0, 0], dtype=np.float32)) @ VECTORS["dog1"]) - 5.0, 1e-4))
zero_prior = {g: 0.0 for g in ("G_A", "G_B", "G_C", "G_D")}
check("recommend_groups: 개 이미지는 개 묶음만, 점수 순", scorer.recommend_groups(VECTORS["a1"], "dog", zero_prior, 5) == ["G_A", "G_B"])
check("recommend_groups: top_k만큼만", scorer.recommend_groups(VECTORS["a1"], "dog", zero_prior, 1) == ["G_A"])
image = ms.unit(np.array([0.5, 0.866, 0, 0], dtype=np.float32))
check("recommend_groups: 묶음 점수는 묶음 안 최고 품종(DOG_A2가 DOG_A보다 높다)", scorer.recommend_groups(image, "dog", zero_prior, 2) == ["G_A", "G_B"])
check("recommend_groups: prior가 순서를 바꾼다", scorer.recommend_groups(VECTORS["a1"], "dog", {**zero_prior, "G_B": 20.0}, 2) == ["G_B", "G_A"])
check("recommend_groups: 고양이", scorer.recommend_groups(VECTORS["d1"], "cat", zero_prior, 2) == ["G_D", "G_C"])
for method, expected in (("max", 3.0), ("mean", 1.0), ("topk_mean", 2.0)):
    got = scorer._aggregate(method, np.array([3.0, 1.0, -1.0]))
    check(f"_aggregate {method}", close(got, expected), str(got))
check("_aggregate log_mean_exp: 같은 값이면 그 값", close(scorer._aggregate("log_mean_exp", np.array([2.0, 2.0])), 2.0))
check("_aggregate: 모르는 방법은 ValueError", _raises(lambda: scorer._aggregate("nope", np.array([1.0]))))

# ---- 보호소 빈도 prior(교차 적합)
labeled = [{"id": str(i), "animal_type": "dog" if i % 4 else "cat", "group": ("G_A" if i % 3 else "G_B") if i % 4 else "G_D",
            "s1": [VECTORS["a1"]], "s2": [VECTORS["a1"]]} for i in range(1, 61)]
counts = ms.fold_counts(labeled)
for fold in (0, 1):
    expected = {t: Counter() for t in pc.ANIMAL_TYPES}
    for row in labeled:
        if ms.fold_of(row) != fold:
            expected[row["animal_type"]][row["group"]] += 1
    check(f"fold_counts: 쪽 {fold}은 다른 쪽 행만 센다", all(dict(counts[fold][t]) == dict(expected[t]) for t in pc.ANIMAL_TYPES))
check("fold_counts: 두 쪽의 합 = 전체 행(각 행은 한 쪽 prior에서만 빠진다)", all(counts[0][t][g] + counts[1][t][g] == sum(1 for r in labeled if r["animal_type"] == t and r["group"] == g)
                                                                    for t in ("dog", "cat") for g in {r["group"] for r in labeled if r["animal_type"] == t}))
priors = ms.fold_priors(counts, scorer.groups_by_type, alpha=1.0, weight=1.0)
check("fold_priors: 쪽×축종×묶음", set(priors) == {0, 1} and set(priors[0]) == {"dog", "cat"} and set(priors[0]["dog"]) == {"G_A", "G_B"})
check("fold_priors: pc.group_log_prior와 같다", all(close(priors[1]["dog"][g], pc.group_log_prior(dict(counts[1]["dog"]), ["G_A", "G_B"], 1.0, 1.0)[g]) for g in ("G_A", "G_B")))
check("fold_priors: weight 0이면 모두 0", all(close(v, 0.0) for by_type in ms.fold_priors(counts, scorer.groups_by_type, 1.0, 0.0)[0].values() for v in by_type.values()))
baseline = ms.frequency_baseline(labeled, counts, scorer.groups_by_type)
check("frequency_baseline: 개·고양이, 값은 0~1", set(baseline) == {"dog", "cat"} and all(0.0 <= v["top1"] <= v["top3"] <= 1.0 for v in baseline.values()))
check("frequency_baseline: 묶음이 둘뿐이면 상위 3은 항상 맞다", baseline["dog"]["top3"] == 1.0 and baseline["cat"]["top3"] == 1.0)

# 누수가 없어야 한다: 한 쪽 행의 정답이 다른 쪽 행에는 전혀 없으면 기준선은 그 정답을 못 맞힌다
leak_rows = [{"id": str(i), "animal_type": "dog", "group": "G_A" if ms.fold_of({"id": str(i)}) == 0 else "G_B", "s1": [VECTORS["a1"]], "s2": [VECTORS["a1"]]} for i in range(1, 41)]
leak_counts = ms.fold_counts(leak_rows)
leak_baseline = ms.frequency_baseline(leak_rows, leak_counts, scorer.groups_by_type)
check("frequency_baseline: 자기 쪽 행의 빈도를 쓰지 않는다(누수 없음: 모든 행이 상위 1에서 빗나감)", leak_baseline["dog"]["top1"] == 0.0 and leak_baseline["dog"]["n"] == 40, str(leak_baseline))
# 모델 표와 같은 행만: 추천 대상이 아닌 묶음 행은 분모에서 빠지고, 순위에도 들어가지 않는다
mixed = leak_rows + [{"id": f"x{i}", "animal_type": "dog", "group": "G_NOT_ELIGIBLE", "s1": [VECTORS["a1"]], "s2": [VECTORS["a1"]]} for i in range(30)]
mixed_baseline = ms.frequency_baseline(mixed, ms.fold_counts(mixed), scorer.groups_by_type)
check("frequency_baseline: 추천 대상이 아닌 묶음의 행은 세지 않는다(n 그대로 40, 순위에도 끼지 않는다)", mixed_baseline["dog"]["n"] == 40 and mixed_baseline["dog"]["top1"] == 0.0, str(mixed_baseline))

# ---- 예측·정확도표
rows = [
    {"id": "1", "animal_type": "dog", "group": "G_A", "s2": [VECTORS["a1"]]},              # 상위 1 적중
    {"id": "2", "animal_type": "dog", "group": "G_B", "s2": [VECTORS["a1"]]},              # 상위 1 빗나감, 상위 3 적중(묶음이 둘뿐)
    {"id": "3", "animal_type": "cat", "group": "G_D", "s2": [VECTORS["d1"]]},              # 상위 1 적중
    {"id": "4", "animal_type": "dog", "group": "G_X", "s2": [VECTORS["a1"]]},              # 정답이 추천 대상이 아님 → 채점 제외
    {"id": "5", "animal_type": "other", "group": "OTHER", "s2": [VECTORS["a1"]]},          # 기타 → 채점 제외, 축종 판별만
]
zero_priors = {f: {"dog": {"G_A": 0.0, "G_B": 0.0}, "cat": {"G_C": 0.0, "G_D": 0.0}} for f in (0, 1)}
predictions = ms.predict_rows(scorer, rows, zero_priors, "s2")
check("predict_rows: 모든 행에 축종 예측", [p["type_pred"] for p in predictions] == ["dog", "dog", "cat", "dog", "dog"], str([p["type_pred"] for p in predictions]))
check("predict_rows: 채점 가능한 행만 상위 5 묶음", ["groups" in p for p in predictions] == [True, True, True, False, False])
fold_row = {"id": "1", "animal_type": "dog", "group": "G_B", "s2": [VECTORS["a1"]]}
my_fold = ms.fold_of(fold_row)
strong_b = {"dog": {"G_A": 0.0, "G_B": 50.0}, "cat": {"G_C": 0.0, "G_D": 0.0}}
no_prior = {"dog": {"G_A": 0.0, "G_B": 0.0}, "cat": {"G_C": 0.0, "G_D": 0.0}}
check("predict_rows: 자기 행의 쪽 번호에 해당하는 prior를 쓴다(다른 쪽 prior를 쓰면 틀린다)",
      ms.predict_rows(scorer, [fold_row], {my_fold: strong_b, 1 - my_fold: no_prior}, "s2")[0]["groups"][0] == "G_B"
      and ms.predict_rows(scorer, [fold_row], {my_fold: no_prior, 1 - my_fold: strong_b}, "s2")[0]["groups"][0] == "G_A")
check("hit: 상위 k 적중", ms.hit(predictions[0], 1) == 1.0 and ms.hit(predictions[1], 1) == 0.0 and ms.hit(predictions[1], 3) == 1.0)
table = ms.accuracy_table(predictions)
check("accuracy_table: 채점 행 수·전체 행 수", table["rows"] == 5 and table["scored_rows"] == 3 and table["all"]["n"] == 3)
check("accuracy_table: top1 = 2/3, top3 = 1", close(table["all"]["top1"], round(2 / 3, 4)) and table["all"]["top3"] == 1.0)
check("accuracy_table: 개·고양이 분리", table["dog"]["n"] == 2 and table["cat"]["n"] == 1 and table["dog"]["top1"] == 0.5 and table["cat"]["top1"] == 1.0)
check("accuracy_table: 특정 품종과 다수 분류 분리", table["specific"]["n"] == 3 and table["majority"]["n"] == 0 and table["majority"]["top1"] is None and table["majority"]["top1_ci"] is None)
check("accuracy_table: Wilson 구간이 평균을 감싼다", table["all"]["top1_ci"][0] <= table["all"]["top1"] <= table["all"]["top1_ci"][1])
check("accuracy_table: 축종 판별 정확도(개·고양이·기타 중 정답이 있는 5행 중 4행)", close(table["type_accuracy"], round(4 / 5, 4)), str(table["type_accuracy"]))
majority_rows = [{"id": "m1", "animal_type": "dog", "group": "DOG_MIXED", "groups": ["DOG_MIXED"], "type_true": "dog", "type_pred": "dog"}]
check("accuracy_table: 다수 분류 묶음 구분", ms.accuracy_table(majority_rows)["majority"]["n"] == 1 and ms.accuracy_table(majority_rows)["specific"]["n"] == 0)
check("accuracy_table: 빈 입력도 깨지지 않는다", ms.accuracy_table([])["type_accuracy"] is None and ms.accuracy_table([])["all"]["n"] == 0)

never_hits = [dict(p, groups=["ZZZ"]) if "groups" in p else p for p in predictions]    # 어떤 정답도 맞히지 못하는 모델
paired = ms.paired_hit_diff(predictions, never_hits, 1, np.random.default_rng(3), "all")
check("paired_hit_diff: 첫 인자(SigLIP 2) − 두 번째 인자(SigLIP 1), 상위 1 적중 2/3 − 0", paired["rows"] == 3 and close(paired["diff"], round(2 / 3, 4)), str(paired))
check("paired_hit_diff: 부호가 반대로 가면 음수", ms.paired_hit_diff(never_hits, predictions, 1, np.random.default_rng(3), "all")["diff"] < 0)
check("paired_hit_diff: 개 구간은 개 행만, 고양이 구간은 고양이 행만", ms.paired_hit_diff(predictions, never_hits, 1, np.random.default_rng(3), "dog")["rows"] == 2
      and ms.paired_hit_diff(predictions, never_hits, 1, np.random.default_rng(3), "cat")["rows"] == 1)
check("paired_hit_diff: 해당 행이 없으면 None", ms.paired_hit_diff([], [], 1, np.random.default_rng(3)) is None
      and ms.paired_hit_diff([p for p in predictions if p["type_true"] == "dog"], never_hits, 1, np.random.default_rng(3), "cat") is None)

# ---- 문장 목록은 운영 분류기와 같은 순서·같은 집합
breed_catalog = pc.load_json(pc.BREED_CATALOG_PATH)
prompt_catalog = pc.load_json(pc.PROMPT_CATALOG_PATH)
for prompt_set in ms.PROMPT_SETS:
    real_texts = pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set=prompt_set)
    listed = ms.unique_texts(real_texts)
    production_style = sorted(
        {text for spec in real_texts["breeds"].values() for item in spec["names"] for text in item["texts"]}
        | {text for spec in real_texts["animal_types"].values() for item in spec["names"] for text in item["texts"]}
    )
    check(f"unique_texts({prompt_set}): 운영 분류기와 같은 정렬·중복 없는 목록", listed == production_style and len(set(listed)) == len(listed) and listed == sorted(listed))
    # 실제 카탈로그 구조로 점수 계산이 끝까지 돈다(무작위 문장 벡터)
    rng_vec = np.random.default_rng(5)
    fake_vectors = {text: ms.unit(rng_vec.normal(size=16).astype(np.float32)) for text in listed}
    real_scorer = ms.ZeroShotScorer(real_texts, fake_vectors, 100.0, -10.0, prompt_catalog["aggregation"])
    image = ms.unit(rng_vec.normal(size=16).astype(np.float32))
    ok = True
    for animal_type in pc.BREED_ANIMAL_TYPES:
        groups = real_scorer.groups_by_type[animal_type]
        recommended = real_scorer.recommend_groups(image, animal_type, {g: 0.0 for g in groups}, len(groups))
        ok = ok and sorted(recommended) == sorted(groups)
    check(f"실제 카탈로그({prompt_set}): 묶음 전체가 한 번씩 추천 순위에 나온다", ok)
    check(f"실제 카탈로그({prompt_set}): 축종 판별이 개·고양이·기타 3개를 돌려준다", sorted(t for t, _ in real_scorer.animal_type(image)) == sorted(pc.ANIMAL_TYPES))
check("문장 세트 pets와 typed가 실제로 다른 문장을 만든다", ms.unique_texts(pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set="pets")) != ms.unique_texts(pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set="typed")))

# ---- 운영 분류기(BreedClassifier)와 수식이 같은지: 문장 숫자만 가짜로 바꿔 GPU 없이 직접 대조한다
try:
    import torch
    from breed_classifier import BreedClassifier
except ImportError as error:   # torch 등이 없는 환경
    print("SKIP 운영 분류기 대조:", error)
else:
    DIM = 1152

    def vec_for(text):
        seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16) % (2 ** 32)
        vector = np.random.default_rng(seed).normal(size=DIM).astype(np.float32)
        return vector / np.linalg.norm(vector)

    class _Config:
        _commit_hash = prompt_catalog["model"]["revision"]

    class _Model:
        config = _Config()
        logit_scale = torch.tensor([4.699])
        logit_bias = torch.tensor([-15.93])

    class _Service:
        model = _Model()
        device = "cpu"
        processor = None

    original_encode = BreedClassifier._encode_texts
    BreedClassifier._encode_texts = lambda self, texts: np.stack([vec_for(text) for text in texts])
    try:
        rng3 = np.random.default_rng(0)
        compared_type = compared_groups = mismatched_type = mismatched_groups = 0
        for prompt_set in ms.PROMPT_SETS:
            for weight in (1.0, 0.0):
                production = BreedClassifier(service=_Service(), breed_catalog=breed_catalog, prompt_catalog=prompt_catalog,
                                             breed_template_set=prompt_set, group_prior_weight=weight)
                texts = pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_template_set=prompt_set)
                replica = ms.ZeroShotScorer(texts, {text: vec_for(text) for text in ms.unique_texts(texts)}, production.logit_scale, production.logit_bias, prompt_catalog["aggregation"])
                alpha = prompt_catalog["aggregation"]["group_prior"]["smoothing_alpha"]
                priors_real = {a: pc.group_log_prior(production.breed_prior["counts"][a], replica.groups_by_type[a], alpha, weight) for a in pc.BREED_ANIMAL_TYPES}
                for n in range(120):
                    if n % 2:   # 품종 대표 벡터 근처(묶음 안 품종끼리 거의 동점이 되는 경우)
                        code = list(production.breed_prototypes)[n % len(production.breed_prototypes)]
                        image = production.breed_prototypes[code] + 0.3 * rng3.normal(size=DIM).astype(np.float32) / np.sqrt(DIM)
                    else:
                        image = rng3.normal(size=DIM).astype(np.float32)
                    image = (image / np.linalg.norm(image)).astype(np.float32)
                    real_type = production.classify_animal_type(image).ranked
                    mine_type = replica.animal_type(ms.unit(image))
                    compared_type += 1
                    if [a for a, _ in real_type] != [a for a, _ in mine_type] or any(abs(x[1] - y[1]) > 1e-4 for x, y in zip(real_type, mine_type)):
                        mismatched_type += 1
                    for animal_type in pc.BREED_ANIMAL_TYPES:
                        compared_groups += 1
                        real_groups = [item["breed_group_code"] for item in production.recommend_breeds(image, animal_type, top_k=3).items]
                        if real_groups != replica.recommend_groups(ms.unit(image), animal_type, priors_real[animal_type], 3):
                            mismatched_groups += 1
        check("운영 분류기와 수식 동일: 축종 판별 순서·점수(문장 세트 2 × prior 2 × 이미지 120)", compared_type == 480 and mismatched_type == 0, f"{mismatched_type}/{compared_type}")
        check("운영 분류기와 수식 동일: 상위 3 묶음(개·고양이)", compared_groups == 960 and mismatched_groups == 0, f"{mismatched_groups}/{compared_groups}")
    finally:
        BreedClassifier._encode_texts = original_encode

# ---- 검색 비교 전체(가짜 데이터, DB 없음): 노이즈가 작은 모델이 더 잘 찾아야 한다
rng2 = np.random.default_rng(7)
dim, count = 24, 80
bases = rng2.normal(size=(count, dim)).astype(np.float32)
fake_rows = []
for i in range(count):
    def photo(noise):
        return (bases[i] + rng2.normal(scale=noise, size=dim)).astype(np.float32)
    fake_rows.append({
        "id": f"{i:04d}", "animal_type": "dog" if i % 2 else "cat", "group": None,
        "s1": [photo(1.2), photo(1.2)],      # 노이즈 큼(성능 낮음)
        "s2": [photo(0.3), photo(0.3)],      # 노이즈 작음(성능 높음)
    })
retrieval = ms.run_retrieval(fake_rows)
good, bad = retrieval["splits"]["all"]["models"]["siglip2"], retrieval["splits"]["all"]["models"]["siglip1"]
check("run_retrieval: 모든 질의가 순위를 갖는다(행 80 × 사진 2)", retrieval["rows_with_two_photos"] == 80 and good["queries"] == 160)
check("run_retrieval: 노이즈 작은 모델이 recall@1·MRR이 더 높다", good["recall@1"] > bad["recall@1"] and good["mrr"] > bad["mrr"], f"{good} vs {bad}")
check("run_retrieval: 차이 구간이 양수 쪽에 있다", retrieval["splits"]["all"]["paired_diff"]["mrr"]["diff"] > 0 and retrieval["splits"]["all"]["paired_diff"]["mrr"]["ci"][0] > 0)
check("run_retrieval: 분할 구간이 모두 들어 있다", {"all", "distinct_both_le_0.99", "distinct_both_le_0.95", "near_duplicate_either_gt_0.99", "dog_all", "cat_all", "dog_distinct", "cat_distinct"} <= set(retrieval["splits"]))
check("run_retrieval: 개 + 고양이 질의 수 = 전체", retrieval["splits"]["dog_all"]["models"]["siglip1"]["queries"] + retrieval["splits"]["cat_all"]["models"]["siglip1"]["queries"] == 160)
check("run_retrieval: 두 사진 평균 코사인은 노이즈 작은 쪽이 더 크다", retrieval["pair_cosine_mean"]["siglip2"] > retrieval["pair_cosine_mean"]["siglip1"])
retrieval_again = ms.run_retrieval(fake_rows)
for volatile in (retrieval, retrieval_again):
    volatile.pop("elapsed_seconds")
check("run_retrieval: 같은 입력이면 같은 결과(씨앗 고정)", json.dumps(retrieval, sort_keys=True) == json.dumps(retrieval_again, sort_keys=True))
check("run_retrieval: 사진 2가 없는 행은 질의에서 빠진다", ms.run_retrieval([dict(r, s1=[r["s1"][0], None]) if k < 10 else r for k, r in enumerate(fake_rows)])["rows_with_two_photos"] == 70)

# ---- 품종 비교 묶음 + 요약 글(가짜 점수 계산기)
labeled_fake = [
    {"id": str(i), "animal_type": "dog", "group": "G_A" if i % 2 else "G_B", "s1": [VECTORS["a1"]], "s2": [VECTORS["b1"] if i % 3 == 0 else VECTORS["a1"]]}
    for i in range(1, 41)
]
fake_counts = ms.fold_counts(labeled_fake)
fake_scorers = {(m, ps): scorer for m in ms.MODELS for ps in ms.SCORER_SETS}
configs = ms.breed_configs(fake_scorers, labeled_fake, fake_counts, 1.0, 1.0, {"siglip1": "s1", "siglip2": "s2"})
check("breed_configs: pets·typed 각각 prior 켬/끔 + 이전 기본 설정(draft, 끔) = 5개 조합", set(configs) == {"pets_prior_on", "pets_prior_off", "typed_prior_on", "typed_prior_off", "draft_prior_off"}, str(set(configs)))
check("breed_configs: 각 조합에 두 모델의 정확도표와 짝 차이", all(set(c["models"]) == {"siglip1", "siglip2"} and "all" in c["paired_diff_top3"] for c in configs.values()))
check("breed_configs: 채점 행 수", all(c["models"][m]["all"]["n"] == 40 for c in configs.values() for m in ms.MODELS))
check("breed_configs: SigLIP 2 쪽 입력이 3의 배수 행에서 틀리므로 SigLIP 1이 더 잘 맞는다(차이가 음수)", configs["pets_prior_off"]["paired_diff_top1"]["all"]["diff"] < 0, str(configs["pets_prior_off"]["paired_diff_top1"]["all"]))

results = {
    "settings": {"prompt_catalog_version": "test", "seed": ms.SEED, "bootstrap_rounds": ms.BOOTSTRAP_ROUNDS, "rows": 80},
    "retrieval": retrieval,
    "breed": {"labeled_rows": 40, "configs": configs, "siglip1_fp32_text": {"pets_prior_on": ms.accuracy_table(predictions), "typed_prior_on": ms.accuracy_table(predictions)}, "parity": {"compared": 40, "mismatched": 0, "type_mismatched": 0, "all_equal": True, "examples": []},
              "frequency_baseline": ms.frequency_baseline(labeled_fake, fake_counts, scorer.groups_by_type)},
    "extras": {"models": {m: {"parameters_total_millions": 1.0, "parameters_vision_millions": 0.5, "weights_dtype": "float32",
                              "image_forward_ms": {"as_deployed_ms_mean": 1.5, "as_deployed_ms_median": 1.4, "autocast_on_ms_mean": 1.0, "autocast_off_ms_mean": 2.0}, "revision": None} for m in ms.MODELS},
               "siglip1_text_precision": {"texts": 275, "cosine_min": 0.9999, "cosine_mean": 0.99999},
               "local_photos": {"n": 19, "configs": {"pets_prior_on": {m: {"top1": 5, "top3": 10, "n": 19} for m in ms.MODELS}}}},
    "rpc_validation": {"queries": 10, "all_equal": True, "checks": {}},
}
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "summary.md")
    ms.write_summary(path, results)
    text = open(path, encoding="utf-8").read()
check("write_summary: 한계 문구가 모두 들어간다", all(note in text for note in ms.FAIRNESS_NOTES))
check("write_summary: 네 부분(A~D)과 검증 절이 있다", all(marker in text for marker in ("## A. ", "## B. ", "## C. ", "## D. ", "## 검증")))
check("write_summary: 시간 표에 운영 방식 열과 문장 정밀도 확인 줄이 있다", "운영 방식 1장 평균(ms)" in text and "운영 방식 1장 중앙값(ms)" in text and "코사인 최소 0.9999" in text)
check("write_summary: 표에 두 모델 이름이 모두 나온다", ms.MODEL_LABEL["siglip1"] in text and ms.MODEL_LABEL["siglip2"] in text)
check("write_summary: 구간 풀이·이전 기본 설정 제목·fp32 문장 민감도 절이 있다", "구간 이름 풀이" in text and "이전 기본 설정(draft" in text and "민감도: 옛 모델(SigLIP 1)의 문장 숫자를 fp32" in text)
check("write_summary: 점수 계산 일치 확인 문장이 들어간다", "일치" in text and "40행 중 상위 3 묶음 불일치 0행" in text)
check("write_summary: 제어 문자(줄바꿈·탭 외) 없음", not any(ord(ch) < 32 and ch not in "\n\t" for ch in text))
check("fmt·ci_text: 빈 값은 '-'", ms.fmt(None) == "-" and ms.ci_text(None) == "-" and ms.ci_text({"diff": 0.1, "ci": [0.0, 0.2]}) == "+0.100 [+0.000, +0.200]")
check("results는 JSON으로 저장할 수 있다", len(json.dumps(results, ensure_ascii=False, default=str)) > 100)

print()
print(f"{len(failures)} failure(s)" if failures else "ALL PASSED")
sys.exit(1 if failures else 0)
