"""공공 보호동물 데이터 정기 수집 래퍼 (2026-11-15, 기획: 참고 문서/261114_공공데이터_정기수집_기획.md).

Windows 작업 스케줄러가 하루 1번(04:30) run_collect.ps1 → wsl -d Ubuntu → 이 스크립트를 부른다.
수집 도구 api_to_db.py는 바꾸지 않고 같은 프로세스 안에서 그대로 부른다(api_to_db.run(api_to_db.parse_args([...]))).

실행 (WSL):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend
    .venv/bin/python scheduled_collect.py --log-dir /mnt/c/Users/CM/tools/foundit2_run/collect_logs --check   # 점검 모드(DB 쓰기 없음)
    .venv/bin/python scheduled_collect.py --log-dir /mnt/c/Users/CM/tools/foundit2_run/collect_logs           # 쓰기(--apply)

처리 순서
- 잠금: --lock 파일(기본 /tmp/foundit2_collect.lock)을 flock으로 잡는다. 이미 잡혀 있으면(다른 수집이 도는 중) 이번 차례는
  건너뛰고 collect_history.csv에 note=skipped_locked 한 줄을 남긴 뒤 종료 코드 0으로 끝낸다.
  손으로 api_to_db.py를 돌릴 때도 겹치지 않게 하려면 같은 잠금으로 감싼다:
      flock -n /tmp/foundit2_collect.lock .venv/bin/python api_to_db.py --apply ...
- 쪽: 목록 끝까지 모두 받는다(매일 전체 훑기, 2026-11-15 사용자 승인). 1쪽부터 한 쪽 1,000마리씩
  (--num-rows 1000을 직접 넘겨 .env 값에 따라 달라지지 않게 한다) 받고, 아래를 모두 만족하면 다음 쪽으로 간다.
    · 그 쪽의 종료 코드가 0이고, 처리 결과 JSON이 있고, stopped가 false다.
    · 목록이 아직 끝나지 않았다. 끝난 것으로 보는 때: 쪽 번호 × num_rows ≥ api_total,
      또는 받은 항목 수(api_items)가 num_rows보다 적거나 0, 또는 api_items 값을 읽을 수 없을 때(알 수 없으면 멈춘다).
  오류·멈춤이 나면 그 쪽에서 멈춘다.
  까닭: 공공 API 목록은 발견일(happenDt) 순으로 보이고 보호소가 공고를 늦게 올리므로, 늦게 올라온 동물은
  2쪽 이후에 들어가 1쪽만 받으면 끝내 모이지 않는다(2026-11-15 2쪽 점검에서 새 동물 496마리).
  하루 호출 한도는 기능마다 10,000번(사용자 포털 화면)이고 전체 훑기는 목록 호출 약 8번이다(API 전체 약 7,124마리).
  안전 상한: 한 번에 15쪽을 넘게 받지 않는다(--max-pages 1~15, 기본 15). 목록이 끝나기 전에 상한에 닿으면
  경고를 출력하고 CSV note에 max_pages_reached를 남긴다.
  목록을 훑는 동안 새 공고가 올라와 쪽 경계가 밀리면 몇 마리가 두 쪽에 겹치거나(두 번째는 기존 행 고치기가 된다)
  빠질 수 있다. 빠진 동물은 다음 날 훑기에서 모인다. [추론]
- 걸리는 시간 [추론]: DB에 있는 약 7,000행이 쪽마다 메타데이터 고치기(행마다 DB 호출 1번)를 받고, 새 동물은 사진을
  받아 임베딩을 계산하므로 대략 10~20분. 작업 스케줄러의 실행 시간 한도(1시간) 안이다.
- 쪽마다 처리 결과 JSON(되돌리기 목록)을 <log-dir>/<시작시각>_p<쪽>.json에 남긴다(api_to_db.py --log).
- 받은 뒤 public_data_format_check.py(읽기 전용)를 돌려 <log-dir>/<시작시각>_format.json에 남긴다.
  쪽에서 오류·멈춤이 나도 형식 검사는 DB를 읽기만 하므로 그대로 돌린다.
- 데우기(2026-11-17, 기획: 참고 문서/261117_검색_시간초과_기획.md §5): 형식 검사 뒤 공개 검색 RPC
  (match_api_animal_data_siglip2, 앱과 같은 인자: match_threshold 0.1, match_count 10000, 지역 없음)를 개('개')·
  고양이('고양이') 각 1번 부른다. 수집이 메모리(shared_buffers)에서 밀어낸 벡터를 다시 올려, 수집 직후 첫 공개 검색이
  DB 시간 제한(8초, 57014)에 걸리지 않게 하려는 것이다. 읽기만 한다(점검 모드에서도 돈다).
  · 질의 벡터: 그 축종(upkindnm)에서 db_created_at이 가장 늦은 행의 사진 1 SigLIP 2 벡터(image_embedding_siglip2).
    그 축종 행이 없으면 아무 행의 벡터를 쓴다. 거리 계산은 축종의 모든 벡터를 읽으므로 어느 벡터든 데우는 양은 같고,
    같은 축종 벡터를 쓰면 결과 수가 실제 검색과 비슷해진다.
  · 받을 칸은 desertionno,similarity만, .range(0, 9999) 한 쪽(정렬 없음). 앱처럼 26칸을 받지 않아도 함수 안에서
    행 전체와 벡터를 읽는 양은 같다.
  · clip_service는 부르지 않는다: torch·transformers를 올리고, 생성자가 저장소 버킷이 없으면 만들 수 있어 읽기 전용이 아니다.
    클라이언트는 public_data_format_check.make_client()로 만든다.
  · CSV note에 축종마다 warm_dog=0.42s / warm_cat=error:57014 처럼 남긴다(RPC 호출 시간만 잰다).
    클라이언트를 만들지 못하는 등 데우기 전체가 실패하면 warm=error:<예외 이름>.
  · 데우기 실패는 종료 코드를 바꾸지 않고 다른 단계를 막지 않는다. 잠금이 겹쳐 건너뛴 차례에는 돌지 않는다.
- 한 번 돌 때마다 <log-dir>/collect_history.csv에 요약 한 줄을 붙인다(없으면 머리글과 함께 만든다).

승인 범위(기획 참고 문서/261114_공공데이터_정기수집_기획.md §5, 2026-11-15 "목록 끝까지, 안전 상한 15쪽, 행 지우기 없음"):
공공 표에 새 행 넣기와 받은 목록에 있는 기존 행 고치기만 한다(api_to_db.py 규칙 그대로).
행을 지우지 않고, 사용자 표·DB 함수·스키마를 바꾸지 않고, 15쪽을 넘게 받지 않고, 403·429 차단을 우회하지 않는다.
공공 API 키와 .env 값은 출력하지 않는다.

종료 코드
- 0: 모든 쪽 정상(형식 검사에서 문제 행이 나와도 0. CSV note에 format_issues로 남긴다). 잠금이 겹쳐 건너뛴 때도 0.
- 1: 어느 쪽에서든 오류(API·키·예상 밖 오류), 또는 래퍼 자체의 예상 밖 오류.
- 2: 어느 쪽이 멈춤(403·429 3번 또는 DB 오류 5번, 오류 1이 없을 때), 또는 쪽은 모두 정상인데 형식 검사가 설정·연결 오류(2).
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import logging
import os
import sys
import time
import traceback
from pathlib import Path

MAX_PAGES_LIMIT = 15            # 승인 범위(기획 §5, 2026-11-15): 목록 끝까지, 안전 상한 15쪽
DEFAULT_LOCK = "/tmp/foundit2_collect.lock"
NUM_ROWS = 1000                 # 한 쪽에서 받을 개수(api_to_db.API_MAX_ROWS와 같다)
HISTORY_NAME = "collect_history.csv"
CSV_COLUMNS = [
    "started_at", "elapsed_s", "mode", "pages_run", "inserted", "refreshed", "photo1_failed", "db_errors",
    "stopped", "collect_exit", "format_exit", "final_exit", "note",
]
COUNT_KEYS = ("inserted", "refreshed", "photo1_failed", "db_errors")

# 데우기(기획 261117 §5): 앱의 공개 검색과 같은 RPC·인자로 축종마다 1번 부른다(읽기 전용).
WARMUP_TABLE = "api_animal_data_siglip_b_16_384px"
WARMUP_RPC = "match_api_animal_data_siglip2"
WARMUP_TYPES = (("dog", "개"), ("cat", "고양이"))   # (note 이름, p_animal_type = upkindnm 값)
WARMUP_VECTOR_COLUMN = "image_embedding_siglip2"
WARMUP_MATCH_THRESHOLD = 0.1
WARMUP_MATCH_COUNT = 10000


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·GPU·네트워크 없음, test_scheduled_collect.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def check_max_pages(value: int) -> int:
    """--max-pages는 1~15만 허용한다(안전 상한 15쪽을 넘게 받지 않는다)."""
    if not 1 <= value <= MAX_PAGES_LIMIT:
        raise ValueError(f"--max-pages는 1~{MAX_PAGES_LIMIT}이어야 합니다: {value}")
    return value


def page_argv(page: int, log_path: str, apply: bool, num_rows: int = NUM_ROWS) -> list[str]:
    """api_to_db.parse_args에 넘길 인자. 점검 모드(apply=False)에서는 --apply를 넣지 않는다."""
    argv = ["--apply"] if apply else []
    return argv + ["--num-rows", str(num_rows), "--page", str(page), "--log", log_path]


def page_ok(code: int, page_log: dict | None) -> bool:
    """이 쪽이 정상으로 끝났는지: 종료 코드 0, 처리 결과 JSON 있음, stopped가 false."""
    return code == 0 and isinstance(page_log, dict) and not page_log.get("stopped")


def list_ended(page_log: dict | None, page: int) -> bool:
    """API 목록이 이 쪽에서 끝났는지. 끝을 알 수 없으면(로그·api_items 없음) True로 보아 멈춘다."""
    if not isinstance(page_log, dict):
        return True
    items = page_log.get("api_items")
    if not isinstance(items, int) or isinstance(items, bool):
        return True
    num_rows = (page_log.get("request") or {}).get("num_rows")
    if not isinstance(num_rows, int) or num_rows <= 0:
        num_rows = NUM_ROWS
    if items == 0 or items < num_rows:
        return True
    total = page_log.get("api_total")
    return isinstance(total, int) and page * num_rows >= total


def decide_next_page(code: int, page_log: dict | None, page: int, max_pages: int) -> bool:
    """다음 쪽을 받을지. 이 쪽이 정상이고, 목록이 끝나지 않았고, max_pages 안일 때만 True."""
    return page < max_pages and page_ok(code, page_log) and not list_ended(page_log, page)


def hit_max_pages(code: int, page_log: dict | None, page: int, max_pages: int) -> bool:
    """목록이 끝나기 전에 상한(max_pages)에 닿았는지(정상 쪽인데 상한 때문에만 멈춘 때)."""
    return page >= max_pages and page_ok(code, page_log) and not list_ended(page_log, page)


def worst_code(codes: list[int]) -> int:
    """쪽 종료 코드 중 가장 나쁜 것. 1(오류)이 하나라도 있으면 1, 아니면 2(멈춤)가 있으면 2, 아니면 0."""
    if any(code == 1 for code in codes):
        return 1
    if any(code == 2 for code in codes):
        return 2
    if any(code != 0 for code in codes):   # 예상 밖 코드는 오류로 본다
        return 1
    return 0


def final_exit(collect_exit: int, format_exit: int | None) -> int:
    """래퍼 종료 코드. 수집 코드가 0이 아니면 그 코드, 아니면 형식 검사 2(설정·연결 오류)면 2, 그 밖은 0.
    형식 검사 1(문제 행 있음)은 CSV에만 남기고 실패로 보지 않는다."""
    if collect_exit != 0:
        return collect_exit
    if format_exit == 2:
        return 2
    return 0


def sum_counts(page_logs: list[dict | None]) -> dict:
    """쪽 JSON들의 counts를 더하고, 어느 쪽이든 stopped였는지 모은다. 읽지 못한 쪽(None)은 0으로 친다."""
    totals = {key: 0 for key in COUNT_KEYS}
    stopped = False
    for page_log in page_logs:
        if not isinstance(page_log, dict):
            continue
        counts = page_log.get("counts") or {}
        for key in COUNT_KEYS:
            value = counts.get(key)
            if isinstance(value, int):
                totals[key] += value
        stopped = stopped or bool(page_log.get("stopped"))
    totals["stopped"] = stopped
    return totals


def build_notes(codes: list[int], page_logs: list[dict | None], format_exit: int | None, max_pages_reached: bool) -> list[str]:
    """CSV note 칸에 넣을 짧은 표시들(';'로 잇는다)."""
    notes = []
    for page, (code, page_log) in enumerate(zip(codes, page_logs), start=1):
        if code != 0:
            notes.append(f"p{page}_exit{code}")
        if page_log is None:
            notes.append(f"p{page}_log_missing")
    if max_pages_reached:
        notes.append("max_pages_reached")   # 목록이 끝나기 전에 안전 상한에 닿았다(못 받은 쪽이 있다)
    if format_exit == 1:
        notes.append("format_issues")
    elif format_exit == 2:
        notes.append("format_error")
    elif format_exit is None:
        notes.append("format_not_run")
    return notes


def build_csv_row(started_at: str, elapsed_s: float, apply: bool, codes: list[int], page_logs: list[dict | None],
                  format_exit: int | None, notes: list[str]) -> dict:
    """collect_history.csv 한 줄."""
    totals = sum_counts(page_logs)
    collect_exit = worst_code(codes)
    return {
        "started_at": started_at,
        "elapsed_s": f"{elapsed_s:.1f}",
        "mode": "apply" if apply else "check",
        "pages_run": len(codes),
        **{key: totals[key] for key in COUNT_KEYS},
        "stopped": totals["stopped"],
        "collect_exit": collect_exit,
        "format_exit": "" if format_exit is None else format_exit,
        "final_exit": final_exit(collect_exit, format_exit),
        "note": ";".join(notes),
    }


def build_skipped_row(started_at: str, apply: bool) -> dict:
    """잠금이 겹쳐 건너뛴 차례의 CSV 줄."""
    row = {column: "" for column in CSV_COLUMNS}
    row.update({"started_at": started_at, "elapsed_s": "0.0", "mode": "apply" if apply else "check", "pages_run": 0,
                "final_exit": 0, "note": "skipped_locked"})
    return row


def note_error_code(error: BaseException) -> str:
    """데우기 note에 넣을 짧은 오류 표시. PostgREST APIError면 그 code(예: 57014), 아니면 예외 이름.
    CSV·note 구분 글자(; = , 줄바꿈 공백)는 지운다. 오류 문장은 넣지 않는다(비밀 값이 섞일 수 있다)."""
    code = getattr(error, "code", None)
    text = str(code) if code not in (None, "") else type(error).__name__
    text = "".join(ch for ch in text if ch not in ";=,\r\n\t ")
    return text[:40] or type(error).__name__


def warmup_note(label: str, seconds: float | None = None, error: str | None = None) -> str:
    """warm_dog=0.42s 또는 warm_dog=error:57014."""
    return f"warm_{label}=error:{error}" if error is not None else f"warm_{label}={seconds:.2f}s"


def redact(text: str) -> str:
    """오류 문장에서 비밀 값(.env의 키)을 지운다."""
    text = str(text)
    for name in ("PUBLIC_API_SERVICE_KEY", "SUPABASE_URL", "SUPABASE_KEY"):
        secret = os.environ.get(name)
        if secret:
            text = text.replace(secret, "***")
    return text


# ----------------------------------------------------------------------------------------------
# 입출력 (잠금·파일·수집 도구 호출)
# ----------------------------------------------------------------------------------------------
def append_history(path: Path, row: dict) -> None:
    """CSV에 한 줄을 붙인다. 파일이 없거나 비어 있으면 머리글을 먼저 쓴다."""
    write_header = not path.exists() or path.stat().st_size == 0
    with open(path, "a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS, lineterminator="\n")
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def read_page_log(path: Path) -> dict | None:
    """쪽 처리 결과 JSON을 읽는다. 없거나 깨졌으면 None(도구가 로그를 쓰기 전에 오류로 끝난 경우)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def try_lock(path: str):
    """잠금 파일을 flock(LOCK_EX|LOCK_NB)으로 잡는다. 잡으면 열린 파일(끝날 때까지 들고 있는다), 이미 잡혀 있으면 None."""
    import fcntl

    handle = open(path, "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def default_page_runner(argv: list[str]) -> int:
    """api_to_db.py를 같은 프로세스에서 한 쪽 부른다. 예상 밖 예외는 키를 지워 출력하고 1로 돌려준다."""
    try:
        import api_to_db

        return api_to_db.run(api_to_db.parse_args(argv))
    except SystemExit:   # parse_args 오류(argparse는 2로 끝내지만 멈춤(2)과 헷갈리지 않게 오류 1로 본다)
        return 1
    except Exception as error:  # noqa: BLE001
        print(redact(f"예상 밖 오류(api_to_db): {type(error).__name__}: {error}"))
        print(redact(traceback.format_exc()))
        return 1


def default_format_runner(argv: list[str]) -> int:
    """public_data_format_check.py(읽기 전용)를 같은 프로세스에서 부른다."""
    try:
        import public_data_format_check

        return public_data_format_check.main(argv)
    except Exception as error:  # noqa: BLE001
        print(redact(f"예상 밖 오류(형식 검사): {type(error).__name__}: {error}"))
        return 2


def parse_vector(value) -> list[float] | None:
    """Supabase가 돌려준 vector 값(문자열 "[...]" 또는 목록)을 float 목록으로. 읽을 수 없으면 None."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, list) or not value:
        return None
    try:
        return [float(x) for x in value]
    except (TypeError, ValueError):
        return None


def pick_query_vector(client, animal_type: str) -> list[float] | None:
    """데우기 질의 벡터: 그 축종에서 db_created_at이 가장 늦은 행의 사진 1 SigLIP 2 벡터, 없으면 아무 행의 것(읽기 전용)."""
    for same_type in (True, False):
        query = client.table(WARMUP_TABLE).select(WARMUP_VECTOR_COLUMN).not_.is_(WARMUP_VECTOR_COLUMN, "null")
        if same_type:
            query = query.eq("upkindnm", animal_type)
        rows = query.order("db_created_at", desc=True).limit(1).execute().data or []
        vector = parse_vector(rows[0].get(WARMUP_VECTOR_COLUMN)) if rows else None
        if vector is not None:
            return vector
    return None


def warm_up(client, clock=time.perf_counter) -> list[str]:
    """공개 검색 RPC를 축종마다 1번 부르고(읽기 전용) note 목록을 돌려준다. 한 축종의 실패는 다음 축종을 막지 않는다."""
    notes = []
    for label, animal_type in WARMUP_TYPES:
        try:
            vector = pick_query_vector(client, animal_type)
            if vector is None:
                notes.append(warmup_note(label, error="no_vector"))
                print(f"데우기 {label}: 질의 벡터가 없어 건너뜁니다.")
                continue
            params = {
                "query_embedding": vector,
                "match_threshold": WARMUP_MATCH_THRESHOLD,
                "match_count": WARMUP_MATCH_COUNT,
                "p_org_name_prefix": None,
                "p_animal_type": animal_type,
            }
            start = clock()
            rows = client.rpc(WARMUP_RPC, params).select("desertionno,similarity").range(0, WARMUP_MATCH_COUNT - 1).execute().data
            seconds = clock() - start
            notes.append(warmup_note(label, seconds))
            print(f"데우기 {label}: {seconds:.2f}초, 결과 {len(rows or [])}행")
        except Exception as error:  # noqa: BLE001  데우기 실패는 수집 결과에 영향을 주지 않는다
            notes.append(warmup_note(label, error=note_error_code(error)))
            print(redact(f"데우기 {label} 실패(종료 코드는 그대로): {type(error).__name__}: {error}"))
    return notes


def default_warmup_runner() -> list[str]:
    """.env로 Supabase 클라이언트를 만들어 warm_up을 부른다(clip_service·모델을 올리지 않는다)."""
    import public_data_format_check

    return warm_up(public_data_format_check.make_client())


def run_warmup(warmup_runner) -> list[str]:
    """warmup_runner()를 부르고 note 목록을 돌려준다. 어떤 예외도 밖으로 내지 않는다."""
    try:
        notes = warmup_runner()
        return [str(note) for note in notes or []]
    except Exception as error:  # noqa: BLE001
        print(redact(f"데우기 실패(종료 코드는 그대로): {type(error).__name__}: {error}"))
        return [f"warm=error:{note_error_code(error)}"]


def collect(args, page_runner=default_page_runner, format_runner=default_format_runner, now=None,
            warmup_runner=default_warmup_runner) -> int:
    """정기 수집 한 번. page_runner(argv)->코드, format_runner(argv)->코드, warmup_runner()->note 목록은
    시험에서 가짜로 바꿀 수 있다."""
    started = (now or datetime.datetime.now)().astimezone()
    started_at = started.isoformat(timespec="seconds")
    stamp = started.strftime("%Y%m%d_%H%M%S")
    apply = not args.check
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    history = log_dir / HISTORY_NAME

    lock = try_lock(args.lock)
    if lock is None:
        append_history(history, build_skipped_row(started_at, apply))
        print(f"다른 수집이 도는 중이라(잠금 {args.lock}) 이번 차례는 건너뜁니다. 기록: {history}")
        return 0

    try:
        clock = time.monotonic()
        print(f"정기 수집 시작 {started_at} | 모드: {'apply' if apply else 'check'} | 최대 {args.max_pages}쪽 | 로그: {log_dir}")
        codes: list[int] = []
        page_logs: list[dict | None] = []
        max_pages_reached = False
        for page in range(1, args.max_pages + 1):
            page_log_path = log_dir / f"{stamp}_p{page}.json"
            print(f"--- {page}쪽 ---")
            code = page_runner(page_argv(page, str(page_log_path), apply))
            page_log = read_page_log(page_log_path)
            codes.append(code)
            page_logs.append(page_log)
            info = page_log or {}
            print(f"{page}쪽 종료 코드 {code} | 항목 {info.get('api_items')}/전체 {info.get('api_total')} | "
                  f"계획 {info.get('plan_summary')} | 결과 {info.get('counts')}")
            if decide_next_page(code, page_log, page, args.max_pages):
                print(f"{page}쪽 정상, 목록이 남아 다음 쪽을 받습니다.")
                continue
            if hit_max_pages(code, page_log, page, args.max_pages):
                max_pages_reached = True
                print(f"경고: 목록이 끝나지 않았지만 안전 상한 {args.max_pages}쪽에 닿아 멈춥니다. 못 받은 쪽이 있습니다.")
            elif page_ok(code, page_log):
                print(f"{page}쪽에서 목록이 끝났습니다(받은 쪽 {page}개).")
            else:
                print(f"{page}쪽에서 오류·멈춤·로그 없음으로 멈춥니다.")
            break

        print("--- 형식 검사(읽기 전용) ---")
        format_exit = format_runner(["--json", str(log_dir / f"{stamp}_format.json")])
        print("--- 데우기 검색(읽기 전용, 개·고양이 각 1번) ---")
        notes = build_notes(codes, page_logs, format_exit, max_pages_reached) + run_warmup(warmup_runner)
        row =build_csv_row(started_at, time.monotonic() - clock, apply, codes, page_logs, format_exit, notes)
        append_history(history, row)
        print(f"요약: {row}")
        print(f"기록: {history}")
        return int(row["final_exit"])
    finally:
        lock.close()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="공공 보호동물 데이터 정기 수집(api_to_db.py 래퍼, 목록 끝까지, 상한 15쪽)")
    parser.add_argument("--log-dir", required=True, help="처리 결과 JSON·collect_history.csv를 둘 폴더(Linux 경로)")
    parser.add_argument("--check", action="store_true", help="점검 모드(api_to_db.py를 --apply 없이 부른다, DB 쓰기 없음)")
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES_LIMIT, metavar="N",
                        help=f"한 번에 받을 최대 쪽 수(안전 상한, 1~{MAX_PAGES_LIMIT}, 기본 {MAX_PAGES_LIMIT})")
    parser.add_argument("--lock", default=DEFAULT_LOCK, help=f"잠금 파일(기본 {DEFAULT_LOCK})")
    args = parser.parse_args(argv)
    try:
        check_max_pages(args.max_pages)
    except ValueError as error:
        parser.error(str(error))
    return args


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    for noisy in ("httpx", "httpcore", "hpack"):   # DB 요청마다 긴 주소가 찍히는 것을 막는다
        logging.getLogger(noisy).setLevel(logging.WARNING)
    args = parse_args(argv)
    try:
        return collect(args)
    except Exception as error:  # noqa: BLE001
        print(redact(f"예상 밖 오류(scheduled_collect): {type(error).__name__}: {error}"))
        print(redact(traceback.format_exc()))
        return 1


if __name__ == "__main__":
    sys.exit(main())
