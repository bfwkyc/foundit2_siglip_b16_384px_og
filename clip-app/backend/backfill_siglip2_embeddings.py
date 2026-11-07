"""공공 테이블에서 SigLIP 2 벡터가 비어 있는(pending) 행을 채운다 (2026-11-07, 7단계 점검 뒤 후속).

SigLIP 2 수집 코드(api_to_db.py)가 생기기 전에 들어온 옛 행은 image_embedding_siglip2가 비어 있어
검색 RPC(match_api_animal_data_siglip2)에 나오지 않는다. 저장된 사진 주소로 사진을 다시 받아 같은
SigLIP 2 서비스(siglip2_service, 고정 가중치·fp16·L2 정규화)로 벡터를 만들어 채운다.

실행 (WSL, GPU 필요):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend && source .venv/bin/activate
    python backfill_siglip2_embeddings.py                      # 점검 모드: DB에 쓰지 않는다
    python backfill_siglip2_embeddings.py --verify-completed 5 # 이미 채워진 행 5개를 같은 경로로 다시 계산해 비교(읽기 전용)
    python backfill_siglip2_embeddings.py --apply --limit 10   # 10행만 쓴다
    python backfill_siglip2_embeddings.py --apply              # 남은 행을 모두 쓴다

쓰는 범위: image_embedding_siglip2_status='pending'인 행의 사진 1 칸(image_embedding_siglip2, _status, _error,
_created_at)과, 그 행의 사진 2 칸(image_embedding_2_siglip2, _status, _error, _created_at)뿐이다.
갱신은 desertionno와 status='pending' 조건으로 해서 다른 작업이 먼저 채운 행을 덮어쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv
from PIL import Image, UnidentifiedImageError

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")

TABLE_NAME = "api_animal_data_siglip_b_16_384px"
EMBEDDING_DIM = 1152
NORM_TOLERANCE = 1e-4
PAGE_SIZE = 500                 # PostgREST Max Rows(1000)보다 작게
REQUEST_PAUSE_SECONDS = 0.3     # 공개 보호소 서버에 한 장씩, 쉬면서 받는다
CONNECT_TIMEOUT, READ_TIMEOUT = 5, 30
MAX_IMAGE_BYTES = 30 * 1024 * 1024
BLOCKED_STREAK_LIMIT = 3        # 403·429가 연속 이 횟수면 멈춘다(차단을 우회하지 않는다)
ERROR_TEXT_LIMIT = 2000

# 슬롯별 열 이름. 사진 주소 열, 벡터 열, 상태 열, 오류 열, 시각 열.
SLOTS = {
    1: {
        "url": "popfile1",
        "vector": "image_embedding_siglip2",
        "status": "image_embedding_siglip2_status",
        "error": "image_embedding_siglip2_error",
        "created": "image_embedding_siglip2_created_at",
    },
    2: {
        "url": "popfile2",
        "vector": "image_embedding_2_siglip2",
        "status": "image_embedding_2_siglip2_status",
        "error": "image_embedding_2_siglip2_error",
        "created": "image_embedding_2_siglip2_created_at",
    },
}

# 결과 분류: 'failed'(다시 시도해도 소용없음, DB에 기록), 'retry'(일시 오류, 기록하지 않고 pending 유지), 'blocked'(차단 의심)
FAILED, RETRY, BLOCKED = "failed", "retry", "blocked"


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·GPU·네트워크 없음, test_backfill_siglip2.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def classify_http_status(status_code: int) -> str:
    """HTTP 상태 코드를 failed / retry / blocked로 나눈다."""
    if status_code in (403, 429):
        return BLOCKED
    if status_code in (404, 410):
        return FAILED
    if status_code == 408 or status_code >= 500:
        return RETRY
    if 400 <= status_code < 500:
        return FAILED
    return RETRY  # 2xx·3xx가 여기로 오면 호출 쪽 오류이므로 기록하지 않는다


def classify_exception(error: Exception) -> str:
    """사진을 받거나 해석하다 난 예외를 failed / retry / blocked로 나눈다."""
    if isinstance(error, requests.HTTPError):
        response = getattr(error, "response", None)
        return classify_http_status(response.status_code) if response is not None else RETRY
    if isinstance(error, (requests.Timeout, requests.ConnectionError,
                          requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError)):
        return RETRY
    if isinstance(error, (requests.exceptions.InvalidURL, requests.exceptions.MissingSchema,
                          requests.exceptions.InvalidSchema)):
        return FAILED  # 주소가 잘못됨
    if isinstance(error, (UnidentifiedImageError, Image.DecompressionBombError, ValueError, OSError)):
        return FAILED  # 이미지가 아니거나 깨진 파일
    return RETRY  # GPU 오류 등 예상 밖 예외는 기록하지 않고 pending으로 둔다


def validate_vector(vector) -> np.ndarray:
    """차원 1152, 유한값, L2 노름 1±1e-4가 아니면 ValueError."""
    array = np.asarray(vector, dtype=np.float64)
    if array.shape != (EMBEDDING_DIM,):
        raise ValueError(f"unexpected embedding shape {array.shape}, expected ({EMBEDDING_DIM},)")
    if not np.isfinite(array).all():
        raise ValueError("embedding contains NaN or Inf")
    norm = float(np.linalg.norm(array))
    if abs(norm - 1.0) > NORM_TOLERANCE:
        raise ValueError(f"embedding L2 norm {norm:.6f} is not 1")
    return array


def error_text(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:ERROR_TEXT_LIMIT]


def build_success_update(slot: int, vector, now_iso: str) -> dict:
    columns = SLOTS[slot]
    return {
        columns["vector"]: [float(value) for value in vector],
        columns["status"]: "completed",
        columns["error"]: None,
        columns["created"]: now_iso,
    }


def build_failure_update(slot: int, message: str) -> dict:
    columns = SLOTS[slot]
    return {columns["status"]: "failed", columns["error"]: message[:ERROR_TEXT_LIMIT]}


def select_targets(rows: list[dict], slots: tuple[int, ...]) -> list[dict]:
    """채울 (행, 슬롯) 목록. 범위는 사진 1이 pending인 행이고, 사진 2는 그 행에서 pending이며 주소가 있을 때만."""
    targets = []
    for row in sorted(rows, key=lambda item: str(item.get("desertionno"))):
        if row.get(SLOTS[1]["status"]) != "pending":
            continue
        for slot in slots:
            columns = SLOTS[slot]
            url = (row.get(columns["url"]) or "").strip()
            if row.get(columns["status"]) != "pending" or not url:
                continue
            targets.append({"desertionno": row["desertionno"], "slot": slot, "url": url})
    return targets


def limit_rows(targets: list[dict], row_limit: int | None) -> list[dict]:
    """--limit N: 처음 N개 행(desertionno 순)에 속한 대상만 남긴다."""
    if row_limit is None:
        return targets
    keep = []
    seen = []
    for target in targets:
        if target["desertionno"] not in seen:
            if len(seen) >= row_limit:
                continue
            seen.append(target["desertionno"])
        keep.append(target)
    return keep


class BlockedGuard:
    """403·429가 연속 limit번 나오면 멈추라고 알려 준다. 다른 결과가 나오면 세기를 처음부터 센다."""

    def __init__(self, limit: int = BLOCKED_STREAK_LIMIT):
        self.limit = limit
        self.streak = 0

    def record(self, outcome: str) -> bool:
        self.streak = self.streak + 1 if outcome == BLOCKED else 0
        return self.streak >= self.limit


def cosine(a, b) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def parse_vector_text(value) -> list[float] | None:
    """PostgREST가 돌려주는 vector(문자열 '[...]' 또는 리스트)를 리스트로."""
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else list(value)


# ----------------------------------------------------------------------------------------------
# 입출력 (DB·네트워크·GPU)
# ----------------------------------------------------------------------------------------------
def get_client():
    from supabase import create_client

    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in clip-app/backend/.env")
    return create_client(url, key)


def fetch_pending_rows(client) -> list[dict]:
    """사진 1이 pending인 행 전부(페이지로 나눠서)."""
    columns = ",".join([
        "desertionno", "popfile1", "popfile2",
        SLOTS[1]["status"], SLOTS[2]["status"],
    ])
    rows, start = [], 0
    while True:
        page = (
            client.table(TABLE_NAME).select(columns)
            .eq(SLOTS[1]["status"], "pending")
            .order("desertionno")
            .range(start, start + PAGE_SIZE - 1)
            .execute().data
        ) or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        start += PAGE_SIZE


def download_image(session: requests.Session, url: str) -> Image.Image:
    response = session.get(url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), stream=True)
    try:
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_content(chunk_size=65536):   # 상한을 넘으면 다 받기 전에 멈춘다
            size += len(chunk)
            if size > MAX_IMAGE_BYTES:
                raise ValueError(f"image is too large: more than {MAX_IMAGE_BYTES} bytes")
            chunks.append(chunk)
    finally:
        response.close()
    content = b"".join(chunks)
    with Image.open(BytesIO(content)) as image:
        return image.convert("RGB")


def embed_from_url(session: requests.Session, service, url: str) -> np.ndarray:
    image = download_image(session, url)
    vector = service.generate_image_embedding_from_image(image)
    return validate_vector(vector).astype(np.float32)


def apply_update(client, desertionno: str, slot: int, values: dict) -> bool:
    """행 하나의 슬롯 칸을 쓴다. status가 아직 pending일 때만 쓰고, 실제로 쓰였는지 돌려준다."""
    response = (
        client.table(TABLE_NAME).update(values)
        .eq("desertionno", desertionno)
        .eq(SLOTS[slot]["status"], "pending")
        .execute()
    )
    return bool(response.data)


def verify_completed(client, service, session, count: int) -> list[dict]:
    """이미 채워진 행의 사진 1을 같은 경로로 다시 계산해 저장된 벡터와 코사인을 비교한다(읽기 전용)."""
    rows = (
        client.table(TABLE_NAME)
        .select(f"desertionno,popfile1,{SLOTS[1]['vector']}")
        .eq(SLOTS[1]["status"], "completed")
        .order("desertionno")
        .limit(count)
        .execute().data
    ) or []
    results = []
    for row in rows:
        stored = parse_vector_text(row[SLOTS[1]["vector"]])
        try:
            fresh = embed_from_url(session, service, row["popfile1"])
            results.append({"desertionno": row["desertionno"], "cosine": round(cosine(stored, fresh), 6)})
        except Exception as error:
            results.append({"desertionno": row["desertionno"], "error": error_text(error)})
        time.sleep(REQUEST_PAUSE_SECONDS)
    return results


def run(args) -> int:
    client = get_client()
    slots = (1, 2) if args.slot == "both" else (int(args.slot),)
    rows = fetch_pending_rows(client)
    targets = limit_rows(select_targets(rows, slots), args.limit)
    row_count = len({target["desertionno"] for target in targets})
    mode = "쓰기(--apply)" if args.apply else "점검(DB에 쓰지 않음)"
    print(f"모드: {mode} | pending 행 {len(rows)}개 중 대상 행 {row_count}개, 사진 {len(targets)}장 (슬롯 {','.join(map(str, slots))})")

    from siglip2_service import get_siglip2_service

    service = get_siglip2_service()
    session = requests.Session()
    log = {"mode": mode, "started_at": datetime.now(timezone.utc).isoformat(), "events": [], "verify_completed": None}
    counts = {"completed": 0, "failed": 0, "retry": 0, "blocked": 0, "skipped_not_pending": 0}
    norms, guard, stopped = [], BlockedGuard(), False

    if args.verify_completed:
        log["verify_completed"] = verify_completed(client, service, session, args.verify_completed)
        cosines = [item["cosine"] for item in log["verify_completed"] if "cosine" in item]
        print(f"이미 채워진 행 {len(log['verify_completed'])}개 재계산: 코사인 최소 {min(cosines) if cosines else None}, "
              f"오류 {len(log['verify_completed']) - len(cosines)}개")

    for index, target in enumerate(targets, start=1):
        desertionno, slot, url = target["desertionno"], target["slot"], target["url"]
        event = {"desertionno": desertionno, "slot": slot, "url_tail": url.rsplit("/", 1)[-1]}
        try:
            vector = embed_from_url(session, service, url)
            norms.append(float(np.linalg.norm(vector)))
            outcome = "completed"
            update = build_success_update(slot, vector, datetime.now(timezone.utc).isoformat())
        except Exception as error:
            outcome = classify_exception(error)
            event["error"] = error_text(error)
            update = build_failure_update(slot, event["error"]) if outcome == FAILED else None

        if outcome == "completed" or outcome == FAILED:
            if args.apply:
                written = apply_update(client, desertionno, slot, update)
                if not written:
                    counts["skipped_not_pending"] += 1
                    event["outcome"] = "skipped_not_pending"
                    log["events"].append(event)
                    continue
            counts[outcome] += 1
        else:
            counts["blocked" if outcome == BLOCKED else "retry"] += 1
        event["outcome"] = outcome
        log["events"].append(event)

        if guard.record(outcome):
            print(f"403/429가 연속 {guard.limit}번 나와 멈춥니다. 차단을 우회하지 않습니다.")
            stopped = True
            break
        if index % 25 == 0:
            print(f"  진행 {index}/{len(targets)}: {counts}")
        time.sleep(REQUEST_PAUSE_SECONDS)

    log["counts"] = counts
    log["stopped_by_block"] = stopped
    log["vector_norm_min"] = min(norms) if norms else None
    log["vector_norm_max"] = max(norms) if norms else None
    log["finished_at"] = datetime.now(timezone.utc).isoformat()
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"결과: {counts}")
    if norms:
        print(f"벡터 L2 노름 최소 {min(norms):.6f}, 최대 {max(norms):.6f} (차원 {EMBEDDING_DIM})")
    failed = [(e["desertionno"], e["slot"], e.get("error", "")[:80]) for e in log["events"] if e.get("outcome") == FAILED][:10]
    if failed:
        print("failed 예시(최대 10개):", failed)
    print(f"로그: {log_path}")
    return 2 if stopped else 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="공공 테이블의 비어 있는 SigLIP 2 벡터 채우기")
    parser.add_argument("--apply", action="store_true", help="DB에 쓴다(없으면 점검 모드)")
    parser.add_argument("--limit", type=int, default=None, metavar="N", help="처음 N개 행(desertionno 순)만 처리")
    parser.add_argument("--slot", choices=("1", "2", "both"), default="both", help="사진 1, 사진 2, 또는 둘 다(기본)")
    parser.add_argument("--verify-completed", type=int, default=0, metavar="N",
                        help="이미 채워진 행 N개를 같은 경로로 다시 계산해 저장된 벡터와 비교(읽기 전용)")
    parser.add_argument("--log", default=str(Path(tempfile.gettempdir()) / f"backfill_siglip2_{datetime.now():%Y%m%d_%H%M%S}.json"),
                        help="처리 결과 JSON 경로(되돌리기 목록)")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit는 1 이상이어야 합니다")
    if args.verify_completed < 0:
        parser.error("--verify-completed는 0 이상이어야 합니다")
    return args


if __name__ == "__main__":
    sys.exit(run(parse_args()))
