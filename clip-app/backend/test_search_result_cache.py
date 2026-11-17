"""search_result_cache.py 단위 시험 (DB·Flask·네트워크 없음, 2026-11-18).

실행: cd clip-app/backend && .venv/bin/python test_search_result_cache.py   (실패가 있으면 종료 코드 1)
"""
import sys
import threading

import search_result_cache as src

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


class FakeClock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


ROWS = [{"desertionno": f"r{i}", "similarity": 1 - i / 100} for i in range(10)]
INFO = {"results_count": 10, "breed_priority_applied": True, "breed_priority_counts": [3]}

# ---- 넣기·꺼내기
clock = FakeClock()
cache = src.ResultCache(600, 3, clock=clock)
token = cache.put("fp-a", ROWS, INFO)
check("put은 문자열 쪽 표를 준다", isinstance(token, str) and token)
entry = cache.get(token, "fp-a")
check("get: 같은 지문이면 기억을 준다", entry is not None and entry.rows is ROWS and entry.info == INFO, entry)
check("get: 행 목록은 복사하지 않는다(넣은 그대로)", entry is not None and entry.rows is ROWS)
check("slice: 잘라서 새 목록, 행 사전은 같은 것", entry.slice(2, 5) == ROWS[2:5] and entry.slice(2, 5) is not ROWS
      and entry.slice(2, 5)[0] is ROWS[2])
check("slice: 범위 밖이면 빈 목록", entry.slice(50, 60) == [])
check("info는 얕은 복사로 기억(부른 쪽이 사전을 바꿔도 그대로)", entry.info is not INFO)
INFO_COPY = dict(INFO)
mutable = dict(INFO)
t2 = cache.put("fp-m", ROWS, mutable)
mutable["results_count"] = 999
check("넣은 뒤 원래 사전을 바꿔도 기억한 info는 그대로", cache.get(t2, "fp-m").info["results_count"] == 10)
check("넣은 INFO 사전은 바뀌지 않는다", INFO == INFO_COPY)

# ---- 지문이 다르면 없음
check("get: 지문이 다르면 None", cache.get(token, "fp-b") is None)
check("get: 지문이 달라도 기억은 지우지 않는다(원래 조건은 계속 쓴다)", cache.get(token, "fp-a") is not None)
check("get: 모르는 표는 None", cache.get("no-such-token", "fp-a") is None)
check("get: 문자열이 아닌 표는 None", cache.get(None, "fp-a") is None and cache.get(123, "fp-a") is None)

# ---- 만료(가짜 시계)
clock = FakeClock(0.0)
cache = src.ResultCache(600, 5, clock=clock)
token = cache.put("fp", ROWS, INFO)
clock.now = 599.9
check("만료 전(599.9초)에는 있다", cache.get(token, "fp") is not None)
clock.now = 600.0
check("만료(600초)되면 None", cache.get(token, "fp") is None)
check("만료된 기억은 지운다", len(cache) == 0, len(cache))

clock = FakeClock(0.0)
cache = src.ResultCache(600, 5, clock=clock)
token = cache.put("fp", ROWS, INFO)
clock.now = 500.0
check("꺼내기(500초)", cache.get(token, "fp") is not None)
clock.now = 650.0
check("꺼내도 만료 시각은 늘지 않는다(넣은 때부터 600초)", cache.get(token, "fp") is None)

clock = FakeClock(0.0)
cache = src.ResultCache(600, 5, clock=clock)
old = cache.put("fp1", ROWS, INFO)
clock.now = 700.0
new = cache.put("fp2", ROWS, INFO)
check("넣을 때 만료된 기억을 버린다", len(cache) == 1 and cache.get(new, "fp2") is not None and cache.get(old, "fp1") is None, len(cache))

# ---- 개수 한도(LRU)
clock = FakeClock(0.0)
cache = src.ResultCache(600, 3, clock=clock)
a = cache.put("fa", ROWS, INFO)
b = cache.put("fb", ROWS, INFO)
c = cache.put("fc", ROWS, INFO)
d = cache.put("fd", ROWS, INFO)
check("한도 3: 넷째를 넣으면 가장 오래된 첫째가 빠진다", cache.get(a, "fa") is None and len(cache) == 3)
check("한도 3: 나머지 셋은 있다", all(cache.get(t, f) is not None for t, f in ((b, "fb"), (c, "fc"), (d, "fd"))))

cache = src.ResultCache(600, 3, clock=clock)
a = cache.put("fa", ROWS, INFO)
b = cache.put("fb", ROWS, INFO)
c = cache.put("fc", ROWS, INFO)
check("꺼내기로 첫째를 최근 쓴 것으로", cache.get(a, "fa") is not None)
d = cache.put("fd", ROWS, INFO)
check("꺼낸 첫째는 남고 그다음 오래된 둘째가 빠진다", cache.get(a, "fa") is not None and cache.get(b, "fb") is None
      and cache.get(c, "fc") is not None and cache.get(d, "fd") is not None)
cache.get(c, "fc")
cache.get(a, "fa")
e = cache.put("fe", ROWS, INFO)
check("가장 오래 안 쓴 것(넷째)이 빠진다", cache.get(d, "fd") is None and all(
    cache.get(t, f) is not None for t, f in ((a, "fa"), (c, "fc"), (e, "fe"))))

cache = src.ResultCache(600, 2, clock=clock)
a = cache.put("fa", ROWS, INFO)
b = cache.put("fb", ROWS, INFO)
cache.get(a, "fx")  # 지문이 다른 꺼내기는 최근 쓴 것으로 치지 않는다
c = cache.put("fc", ROWS, INFO)
check("지문이 다른 꺼내기는 순서를 바꾸지 않는다", cache.get(a, "fa") is None and cache.get(b, "fb") is not None)

cache = src.ResultCache(600, 1, clock=clock)
a = cache.put("fa", ROWS, INFO)
b = cache.put("fb", ROWS, INFO)
check("한도 1: 마지막 것만", cache.get(a, "fa") is None and cache.get(b, "fb") is not None and len(cache) == 1)
cache.clear()
check("clear: 모두 비운다", len(cache) == 0 and cache.get(b, "fb") is None)

# ---- 꺼짐(ttl 0)
cache = src.ResultCache(0, 20, clock=clock)
check("ttl 0: enabled 거짓", cache.enabled is False)
token = cache.put("fp", ROWS, INFO)
check("ttl 0: put은 None, 기억하지 않는다", token is None and len(cache) == 0)
check("ttl 0: get은 None", cache.get("anything", "fp") is None)

for label, args in (("음수 ttl", (-1, 20)), ("한도 0", (600, 0))):
    try:
        src.ResultCache(*args)
        check(f"잘못된 값 거부: {label}", False)
    except ValueError:
        check(f"잘못된 값 거부: {label}", True)

# ---- 쪽 표
cache = src.ResultCache(600, 1000, clock=clock)
tokens = [cache.put(f"fp{i}", ROWS, INFO) for i in range(500)]
check("쪽 표 500개가 모두 다르다", len(set(tokens)) == 500)
check("쪽 표는 43글자 URL 안전 문자(token_urlsafe(32))", all(
    len(t) == 43 and all(ch.isalnum() or ch in "-_" for ch in t) for t in tokens), tokens[:2])

# ---- 지문
EMB = [0.01 * (i % 7) for i in range(1152)]
base = src.make_fingerprint(EMB, "6110000", "개", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 10000})
check("지문: SHA-256 16진수 64글자", isinstance(base, str) and len(base) == 64 and all(ch in "0123456789abcdef" for ch in base))
check("지문: 같은 입력이면 같다", base == src.make_fingerprint(list(EMB), "6110000", "개", ["DOG_MALTESE", "DOG_MIXED"],
                                                       extra={"match_count": 10000}))
check("지문: 임베딩 원본 값이 지문 글자에 없다", str(EMB[1]) not in base)
check("지문: 정수 1과 소수 1.0은 같은 값", src.make_fingerprint([1, 0], None, "개", None)
      == src.make_fingerprint([1.0, 0.0], None, "개", None))
changed = list(EMB)
changed[500] += 1e-6
variants = {
    "임베딩 값 하나": src.make_fingerprint(changed, "6110000", "개", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 10000}),
    "지역": src.make_fingerprint(EMB, "6260000", "개", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 10000}),
    "지역 없음": src.make_fingerprint(EMB, None, "개", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 10000}),
    "축종": src.make_fingerprint(EMB, "6110000", "고양이", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 10000}),
    "품종 코드 순서": src.make_fingerprint(EMB, "6110000", "개", ["DOG_MIXED", "DOG_MALTESE"], extra={"match_count": 10000}),
    "품종 코드 하나 빠짐": src.make_fingerprint(EMB, "6110000", "개", ["DOG_MALTESE"], extra={"match_count": 10000}),
    "품종 코드 없음": src.make_fingerprint(EMB, "6110000", "개", None, extra={"match_count": 10000}),
    "그 밖의 조건": src.make_fingerprint(EMB, "6110000", "개", ["DOG_MALTESE", "DOG_MIXED"], extra={"match_count": 50}),
    "그 밖의 조건 없음": src.make_fingerprint(EMB, "6110000", "개", ["DOG_MALTESE", "DOG_MIXED"]),
}
for label, value in variants.items():
    check(f"지문: {label}이(가) 바뀌면 다르다", value != base)
check("지문: 바뀐 것끼리도 모두 다르다", len(set(variants.values())) == len(variants))
check("지문: 지역 빈 문자열과 None은 같다(라우트와 같은 정규화)",
      src.make_fingerprint(EMB, "", "개", None) == src.make_fingerprint(EMB, None, "개", None))
check("지문: 품종 코드 None과 빈 목록은 같다",
      src.make_fingerprint(EMB, None, "개", None) == src.make_fingerprint(EMB, None, "개", []))
check("지문: extra 사전 키 순서는 상관없다",
      src.make_fingerprint(EMB, None, "개", None, extra={"a": 1, "b": [1, 2]})
      == src.make_fingerprint(EMB, None, "개", None, extra={"b": [1, 2], "a": 1}))

# ---- 설정 읽기(public_filters, 2026-11-18)
import public_filters as pf  # noqa: E402

TTL, MAXE = pf.RESULT_CACHE_TTL_ENV, pf.RESULT_CACHE_MAX_ENTRIES_ENV
check("설정: 없으면 만료 600초, 개수 10", pf.read_result_cache_ttl_seconds({}) == 600 and pf.read_result_cache_max_entries({}) == 10)
for raw, want in (("", 600), ("  ", 600), ("0", 0), (" 30 ", 30), ("86400", 86400)):
    check(f"설정: 만료 {raw!r} → {want}", pf.read_result_cache_ttl_seconds({TTL: raw}) == want)
for raw, want in (("", 10), ("1", 1), ("1000", 1000)):
    check(f"설정: 개수 {raw!r} → {want}", pf.read_result_cache_max_entries({MAXE: raw}) == want)
for reader, name, bad in ((pf.read_result_cache_ttl_seconds, TTL, ("abc", "-1", "1.5", "86401", "1_0", "６０")),
                          (pf.read_result_cache_max_entries, MAXE, ("0", "1001", "-3", "2.0", "x"))):
    for raw in bad:
        try:
            reader({name: raw})
            check(f"설정 오류: {name}={raw!r}", False)
        except pf.FilterConfigError:
            check(f"설정 오류: {name}={raw!r}", True)

# ---- 여러 스레드(잠금 연기 시험)
cache = src.ResultCache(600, 20)
errors = []
hits = []


def worker(n):
    try:
        mine = []
        for i in range(300):
            fp = f"t{n}-{i % 30}"
            mine.append((cache.put(fp, ROWS, INFO), fp))
            token, fp_old = mine[(i * 7) % len(mine)]
            entry = cache.get(token, fp_old)
            if entry is not None:
                hits.append(1)
                entry.slice(0, 3)
            cache.get("missing", fp)
            len(cache)
    except Exception as exc:  # noqa: BLE001 - 시험: 어떤 예외든 실패로 센다
        errors.append(repr(exc))


threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
check("8개 스레드가 동시에 넣고 꺼내도 예외 없음", errors == [], errors[:3])
check("여러 스레드 뒤에도 한도(20)를 넘지 않는다", len(cache) <= 20, len(cache))
check("여러 스레드: 꺼내기가 실제로 맞은 적이 있다", len(hits) > 0, len(hits))

# ---- 꺼낼 때 만료된 다른 기억도 지운다(2026-11-18 독립 검토)
_t = [0.0]
cache = src.ResultCache(10, 5, clock=lambda: _t[0])
for i in range(3):
    cache.put("fp", [i], {})
_t[0] = 22.0  # 셋 다 만료(10초). put 없이 get만 부른다.
cache.get("없는 표", "fp")
check("만료된 기억은 아무 표를 꺼내도 지워진다(put 없이 get만)", len(cache) == 0, len(cache))

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
