"""backfill_siglip2_embeddings.py 순수 함수 단위 시험 (DB·GPU·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_backfill_siglip2.py   (실패가 있으면 종료 코드 1)
"""
import sys

import numpy as np
import requests
from PIL import UnidentifiedImageError

import backfill_siglip2_embeddings as b

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def raises(function, *args, error=ValueError):
    try:
        function(*args)
    except error:
        return True
    except Exception:
        return False
    return False


# ---- HTTP 상태 분류
check("403 → blocked", b.classify_http_status(403) == b.BLOCKED)
check("429 → blocked", b.classify_http_status(429) == b.BLOCKED)
check("404 → failed", b.classify_http_status(404) == b.FAILED)
check("410 → failed", b.classify_http_status(410) == b.FAILED)
check("400·401 → failed", b.classify_http_status(400) == b.FAILED and b.classify_http_status(401) == b.FAILED)
check("408 → retry", b.classify_http_status(408) == b.RETRY)
check("500·503 → retry", b.classify_http_status(500) == b.RETRY and b.classify_http_status(503) == b.RETRY)
check("200이 들어오면 기록하지 않는다(retry)", b.classify_http_status(200) == b.RETRY)


# ---- 예외 분류
def http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


check("HTTPError 404 → failed", b.classify_exception(http_error(404)) == b.FAILED)
check("HTTPError 429 → blocked", b.classify_exception(http_error(429)) == b.BLOCKED)
check("HTTPError 502 → retry", b.classify_exception(http_error(502)) == b.RETRY)
check("응답 없는 HTTPError → retry", b.classify_exception(requests.HTTPError("no response")) == b.RETRY)
check("Timeout → retry", b.classify_exception(requests.Timeout()) == b.RETRY)
check("ConnectionError → retry", b.classify_exception(requests.ConnectionError()) == b.RETRY)
check("ChunkedEncodingError → retry", b.classify_exception(requests.exceptions.ChunkedEncodingError()) == b.RETRY)
check("InvalidURL → failed", b.classify_exception(requests.exceptions.InvalidURL()) == b.FAILED)
check("이미지 아님(UnidentifiedImageError) → failed", b.classify_exception(UnidentifiedImageError("x")) == b.FAILED)
check("ValueError → failed", b.classify_exception(ValueError("image is too large")) == b.FAILED)
check("RuntimeError(GPU 등) → retry", b.classify_exception(RuntimeError("CUDA out of memory")) == b.RETRY)

# ---- 벡터 검증
unit = np.zeros(b.EMBEDDING_DIM)
unit[0] = 1.0
check("단위 벡터는 통과", b.validate_vector(unit).shape == (b.EMBEDDING_DIM,))
check("차원이 다르면 ValueError", raises(b.validate_vector, np.ones(768) / np.sqrt(768)))
check("NaN이 있으면 ValueError", raises(b.validate_vector, np.where(np.arange(b.EMBEDDING_DIM) == 0, np.nan, 0.0)))
check("Inf가 있으면 ValueError", raises(b.validate_vector, np.where(np.arange(b.EMBEDDING_DIM) == 0, np.inf, 0.0)))
check("노름 0.9면 ValueError", raises(b.validate_vector, unit * 0.9))
check("노름 오차 5e-5는 통과", b.validate_vector(unit * (1 + 5e-5)) is not None)
check("노름 오차 5e-4는 거부", raises(b.validate_vector, unit * (1 + 5e-4)))

# ---- 갱신 값 만들기
success = b.build_success_update(1, unit.astype(np.float32), "2026-11-07T00:00:00+00:00")
check("성공 갱신(사진 1) 칸 4개", sorted(success) == sorted(b.SLOTS[1][key] for key in ("vector", "status", "error", "created")))
check("성공 갱신: 상태 completed, 오류 None, 시각", success["image_embedding_siglip2_status"] == "completed"
      and success["image_embedding_siglip2_error"] is None
      and success["image_embedding_siglip2_created_at"] == "2026-11-07T00:00:00+00:00")
check("성공 갱신: 벡터는 float 리스트 1152개", isinstance(success["image_embedding_siglip2"], list)
      and len(success["image_embedding_siglip2"]) == b.EMBEDDING_DIM
      and all(type(value) is float for value in success["image_embedding_siglip2"]))
success2 = b.build_success_update(2, unit, "t")
check("성공 갱신(사진 2) 칸 이름", set(success2) == {"image_embedding_2_siglip2", "image_embedding_2_siglip2_status",
                                                 "image_embedding_2_siglip2_error", "image_embedding_2_siglip2_created_at"})
failure = b.build_failure_update(2, "x" * 5000)
check("실패 갱신은 상태와 오류 두 칸뿐", set(failure) == {"image_embedding_2_siglip2_status", "image_embedding_2_siglip2_error"})
check("실패 갱신: 상태 failed, 오류는 2000자로 자름", failure["image_embedding_2_siglip2_status"] == "failed"
      and len(failure["image_embedding_2_siglip2_error"]) == b.ERROR_TEXT_LIMIT)
check("error_text는 종류와 내용을 담고 2000자로 자름", b.error_text(ValueError("abc")) == "ValueError: abc"
      and len(b.error_text(ValueError("y" * 9000))) == b.ERROR_TEXT_LIMIT)


# ---- 대상 고르기
def row(number, status1="pending", status2="pending", url1="http://x/1.jpg", url2="http://x/2.jpg"):
    return {"desertionno": f"D{number}", "popfile1": url1, "popfile2": url2,
            "image_embedding_siglip2_status": status1, "image_embedding_2_siglip2_status": status2}


rows = [
    row(3),
    row(1),
    row(2, status1="completed", status2="pending"),     # 범위 밖: 사진 1이 이미 채워진 행
    row(4, url2=""),                                      # 사진 2 주소 없음
    row(5, status2="failed"),                             # 사진 2는 이미 failed
    row(6, url1=" "),                                     # 사진 1 주소 없음
]
both = b.select_targets(rows, (1, 2))
check("범위는 사진 1이 pending인 행뿐(행 2 제외)", all(target["desertionno"] != "D2" for target in both))
check("desertionno 순서로 정렬", [target["desertionno"] for target in both] ==
      ["D1", "D1", "D3", "D3", "D4", "D5", "D6"], [target["desertionno"] for target in both])
check("사진 2 주소가 없으면 사진 2는 제외(행 4)", [t["slot"] for t in both if t["desertionno"] == "D4"] == [1])
check("사진 2가 failed면 사진 2는 제외(행 5)", [t["slot"] for t in both if t["desertionno"] == "D5"] == [1])
check("사진 1 주소가 없으면 사진 1은 제외(행 6은 사진 2만)", [t["slot"] for t in both if t["desertionno"] == "D6"] == [2])
only_first = b.select_targets(rows, (1,))
check("슬롯 1만 고르면 슬롯 2는 없다", all(target["slot"] == 1 for target in only_first))
check("대상에 url이 담긴다", both[0]["url"] == "http://x/1.jpg")

limited = b.limit_rows(both, 2)
check("--limit 2: 행 2개(D1, D3)의 대상만", sorted({t["desertionno"] for t in limited}) == ["D1", "D3"]
      and len(limited) == 4, limited)
check("--limit 없음: 그대로", b.limit_rows(both, None) == both)
check("--limit이 행 수보다 크면 전부", len(b.limit_rows(both, 100)) == len(both))

# ---- 차단 감시
guard = b.BlockedGuard(3)
check("blocked 2번까지는 계속", not guard.record(b.BLOCKED) and not guard.record(b.BLOCKED))
check("blocked 3번째에서 멈춤", guard.record(b.BLOCKED))
guard = b.BlockedGuard(3)
guard.record(b.BLOCKED)
guard.record(b.BLOCKED)
guard.record("completed")
check("중간에 다른 결과가 나오면 처음부터 센다", not guard.record(b.BLOCKED) and not guard.record(b.BLOCKED))
guard = b.BlockedGuard(3)
check("retry·failed는 blocked로 세지 않는다", not any(guard.record(outcome) for outcome in
                                                  (b.RETRY, b.FAILED, b.RETRY, b.FAILED, b.RETRY)))

# ---- 비교 보조
check("코사인: 같은 벡터 1", abs(b.cosine([1, 2, 3], [1, 2, 3]) - 1.0) < 1e-12)
check("코사인: 직교 0", abs(b.cosine([1, 0], [0, 1])) < 1e-12)
check("코사인: 크기가 달라도 같은 방향이면 1", abs(b.cosine([1, 1], [5, 5]) - 1.0) < 1e-12)
check("vector 문자열 해석", b.parse_vector_text("[1, 2.5, -3]") == [1, 2.5, -3])
check("vector 리스트는 그대로", b.parse_vector_text([1, 2]) == [1, 2])
check("vector None은 None", b.parse_vector_text(None) is None)

# ---- 명령줄
args = b.parse_args(["--limit", "10", "--slot", "1", "--apply"])
check("명령줄: --apply --limit 10 --slot 1", args.apply and args.limit == 10 and args.slot == "1")
args = b.parse_args([])
check("명령줄 기본값: 점검 모드, 제한 없음, 슬롯 둘 다", not args.apply and args.limit is None and args.slot == "both"
      and args.verify_completed == 0)
check("명령줄: --limit 0은 오류", raises(b.parse_args, ["--limit", "0"], error=SystemExit))

print()
if failures:
    print(f"실패 {len(failures)}개: {failures}")
    sys.exit(1)
print("모두 통과")
