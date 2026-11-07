"""breed_eval_metrics.py 단위 시험 (DB·모델·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_breed_eval_metrics.py   (실패가 있으면 종료 코드 1)
"""
import math
import sys

import numpy as np

import breed_eval_metrics as m

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def close(a, b, tolerance=1e-4):
    return a is not None and b is not None and abs(a - b) <= tolerance


INF = math.inf
def _raises_date(text):
    from datetime import date as _date
    try:
        _date.fromisoformat(text)
    except ValueError:
        return True
    return False


# ---- Wilson 구간 (알려진 값)
check("wilson: 총 0이면 None", m.wilson_interval(0, 0) is None)
low, high = m.wilson_interval(5, 10)
check("wilson 5/10 = (0.2366, 0.7634)", close(low, 0.2366) and close(high, 0.7634), (low, high))
low, high = m.wilson_interval(0, 10)
check("wilson 0/10: 아래쪽 0, 위쪽 0.2775", low == 0.0 and close(high, 0.2775), (low, high))
low, high = m.wilson_interval(10, 10)
check("wilson 10/10: 아래쪽 0.7225, 위쪽 1", close(low, 0.7225) and high == 1.0, (low, high))
low, high = m.wilson_interval(1, 3)
check("wilson: 구간이 0~1 안이고 비율을 포함", 0 <= low <= 1 / 3 <= high <= 1)

# ---- 부트스트랩
rng = np.random.default_rng(1)
mean, ci = m.bootstrap_mean_ci([0.5] * 20, rng)
check("부트스트랩: 상수 배열은 평균과 구간이 같다", mean == 0.5 and ci == [0.5, 0.5])
mean, ci = m.bootstrap_mean_ci(list(range(100)), np.random.default_rng(2))
check("부트스트랩: 평균이 구간 안", ci[0] <= mean <= ci[1] and close(mean, 49.5))
check("부트스트랩: 빈 입력은 None", m.bootstrap_mean_ci([], rng) is None)
a = m.bootstrap_mean_ci(list(range(50)), np.random.default_rng(7))
b = m.bootstrap_mean_ci(list(range(50)), np.random.default_rng(7))
check("부트스트랩: seed가 같으면 결과가 같다", a == b)
diff, ci = m.paired_bootstrap_diff([1, 1, 1, 1], [0, 0, 0, 0], np.random.default_rng(3))
check("짝 부트스트랩: 항상 +1이면 차이 1, 구간 [1,1]", diff == 1.0 and ci == [1.0, 1.0])
try:
    m.paired_bootstrap_diff([1, 2], [1], rng)
    check("짝 부트스트랩: 길이가 다르면 예외", False)
except ValueError:
    check("짝 부트스트랩: 길이가 다르면 예외", True)

# ---- 검색 지표
ranks = [1, 2, 5, INF]
check("recall@1 = 0.25", m.recall_at_k(ranks, 1) == 0.25)
check("recall@2 = 0.5", m.recall_at_k(ranks, 2) == 0.5)
check("recall@5 = 0.75", m.recall_at_k(ranks, 5) == 0.75)
check("recall@100: 못 찾은 질의(inf)는 미적중", m.recall_at_k(ranks, 100) == 0.75)
check("recall: 빈 입력은 None", m.recall_at_k([], 5) is None)
check("MRR [1,2,inf,4] = 0.4375", close(m.mrr([1, 2, INF, 4]), 0.4375))
check("MRR: 전부 못 찾으면 0", m.mrr([INF, INF]) == 0.0)
check("중앙 순위는 찾은 질의만", m.median_rank([1, 3, 5, INF, INF]) == 3.0)
check("중앙 순위: 전부 못 찾으면 None", m.median_rank([INF]) is None)
check("miss rate", m.miss_rate([1, INF, INF, 2]) == 0.5)

# ---- macro Precision/Recall/F1
true = list("AAAAABBBBB")
pred = list("AAABABBABB")
result = m.macro_prf(true, pred, min_support=5)
check("macro: A와 B 모두 P=R=F1=0.8", close(result["groups"]["A"]["precision"], 0.8) and close(result["groups"]["B"]["recall"], 0.8) and close(result["macro"]["f1"], 0.8), result["macro"])
result = m.macro_prf(true + ["C"], pred + ["A"], min_support=5)
check("macro: 작은 묶음(C)은 macro에서 빠지고 small에 담긴다", "C" in result["small"] and "C" not in result["groups"] and result["labels_in_macro"] == 2)
check("macro: C를 A로 예측하면 A의 precision이 5/6으로 내려간다", close(result["groups"]["A"]["precision"], 4 / 6))
check("macro: 묶음이 모두 작으면 macro는 None", m.macro_prf(list("AB"), list("AB"), min_support=5)["macro"] is None)

# ---- AUROC
check("auroc: 완전히 가르면 1", m.auroc([0.9, 0.8, 0.3, 0.2], [True, True, False, False]) == 1.0)
check("auroc: 거꾸로면 0", m.auroc([0.2, 0.3, 0.8, 0.9], [True, True, False, False]) == 0.0)
check("auroc: 점수가 모두 같으면 0.5", m.auroc([0.5] * 4, [True, False, True, False]) == 0.5)
check("auroc: 손으로 센 값 0.75", close(m.auroc([0.5, 0.7, 0.4, 0.6], [True, True, False, False]), 0.75))
check("auroc: 한쪽이 비면 None", m.auroc([0.1, 0.2], [True, True]) is None)

# ---- coverage 곡선
curve = m.coverage_curve([0.9, 0.8, 0.7, 0.6], [True, True, False, False], [0.0, 0.75, 1.0])
check("coverage t=0: 전부 남고 정확도 0.5, 틀린 채 남은 비율 0.5",
      curve[0]["coverage"] == 1.0 and curve[0]["precision"] == 0.5 and curve[0]["false_positive_rate"] == 0.5 and curve[0]["unknown_rate"] == 0.0)
check("coverage t=0.75: 절반이 남고 정확도 1, 틀린 채 남은 것 0",
      curve[1]["coverage"] == 0.5 and curve[1]["precision"] == 1.0 and curve[1]["false_positive_rate"] == 0.0 and curve[1]["unknown_rate"] == 0.5)
check("coverage t=1: 아무것도 안 남고 정확도 None", curve[2]["coverage"] == 0.0 and curve[2]["precision"] is None and curve[2]["unknown_rate"] == 1.0)
check("quantile_thresholds", m.quantile_thresholds([1, 2, 3, 4, 5], [0.0, 0.5, 1.0]) == [1.0, 3.0, 5.0] and m.quantile_thresholds([], [0.5]) == [])

# ---- 보정
bins = m.calibration_bins([0.1, 0.2, 0.8, 0.9], [False, False, True, True], bins=2)
check("보정: 두 구간, 점수 0.15→적중 0, 0.85→적중 1", len(bins) == 2 and close(bins[0]["mean_score"], 0.15) and bins[0]["hit_rate"] == 0.0 and close(bins[1]["mean_score"], 0.85) and bins[1]["hit_rate"] == 1.0, bins)
check("보정: 행이 구간 수보다 적어도 동작", len(m.calibration_bins([0.5], [True], bins=10)) == 1)
check("보정: 빈 입력", m.calibration_bins([], []) == [])
check("brier [0.9,0.1] vs [1,0] = 0.01", close(m.brier([0.9, 0.1], [True, False]), 0.01))
check("brier: 빈 입력은 None", m.brier([], []) is None)

# ---- ISO 날짜 해석 (--holdout-after 비교에 쓴다)
from datetime import date

check("날짜: UTC 시각", m.parse_iso_date("2026-11-02T10:00:00+00:00") == date(2026, 11, 2))
check("날짜: +09:00 오후는 같은 UTC 날짜", m.parse_iso_date("2026-11-02T20:30:00+09:00") == date(2026, 11, 2))
check("날짜: +09:00 새벽은 UTC로 바꾸면 전날", m.parse_iso_date("2026-11-03T02:00:00+09:00") == date(2026, 11, 2))
check("날짜: Z와 마이크로초", m.parse_iso_date("2026-11-02T23:59:59.123456Z") == date(2026, 11, 2))
check("날짜: 날짜만 있는 문자열", m.parse_iso_date("2026-11-02") == date(2026, 11, 2))
check("날짜: 시간대가 없으면 UTC로 본다", m.parse_iso_date("2026-11-02T08:00:00") == date(2026, 11, 2))
check("날짜: None·빈 문자열·글자·없는 날짜는 None", all(m.parse_iso_date(v) is None for v in (None, "", "abc", "2026-13-45")))
check("날짜: 형식이 틀린 지정 날짜 '2026-11-2'는 fromisoformat이 거부한다(CLI에서 오류로 막는다)", _raises_date("2026-11-2"))

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
