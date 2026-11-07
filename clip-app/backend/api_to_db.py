"""공공 API(농림축산식품부 유기동물 조회)에서 동물 정보를 받아 SigLIP 2 벡터와 함께 Supabase 공공 테이블에 저장한다.

SigLIP 1(768차원) 모델은 올리지 않고 SigLIP 1 칸(image_embedding, image_embedding_2)은 새 행에서 비워 둔다
(기획서 §4.2, 2026-11-07). 사진 1·2의 SigLIP 2 벡터(1152차원)만 만든다.

실행 (WSL, GPU 필요):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend && source .venv/bin/activate
    python api_to_db.py                          # 점검 모드: API와 DB를 읽기만 한다(사진·GPU·DB 쓰기 없음)
    python api_to_db.py --apply --limit 10       # API 목록의 처음 10개 항목만 처리해 저장
    python api_to_db.py --apply                  # 목록 전체 처리

처리 규칙
- 새 행: 사진 1의 SigLIP 2 벡터가 만들어졌을 때만 저장한다. 사진 2는 실패해도 저장하고 상태를 기록한다.
- 이미 있는 행: 사진 주소가 같고 해당 칸이 completed(또는 failed)면 사진을 다시 받지 않고 메타데이터(처리 상태·
  공고일 등)와 갱신 시각만 고친다. API 값이 None(항목이 없음)인 메타데이터 칸은 DB 값을 그대로 둔다(빈 문자열은 쓴다).
  주소가 바뀌었거나 칸이 pending이면 그 칸만 다시 계산한다. 주소가 바뀐 칸의 계산이 끝나지 않으면(일시 오류·차단·
  중단) 사진 주소도 바꾸지 않아 옛 벡터와 새 주소가 어긋나지 않게 한다.
- 이번 목록에 없는 기존 행은 건드리지 않는다(개수만 보고).
- 403·429가 연속 3번이면 멈춘다(차단을 우회하지 않는다). 공공 API 키는 출력하지 않는다.
- 처리 결과 JSON(--log)은 10건마다, 그리고 끝나거나 중단될 때 쓴다(되돌리기 목록: 새로 넣은 desertionno와 갱신 전 값).
"""
from __future__ import annotations

import argparse
import atexit
import datetime
import json
import logging
import os
import ssl
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.parse import quote, quote_plus

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager

import backfill_siglip2_embeddings as bf

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")

TARGET_TABLE_NAME = "api_animal_data_siglip_b_16_384px"
PUBLIC_API_NUM_ROWS_ENV = "PUBLIC_API_NUM_ROWS"
API_BASE_URL = "https://apis.data.go.kr/1543061/abandonmentPublicService_v2/abandonmentPublic_v2"
API_MAX_ROWS = 1000
API_TIMEOUT_SECONDS = 30
EXISTING_CHUNK = 100            # .in_() 한 번에 조회할 desertionno 개수
UNIQUE_VIOLATION = "23505"
DB_ERROR_STREAK_LIMIT = 5
LOG_EVERY = 10                  # 처리 결과 JSON을 이만큼마다 쓴다

# 메타데이터 키(snake_case). DB 열 이름은 db_column()으로 바꾼다. kind_full_nm은 DB에 넣지 않는다(예전부터 제외).
METADATA_KEYS = [
    "happen_dt", "happen_place", "up_kind_cd", "up_kind_nm", "kind_cd", "kind_nm", "color_cd", "age", "weight",
    "notice_no", "notice_sdt", "notice_edt", "popfile1", "popfile2", "rfid_cd", "process_state", "sex_cd",
    "neuter_yn", "special_mark", "care_reg_no", "care_nm", "care_tel", "care_addr", "care_owner_nm", "org_nm",
    "etc_bigo", "upd_tm",
]
PHOTO_KEYS = ("popfile1", "popfile2")
PHOTO_KEY_OF_SLOT = {1: "popfile1", 2: "popfile2"}


class ApiError(RuntimeError):
    """공공 API 호출·응답 오류. 메시지에는 API 키가 들어가지 않는다."""


# Custom HTTPAdapter: 공공 API 서버와 연결하려면 SSL 보안 수준을 낮춰야 한다(.cursor/rules/8. 공공 api 처리 과정.mdc).
class CustomTLSAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False):
        context = ssl.create_default_context()
        context.set_ciphers('DEFAULT@SECLEVEL=1')  # 보안 수준을 낮춰 오래된 암호화 방식도 허용
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_context=context,
        )


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·GPU·네트워크 없음, test_api_to_db.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def db_column(py_key: str) -> str:
    """snake_case 키를 DB 열 이름으로. 예: 'happen_dt' → 'happendt'."""
    return py_key.lower().replace("_", "")


def map_api_item(api_item: dict) -> dict:
    """API 항목 하나를 snake_case 키의 dict로 옮긴다(예전 process_animal_data의 매핑 규칙 그대로)."""
    raw_number = api_item.get("desertionNo")
    desertion_no = str(raw_number).strip() if raw_number not in (None, "") else None  # DB 열이 text라 문자열로 맞춘다
    return {
        "desertion_no": desertion_no or None,
        "happen_dt": api_item.get("happenDt"),
        "happen_place": api_item.get("happenPlace"),
        "kind_full_nm": api_item.get("kindFullNm", api_item.get("kindCd")),
        "up_kind_cd": api_item.get("upKindCd") or api_item.get("upkindCd"),
        "up_kind_nm": api_item.get("upKindNm"),
        "kind_cd": api_item.get("kindCd"),
        "kind_nm": api_item.get("kindNm"),
        "color_cd": api_item.get("colorCd"),
        "age": api_item.get("age"),
        "weight": api_item.get("weight"),
        "notice_no": api_item.get("noticeNo"),
        "notice_sdt": api_item.get("noticeSdt"),
        "notice_edt": api_item.get("noticeEdt"),
        "popfile1": api_item.get("popfile1"),
        "popfile2": api_item.get("popfile2"),
        "rfid_cd": api_item.get("rfidCd"),
        "process_state": api_item.get("processState"),
        "sex_cd": api_item.get("sexCd"),
        "neuter_yn": api_item.get("neuterYn"),
        "special_mark": api_item.get("specialMark"),
        "care_reg_no": api_item.get("careRegNo"),
        "care_nm": api_item.get("careNm"),
        "care_tel": api_item.get("careTel"),
        "care_addr": api_item.get("careAddr"),
        "care_owner_nm": api_item.get("careOwnerNm"),
        "org_nm": api_item.get("orgNm"),
        "etc_bigo": api_item.get("etcBigo"),
        "upd_tm": api_item.get("updTm"),
    }


def to_db_columns(mapped: dict) -> dict:
    """매핑된 dict를 DB 열 이름 dict로(desertionno + 메타데이터). SigLIP 1 칸은 만들지 않는다."""
    row = {"desertionno": mapped.get("desertion_no")}
    for key in METADATA_KEYS:
        row[db_column(key)] = mapped.get(key)
    return row


def parse_api_response(data: dict) -> tuple[list[dict], int | None]:
    """API 응답에서 (항목 리스트, 전체 개수)를 꺼낸다. 결과 코드가 00이 아니면 ApiError."""
    header = (data.get("response") or {}).get("header") or {}
    if header.get("resultCode") != "00":
        raise ApiError(f"API error: {header.get('resultMsg', 'Unknown API error')} (ResultCode: {header.get('resultCode')})")
    body = (data.get("response") or {}).get("body") or {}
    items = body.get("items")
    if not items:                       # 결과가 없으면 items가 빈 문자열로 올 수 있다
        item_list = []
    else:
        item_list = items.get("item", []) if isinstance(items, dict) else []
        if isinstance(item_list, dict):  # 항목이 하나면 dict로 온다
            item_list = [item_list]
    total = body.get("totalCount")
    try:
        total = int(total) if total is not None else None
    except (TypeError, ValueError):
        total = None
    return [item for item in item_list if isinstance(item, dict)], total


def dedupe_items(mapped_items: list[dict]) -> list[dict]:
    """같은 desertion_no가 여러 번 오면 처음 것만 남긴다. desertion_no가 없는 항목은 그대로 둔다(계획 단계에서 건너뜀)."""
    seen, result = set(), []
    for item in mapped_items:
        key = item.get("desertion_no")
        if key:
            if key in seen:
                continue
            seen.add(key)
        result.append(item)
    return result


def plan_item(mapped: dict, existing: dict | None) -> dict:
    """항목 하나의 처리 계획. action: skip_invalid / skip_no_photo / insert / refresh, embed: 벡터를 만들 사진 목록."""
    if not mapped.get("desertion_no"):
        return {"action": "skip_invalid", "embed": []}
    urls = {slot: (mapped.get(bf.SLOTS[slot]["url"]) or "").strip() for slot in (1, 2)}
    if existing is None:
        if not urls[1]:
            return {"action": "skip_no_photo", "embed": []}
        embed = [{"slot": 1, "url": urls[1], "url_changed": False}]
        if urls[2]:
            embed.append({"slot": 2, "url": urls[2], "url_changed": False})
        return {"action": "insert", "embed": embed}
    embed = []
    for slot in (1, 2):
        url = urls[slot]
        if not url:
            continue
        columns = bf.SLOTS[slot]
        changed = (existing.get(columns["url"]) or "").strip() != url
        pending = existing.get(columns["status"]) in (None, "pending")
        if changed or pending:
            embed.append({"slot": slot, "url": url, "url_changed": changed})
    return {"action": "refresh", "embed": embed}


def build_insert_row(mapped: dict, slot_updates: dict[int, dict], now_iso: str) -> dict:
    """새 행. 메타데이터 + 수집 시각 + 슬롯별 SigLIP 2 칸. SigLIP 1 칸은 넣지 않는다(DB가 비워 둔다)."""
    row = to_db_columns(mapped)
    row["api_data_retrieved_at"] = now_iso
    for values in slot_updates.values():
        row.update(values)
    return row


def held_photo_slots(embed_targets: list[dict], slot_updates: dict[int, dict]) -> set[int]:
    """주소가 바뀌었는데 계산 결과(성공·영구 실패)가 없는 칸. 이 칸의 사진 주소는 바꾸지 않는다."""
    return {target["slot"] for target in embed_targets if target["url_changed"] and target["slot"] not in slot_updates}


def build_existing_update(mapped: dict, slot_updates: dict[int, dict], now_iso: str,
                          hold_photo_slots: frozenset | set = frozenset()) -> dict:
    """이미 있는 행의 갱신 값.
    - API 값이 None(항목이 없음)인 메타데이터 칸은 갱신하지 않는다(빈 문자열은 쓴다).
    - 사진 주소는 API 값이 있고 hold_photo_slots에 없는 칸만 바꾼다.
    """
    update = {db_column(key): mapped.get(key) for key in METADATA_KEYS
              if key not in PHOTO_KEYS and mapped.get(key) is not None}
    for slot, key in PHOTO_KEY_OF_SLOT.items():
        if slot not in hold_photo_slots and (mapped.get(key) or "").strip():
            update[db_column(key)] = mapped[key]
    update["api_data_retrieved_at"] = now_iso
    update["db_updated_at"] = now_iso
    for values in slot_updates.values():
        update.update(values)
    return update


def before_values(existing: dict, update: dict) -> dict:
    """되돌리기용: 갱신하는 칸의 지금 값(벡터 칸은 너무 크므로 뺀다)."""
    vector_columns = {bf.SLOTS[slot]["vector"] for slot in (1, 2)}
    return {key: existing.get(key) for key in update if key in existing and key not in vector_columns}


def redact_secret(text: str, secret: str | None) -> str:
    """오류 메시지에서 비밀값(원문, URL 인코딩형)을 지운다."""
    if not secret:
        return text
    for variant in {secret, quote(secret, safe=""), quote_plus(secret)}:
        text = text.replace(variant, "***")
    return text


def get_public_api_num_rows(raw_value: str | None = None) -> int:
    """공공 API에서 받을 행 수(환경 변수 PUBLIC_API_NUM_ROWS, 기본 10)."""
    if raw_value is None:
        raw_value = os.getenv(PUBLIC_API_NUM_ROWS_ENV, "10")
    try:
        num_of_rows = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{PUBLIC_API_NUM_ROWS_ENV} must be an integer: {raw_value}") from exc
    if num_of_rows < 1:
        raise ValueError(f"{PUBLIC_API_NUM_ROWS_ENV} must be greater than 0: {num_of_rows}")
    return num_of_rows


def key_range(values: list[str | None]) -> tuple[str | None, str | None]:
    present = [value for value in values if value]
    return (min(present), max(present)) if present else (None, None)


# ----------------------------------------------------------------------------------------------
# 입출력 (API·DB·사진·GPU)
# ----------------------------------------------------------------------------------------------
def make_session() -> requests.Session:
    session = requests.Session()
    session.mount("http://", CustomTLSAdapter())
    session.mount("https://", CustomTLSAdapter())
    return session


def fetch_page(session: requests.Session, api_key: str, num_rows: int, page_no: int) -> tuple[list[dict], int | None]:
    """공공 API 한 쪽을 받는다. 오류 메시지에서 API 키를 지운다."""
    params = {"serviceKey": api_key, "_type": "json", "numOfRows": str(num_rows), "pageNo": str(page_no)}
    try:
        response = session.get(API_BASE_URL, params=params, timeout=API_TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        raise ApiError(redact_secret(f"API call failed: {type(error).__name__}: {error}", api_key)) from None
    return parse_api_response(data)


def existing_select_columns() -> str:
    columns = ["desertionno"] + [db_column(key) for key in METADATA_KEYS]
    for slot in (1, 2):   # 되돌리기용으로 슬롯의 상태·오류·시각 칸의 옛 값도 읽는다(벡터 칸은 뺀다)
        columns += [bf.SLOTS[slot]["status"], bf.SLOTS[slot]["error"], bf.SLOTS[slot]["created"]]
    columns += ["api_data_retrieved_at", "db_updated_at"]
    return ",".join(dict.fromkeys(columns))


def fetch_existing(client, desertion_nos: list[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for start in range(0, len(desertion_nos), EXISTING_CHUNK):
        chunk = desertion_nos[start:start + EXISTING_CHUNK]
        rows = client.table(TARGET_TABLE_NAME).select(existing_select_columns()).in_("desertionno", chunk).execute().data or []
        for row in rows:
            found[row["desertionno"]] = row
    return found


def count_table_rows(client) -> int:
    response = client.table(TARGET_TABLE_NAME).select("desertionno", count="exact").limit(1).execute()
    return int(response.count or 0)


def embed_slots(session, service, targets: list[dict], guard) -> tuple[dict[int, dict], dict, bool]:
    """사진 목록의 벡터를 만든다. (슬롯별 갱신 값, 결과, 차단 의심으로 멈춰야 하는지)를 돌려준다.
    성공은 성공 값, 영구 실패는 실패 값을 slot_updates에 넣고, 일시 오류·차단은 넣지 않는다."""
    slot_updates: dict[int, dict] = {}
    outcomes: dict = {}
    for target in targets:
        slot = target["slot"]
        try:
            vector = bf.embed_from_url(session, service, target["url"])
            slot_updates[slot] = bf.build_success_update(slot, vector, datetime.datetime.now(datetime.timezone.utc).isoformat())
            outcomes[slot] = "completed"
        except Exception as error:
            outcome = bf.classify_exception(error)
            outcomes[slot] = outcome
            if outcome == bf.FAILED:
                values = bf.build_failure_update(slot, bf.error_text(error))
                if target["url_changed"]:
                    values[bf.SLOTS[slot]["vector"]] = None   # 주소가 바뀌었으니 옛 벡터는 새 사진과 맞지 않는다
                slot_updates[slot] = values
            outcomes[f"{slot}_error"] = bf.error_text(error)
        if guard.record(outcomes[slot]):
            return slot_updates, outcomes, True
        time.sleep(bf.REQUEST_PAUSE_SECONDS)
    return slot_updates, outcomes, False


def run(args) -> int:
    api_key = os.environ.get("PUBLIC_API_SERVICE_KEY")
    if not api_key:
        print("PUBLIC_API_SERVICE_KEY가 .env에 없습니다.")
        return 1
    client = bf.get_client()
    num_rows = args.num_rows or get_public_api_num_rows()
    mode = "쓰기(--apply)" if args.apply else "점검(사진·GPU·DB 쓰기 없음)"
    print(f"모드: {mode} | 요청: numOfRows={num_rows}, pageNo={args.page}" + (f", 처음 {args.limit}개만" if args.limit else ""))

    api_session = make_session()
    try:
        api_items, total_count = fetch_page(api_session, api_key, num_rows, args.page)
    except ApiError as error:
        print(str(error))
        return 1
    mapped_all = dedupe_items([map_api_item(item) for item in api_items])
    print(f"API 응답: 항목 {len(api_items)}개(중복 제거 후 {len(mapped_all)}개), 전체 {total_count}개")
    first_last = [item.get("desertion_no") for item in mapped_all[:2] + mapped_all[-2:]]
    print("API 순서 확인(앞 2개·뒤 2개 desertionNo):", first_last)
    print("공고 시작일 범위:", key_range([item.get("notice_sdt") for item in mapped_all]),
          "| 발견일 범위:", key_range([item.get("happen_dt") for item in mapped_all]))

    ids_all = [item["desertion_no"] for item in mapped_all if item.get("desertion_no")]
    existing = fetch_existing(client, ids_all)
    db_total = count_table_rows(client)
    selected = mapped_all[:args.limit] if args.limit else mapped_all
    plans = [plan_item(item, existing.get(item.get("desertion_no"))) for item in selected]
    summary = {action: sum(1 for plan in plans if plan["action"] == action)
               for action in ("insert", "refresh", "skip_no_photo", "skip_invalid")}
    refresh_embed = sum(1 for plan in plans if plan["action"] == "refresh" and plan["embed"])
    photos = sum(len(plan["embed"]) for plan in plans)
    not_in_list = db_total - len(existing)
    print(f"계획(대상 {len(selected)}개): 새 행 {summary['insert']}, 이미 있음 {summary['refresh']} "
          f"(그중 사진 다시 계산 필요 {refresh_embed}), 사진 없음 건너뜀 {summary['skip_no_photo']}, 번호 없음 {summary['skip_invalid']}")
    print(f"받아야 할 사진 {photos}장 | DB 전체 {db_total}행 중 이번 목록에 있는 행 {len(existing)}개, 없는 행 {not_in_list}개(건드리지 않음)")

    log = {"mode": mode, "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "request": {"num_rows": num_rows, "page": args.page, "limit": args.limit},
           "api_items": len(api_items), "api_total": total_count, "db_total_before": db_total,
           "plan_summary": summary, "photos_planned": photos, "events": []}
    counts = {"inserted": 0, "refreshed": 0, "skipped": 0, "photo1_failed": 0, "photo1_retry": 0, "db_errors": 0, "unchanged_skipped_race": 0}
    state = {"stopped": False, "finished": False}
    log_path = Path(args.log)

    def write_log():
        log["counts"] = counts
        log["stopped"] = state["stopped"]
        log["finished"] = state["finished"]
        log["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    write_log()
    if args.apply and plans:
        service = None
        if photos:   # 사진을 받을 일이 없으면(메타데이터만 갱신) GPU 모델을 올리지 않는다
            from siglip2_service import get_siglip2_service

            service = get_siglip2_service()
        photo_session = make_session()
        guard, db_error_streak = bf.BlockedGuard(), 0
        try:
            for index, (item, plan) in enumerate(zip(selected, plans), start=1):
                desertion_no = item.get("desertion_no")
                event = {"desertionno": desertion_no, "action": plan["action"], "slots": {}}
                if plan["action"] not in ("insert", "refresh"):
                    counts["skipped"] += 1
                    event["outcome"] = plan["action"]
                    log["events"].append(event)
                    continue
                slot_updates, outcomes, stop = embed_slots(photo_session, service, plan["embed"], guard)
                event["slots"] = dict(outcomes)
                now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
                try:
                    if plan["action"] == "insert":
                        if outcomes.get(1) != "completed":
                            counts["photo1_failed" if outcomes.get(1) == bf.FAILED else "photo1_retry"] += 1
                            event["outcome"] = "not_saved_photo1_" + str(outcomes.get(1))
                        else:
                            row = build_insert_row(item, slot_updates, now_iso)
                            client.table(TARGET_TABLE_NAME).insert(row).execute()
                            counts["inserted"] += 1
                            event["outcome"] = "inserted"
                    else:
                        old = existing[desertion_no]
                        hold = held_photo_slots(plan["embed"], slot_updates)
                        update = build_existing_update(item, slot_updates, now_iso, hold)
                        event["before"] = before_values(old, update)
                        if hold:
                            event["photo_url_held_slots"] = sorted(hold)
                        client.table(TARGET_TABLE_NAME).update(update).eq("desertionno", desertion_no).execute()
                        counts["refreshed"] += 1
                        event["outcome"] = "refreshed"
                    db_error_streak = 0
                except Exception as error:
                    code = getattr(error, "code", None)
                    if plan["action"] == "insert" and code == UNIQUE_VIOLATION:
                        counts["unchanged_skipped_race"] += 1
                        event["outcome"] = "already_inserted_by_other"
                    else:
                        counts["db_errors"] += 1
                        db_error_streak += 1
                        event["outcome"] = "db_error"
                        event["error"] = f"{type(error).__name__}: {str(error)[:300]}"
                        if db_error_streak >= DB_ERROR_STREAK_LIMIT:
                            print(f"DB 오류가 연속 {DB_ERROR_STREAK_LIMIT}번 나와 멈춥니다.")
                            state["stopped"] = True
                log["events"].append(event)
                if stop:
                    print(f"403/429가 연속 {guard.limit}번 나와 멈춥니다. 차단을 우회하지 않습니다.")
                    state["stopped"] = True
                if index % LOG_EVERY == 0:
                    write_log()
                if state["stopped"]:
                    break
                if index % 25 == 0:
                    print(f"  진행 {index}/{len(selected)}: {counts}")
            state["finished"] = True
        finally:
            write_log()   # 끝났을 때뿐 아니라 Ctrl-C·예외로 끊겼을 때도 되돌리기 목록을 남긴다
    else:
        state["finished"] = True
        write_log()

    if args.apply:
        print(f"결과: {counts}")
    print(f"로그: {log_path}")
    return 2 if state["stopped"] else 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="공공 API 유기동물 데이터를 SigLIP 2 벡터와 함께 저장")
    parser.add_argument("--apply", action="store_true", help="사진을 받고 DB에 쓴다(없으면 점검 모드)")
    parser.add_argument("--num-rows", type=int, default=None, metavar="N", help=f"한 쪽에서 받을 개수(1~{API_MAX_ROWS}, 기본 환경 변수 {PUBLIC_API_NUM_ROWS_ENV})")
    parser.add_argument("--page", type=int, default=1, metavar="N", help="API 쪽 번호(기본 1)")
    parser.add_argument("--limit", type=int, default=None, metavar="N", help="API 목록의 처음 N개 항목만 처리")
    parser.add_argument("--log", default=str(Path(tempfile.gettempdir()) / f"api_to_db_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"),
                        help="처리 결과 JSON 경로(되돌리기 목록)")
    args = parser.parse_args(argv)
    if args.num_rows is not None and not 1 <= args.num_rows <= API_MAX_ROWS:
        parser.error(f"--num-rows는 1~{API_MAX_ROWS}이어야 합니다")
    if args.page < 1:
        parser.error("--page는 1 이상이어야 합니다")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit는 1 이상이어야 합니다")
    return args


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    for noisy in ("httpx", "httpcore", "hpack"):   # DB 요청마다 긴 주소가 찍히는 것을 막는다
        logging.getLogger(noisy).setLevel(logging.WARNING)
    started = time.perf_counter()
    atexit.register(lambda: logging.info("api_to_db.py total elapsed time: %.2f seconds", time.perf_counter() - started))
    try:
        return run(parse_args(argv))
    except Exception as error:
        key = os.environ.get("PUBLIC_API_SERVICE_KEY")
        print(redact_secret(f"예상 밖 오류: {type(error).__name__}: {error}", key))
        print(redact_secret(traceback.format_exc(), key))
        return 1


if __name__ == "__main__":
    sys.exit(main())
