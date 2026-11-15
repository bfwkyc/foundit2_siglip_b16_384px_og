"""누운 화소 + EXIF 회전 표시 사진을 `open_upright_rgb`가 바로 선 사진과 같은 벡터로 만드는지 잰다 (2026-11-15).
읽기 전용(DB는 SELECT만, 사진 받기, GPU).

기획: 참고 문서/261115_사진회전_EXIF처리_기획.md 6.3절

- 공공 표에서 사진 1 주소가 있는 개·고양이를 씨앗 20261115로 축종 비율대로 뽑는다(기본 50마리, 상한 200).
  뽑기는 회전 시험 도구의 `stratified_sample`(가장 큰 나머지 방식)을 그대로 쓴다. 공공 API 목록은 부르지 않는다.
- 사진 1을 보호소 서버에서 한 장씩 받고 사이에 0.3초 쉰다. 403·429가 3번 이어지면 멈춘다. 받은 사진은 파일로 저장하지 않는다.
  예외: `--live-dir`을 주면 쓸 수 있는 첫 사진(가로·세로가 다른 것) 한 장으로 실제 서버 확인(6.4절)용 파일을 만든다.
- 받은 사진에 이미 회전 표시(1이 아닌 값)가 있으면 기준이 흔들리므로 빼고 값별 개수만 센다.
- 바로 선 사진 U로 표시 3·6·8마다 "누운 화소 + 표시" 파일을 메모리에서 만든다. 주 비교는 PNG(무손실, EXIF 넣음),
  참고로 JPEG(품질 95). 먼저 설치된 Pillow에서 PNG의 표시가 다시 읽히고 세워지는지 확인한다. 안 되면 JPEG만 쓴다.
- 벡터: 기준 = U를 같은 형식으로 표시 없이 저장해 `open_upright_rgb`로 연 것, 고친 길 = 누운 파일을 `open_upright_rgb`로,
  옛 길 = 누운 파일을 `Image.open(...).convert("RGB")`로. 모두 운영과 같은 `siglip2_service`를 쓴다.

실행 (WSL, GPU):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend && source .venv/bin/activate
    python exif_fix_check.py --out "<결과 폴더>"                       # 50장
    python exif_fix_check.py --out "<결과 폴더>" --max-photos 3        # 빠른 확인
    python exif_fix_check.py --out "<결과 폴더>" --live-dir "<폴더>"   # 실제 서버 확인용 파일도 만든다

종료 코드: 0 정상, 1 오류(쓸 수 있는 사진이 하나도 없을 때 포함), 2 차단 의심(403·429 3번)으로 멈춤.
기대(PNG 화소 같음·코사인 0.999 이상)를 못 채워도 종료 코드는 0이다. results.json의 `expectations`와 요약을 본다.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import logging
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import PIL
from PIL import Image

import backfill_siglip2_embeddings as bf
import model_swap_compare as ms
import prompt_catalog as pc
import rotation_robustness_check as rr
import user_image_io as uio

logger = logging.getLogger("exif_fix_check")

SEED = 20261115
MAX_PHOTOS_DEFAULT = 50
MAX_PHOTOS_LIMIT = 200          # 시험 때 받는 사진 상한(`2. 프로젝트 가이드라인.mdc` 5.8)
FIXED_COS = 0.999               # 회전 시험 기준 확인과 같은 기준
ORIENTATIONS = (3, 6, 8)
# 누운 화소 만들기 = exif_transpose가 그 표시에 하는 변환의 반대(PIL의 ROTATE_n은 반시계 방향).
# exif_transpose: 3 → ROTATE_180, 6 → ROTATE_270, 8 → ROTATE_90.
LYING_TRANSPOSE = {
    3: Image.Transpose.ROTATE_180,
    6: Image.Transpose.ROTATE_90,
    8: Image.Transpose.ROTATE_270,
}
FORMATS = ("png", "jpeg")
PIL_FORMAT = {"png": "PNG", "jpeg": "JPEG"}
JPEG_QUALITY = 95
TIMING_REPEATS = 3              # 여는 시간은 3번 재서 가장 짧은 값(다른 일에 끼인 잡음을 줄인다)
LARGE_SIZE = (4032, 3024)       # 참고: 휴대폰 사진 크기(12MP) 합성 시간
LARGE_REPEATS = 5
SEARCH_TYPES = ("dog", "cat")
USER_TABLE = "upload_user_siglip_b_16_384px"   # app.py USER_IMAGE_TABLE과 같다(app을 불러오지 않으려고 따로 적는다)
LIVE_ORIENTATION = 6
DB_PAGE_SIZE = 1000


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·네트워크·GPU 없음, test_exif_fix_check.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def check_max_photos(value: int) -> int:
    if not 1 <= value <= MAX_PHOTOS_LIMIT:
        raise ValueError(f"--max-photos는 1~{MAX_PHOTOS_LIMIT}이어야 합니다(시험 사진 상한)")
    return value


def lying_pixels(upright: Image.Image, orientation: int) -> Image.Image:
    """표시 `orientation`을 따르면 `upright`가 되는 누운 화소."""
    return upright.transpose(LYING_TRANSPOSE[orientation])


def encode(image: Image.Image, fmt: str, orientation: int | None = None) -> bytes:
    """메모리에서 PNG 또는 JPEG(품질 95) 바이트로 저장한다. `orientation`을 주면 EXIF 0x0112를 넣는다."""
    options = {"quality": JPEG_QUALITY} if fmt == "jpeg" else {}
    if orientation is not None:
        exif = Image.Exif()
        exif[uio.EXIF_ORIENTATION_TAG] = orientation
        options["exif"] = exif.tobytes()
    buffer = BytesIO()
    image.save(buffer, format=PIL_FORMAT[fmt], **options)
    return buffer.getvalue()


def old_open(image_bytes: bytes) -> Image.Image:
    """고치기 전 업로드 길: 회전 표시를 보지 않고 연다."""
    return Image.open(BytesIO(image_bytes)).convert("RGB")


def _probe_image() -> Image.Image:
    """가로 6 × 세로 4, 왼쪽 위 2×2만 빨강, 나머지 파랑."""
    image = Image.new("RGB", (6, 4), (0, 0, 255))
    for x in range(2):
        for y in range(2):
            image.putpixel((x, y), (255, 0, 0))
    return image


def format_exif_supported(fmt: str) -> dict:
    """설치된 Pillow에서 이 형식에 넣은 표시가 다시 읽히고, open_upright_rgb가 원래 그림으로 세우는지 본다.

    JPEG는 손실이 있어 화소가 아니라 크기와 빨강 칸 위치로 본다.
    """
    upright = _probe_image()
    checks = {}
    for orientation in ORIENTATIONS:
        data = encode(lying_pixels(upright, orientation), fmt, orientation)
        tag = uio.exif_orientation(data)
        fixed = uio.open_upright_rgb(data)
        if fmt == "png":
            restored = fixed.size == upright.size and np.array_equal(np.asarray(fixed), np.asarray(upright))
        else:
            red = fixed.size == upright.size and fixed.getpixel((0, 0))[0] > 200 and fixed.getpixel((5, 3))[2] > 200
            restored = bool(red)
        checks[str(orientation)] = {"tag_read": tag, "restored": bool(restored)}
    supported = all(c["tag_read"] == int(o) and c["restored"] for o, c in checks.items())
    return {"supported": supported, "checks": checks}


def is_already_rotated(orientation: int | None) -> bool:
    """받은 사진에 이미 1이 아닌 회전 표시가 있는가(0·9 같은 값도 뺀다)."""
    return orientation not in (None, 1)


def eligible_indices(rows: list[dict]) -> list[int]:
    """개·고양이이고 사진 1 주소가 있는 행."""
    return [i for i, row in enumerate(rows)
            if row["animal_type"] in SEARCH_TYPES and (row.get("popfile1") or "").strip()]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(ms.unit(a) @ ms.unit(b))


def stats(values: list[float], digits: int = 6) -> dict:
    if not values:
        return {"count": 0, "median": None, "min": None, "max": None}
    array = np.asarray(values, dtype=np.float64)
    return {"count": len(values), "median": round(float(np.median(array)), digits),
            "min": round(float(array.min()), digits), "max": round(float(array.max()), digits)}


def best_time_ms(fn, data: bytes, repeats: int) -> float:
    best = None
    for _ in range(repeats):
        start = time.perf_counter()
        fn(data)
        elapsed = (time.perf_counter() - start) * 1000.0
        best = elapsed if best is None else min(best, elapsed)
    return best


def aggregate(photos: list[dict], formats: tuple[str, ...]) -> dict:
    """사진별 기록(photos[i]["formats"][fmt][tag])을 형식별·표시별로 모은다."""
    out = {}
    for fmt in formats:
        items = [(tag, item) for p in photos for tag, item in p["formats"][fmt].items()]
        fixed = [item["cos_fixed"] for _, item in items]
        entry = {
            "comparisons": len(items),
            "pixels_equal": sum(1 for _, item in items if item["pixels_equal"]),
            "tag_read_ok": sum(1 for tag, item in items if item["tag_read"] == int(tag)),
            "cos_fixed": stats(fixed),
            "cos_fixed_below": sum(1 for v in fixed if v < FIXED_COS),
            "cos_old": stats([item["cos_old"] for _, item in items]),
            "open_ms_old": stats([item["ms_old"] for _, item in items], 3),
            "open_ms_fixed": stats([item["ms_fixed"] for _, item in items], 3),
            "open_ms_extra": stats([item["ms_fixed"] - item["ms_old"] for _, item in items], 3),
            "by_orientation": {},
        }
        for orientation in ORIENTATIONS:
            chosen = [item for tag, item in items if int(tag) == orientation]
            entry["by_orientation"][str(orientation)] = {
                "comparisons": len(chosen),
                "pixels_equal": sum(1 for item in chosen if item["pixels_equal"]),
                "cos_fixed": stats([item["cos_fixed"] for item in chosen]),
                "cos_old": stats([item["cos_old"] for item in chosen]),
            }
        out[fmt] = entry
    return out


def expectations(agg: dict) -> dict:
    png = agg.get("png")
    if not png or not png["comparisons"]:
        return {"png_pixels_all_equal": None, "png_cos_all_ge_0.999": None}
    return {
        "png_pixels_all_equal": png["pixels_equal"] == png["comparisons"],
        "png_cos_all_ge_0.999": png["cos_fixed_below"] == 0,
    }


def _v(value, digits: int = 4) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def build_summary(results: dict) -> str:
    agg = results["aggregate"]
    exif = results["source_exif"]
    counts = results["row_counts"]
    lines = [
        "# 사진 회전 EXIF 처리 측정 결과",
        "",
        f"- 실행: {results['started_at']} ~ {results['finished_at']} (UTC), Pillow {results['pillow_version']}",
        f"- 뽑기: 공공 표 {results['public_rows_loaded']}행 중 사진 1 주소가 있는 개·고양이 {results['eligible']}마리, "
        f"축종 비율대로 {results['sampled']}마리(씨앗 {results['seed']})",
        f"- 사진 받기 {results['photos_downloaded']}장(상한 {results['max_photos']}), 실패(받기·열기·벡터) {len(results['failures'])}장, "
        f"차단 의심 멈춤: {'예' if results['stopped'] else '아니요'}",
        f"- 이미 회전 표시(1이 아닌 값)가 있어 뺀 사진: {exif['skipped']}장 (값별 {exif['skipped_by_value']}), "
        f"쓴 사진: {results['usable_photos']}장",
        f"- PNG에 넣은 표시 확인(Pillow): {'됨' if results['png_check']['supported'] else '안 됨 → JPEG만 씀'}",
        f"- 행 수(실행 전 → 후): 공공 표 {counts['before']['public']} → {counts['after']['public']}, "
        f"사용자 표 {counts['before']['user']} → {counts['after']['user']}",
        "",
        "| 항목 | 결과 |",
        "|---|---|",
    ]
    png, jpeg = agg.get("png"), agg.get("jpeg")
    if png and png["comparisons"]:
        lines += [
            f"| PNG 고친 길 화소 = 기준 화소 | {png['pixels_equal']}/{png['comparisons']} |",
            f"| PNG 고친 길 vs 기준 코사인 | 중앙값 {_v(png['cos_fixed']['median'], 6)}, 최솟값 {_v(png['cos_fixed']['min'], 6)}, "
            f"{FIXED_COS} 미만 {png['cos_fixed_below']}개 |",
            f"| PNG 옛 길 vs 기준 코사인 | 중앙값 {_v(png['cos_old']['median'])}, 최솟값 {_v(png['cos_old']['min'])}, 최댓값 {_v(png['cos_old']['max'])} |",
        ]
    if jpeg and jpeg["comparisons"]:
        lines += [
            f"| JPEG 고친 길 vs 기준 코사인 | 중앙값 {_v(jpeg['cos_fixed']['median'], 6)}, 최솟값 {_v(jpeg['cos_fixed']['min'], 6)}, "
            f"{FIXED_COS} 미만 {jpeg['cos_fixed_below']}개 |",
            f"| JPEG 옛 길 vs 기준 코사인 | 중앙값 {_v(jpeg['cos_old']['median'])}, 최솟값 {_v(jpeg['cos_old']['min'])} |",
        ]
    for fmt in FORMATS:
        entry = agg.get(fmt)
        if entry and entry["comparisons"]:
            lines.append(
                f"| 여는 시간 {fmt.upper()} 중앙값(옛 열기 → open_upright_rgb) | {_v(entry['open_ms_old']['median'], 2)} ms → "
                f"{_v(entry['open_ms_fixed']['median'], 2)} ms (사진별 차이 중앙값 {_v(entry['open_ms_extra']['median'], 2)} ms) |"
            )
    large = results.get("large_timing")
    if large:
        lines.append(
            f"| 참고: {large['size'][0]}×{large['size'][1]} JPEG(표시 6) 여는 시간 | {_v(large['ms_old'], 1)} ms → {_v(large['ms_fixed'], 1)} ms |"
        )
    if not (png and png["comparisons"]) and not (jpeg and jpeg["comparisons"]):
        lines.append("| 비교 | 쓸 수 있는 사진이 없어 하지 못함 |")
    lines += ["", "표시별 옛 길 코사인 중앙값(PNG): " + (
        ", ".join(f"{o}: {_v(png['by_orientation'][str(o)]['cos_old']['median'])}" for o in ORIENTATIONS)
        if png and png["comparisons"] else "—")]
    exp = results["expectations"]
    if exp["png_pixels_all_equal"] is not None:
        met = exp["png_pixels_all_equal"] and exp["png_cos_all_ge_0.999"]
        lines += ["", f"기대(PNG 화소 모두 같음, 코사인 모두 {FIXED_COS} 이상): {'채움' if met else '못 채움'}"]
    live = results.get("live_files")
    if live:
        lines += ["", f"실제 서버 확인용 파일: 공고번호 {live['desertionno']} 사진 1로 만듦(upright.jpg, lying_exif6.jpg)"]
    lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------
# 입출력 (DB·네트워크·GPU)
# ----------------------------------------------------------------------------------------------
def load_rows(client) -> list[dict]:
    rows, start = [], 0
    while True:
        page = (
            client.table(ms.PUBLIC_TABLE).select("desertionno, upkindcd, popfile1")
            .order("desertionno").range(start, start + DB_PAGE_SIZE - 1).execute().data
        ) or []
        rows += [{"id": str(r["desertionno"]), "animal_type": pc.UPKIND_TO_ANIMAL_TYPE.get(r["upkindcd"]),
                  "popfile1": r.get("popfile1")} for r in page]
        if len(page) < DB_PAGE_SIZE:
            return rows
        start += DB_PAGE_SIZE


def table_counts(client) -> dict:
    def count(table: str, column: str) -> int:
        return int(client.table(table).select(column, count="exact").limit(1).execute().count or 0)

    return {"public": count(ms.PUBLIC_TABLE, "desertionno"), "user": count(USER_TABLE, "user_image_id")}


def measure_photo(service, upright: Image.Image, formats: tuple[str, ...]) -> tuple[dict, dict]:
    """한 사진의 형식별·표시별 기록과, 실제 서버 확인용 바이트·벡터(JPEG 표시 6)."""
    record, live = {}, {}
    for fmt in formats:
        base_bytes = encode(upright, fmt)
        base_image = uio.open_upright_rgb(base_bytes)
        base_vector = rr.embed(service, base_image)
        base_pixels = np.asarray(base_image)
        record[fmt] = {}
        for orientation in ORIENTATIONS:
            lying_bytes = encode(lying_pixels(upright, orientation), fmt, orientation)
            fixed_image = uio.open_upright_rgb(lying_bytes)
            old_image = old_open(lying_bytes)
            fixed_vector = rr.embed(service, fixed_image)
            old_vector = rr.embed(service, old_image)
            record[fmt][str(orientation)] = {
                "tag_read": uio.exif_orientation(lying_bytes),
                "pixels_equal": bool(fixed_image.size == base_image.size and np.array_equal(np.asarray(fixed_image), base_pixels)),
                "cos_fixed": round(cosine(fixed_vector, base_vector), 7),
                "cos_old": round(cosine(old_vector, base_vector), 7),
                "ms_old": round(best_time_ms(old_open, lying_bytes, TIMING_REPEATS), 3),
                "ms_fixed": round(best_time_ms(uio.open_upright_rgb, lying_bytes, TIMING_REPEATS), 3),
                "bytes": len(lying_bytes),
            }
            if fmt == "jpeg" and orientation == LIVE_ORIENTATION:
                live = {"upright": base_bytes, "lying": lying_bytes, "upright_vector": base_vector,
                        "lying_fixed_vector": fixed_vector, "cos_fixed": record[fmt][str(orientation)]["cos_fixed"],
                        "cos_old": record[fmt][str(orientation)]["cos_old"]}
    return record, live


def large_timing(upright: Image.Image) -> dict:
    """참고: 휴대폰 크기로 키운 사진(JPEG, 표시 6)을 여는 시간. 벡터는 만들지 않는다."""
    big = upright.resize(LARGE_SIZE, Image.Resampling.BICUBIC)
    data = encode(lying_pixels(big, LIVE_ORIENTATION), "jpeg", LIVE_ORIENTATION)
    return {"size": list(LARGE_SIZE), "bytes": len(data), "repeats": LARGE_REPEATS,
            "ms_old": round(best_time_ms(old_open, data, LARGE_REPEATS), 2),
            "ms_fixed": round(best_time_ms(uio.open_upright_rgb, data, LARGE_REPEATS), 2)}


def write_live_files(live_dir: Path, desertionno: str, live: dict, size: tuple[int, int]) -> dict:
    live_dir.mkdir(parents=True, exist_ok=True)
    (live_dir / "upright.jpg").write_bytes(live["upright"])
    (live_dir / "lying_exif6.jpg").write_bytes(live["lying"])
    vectors = {
        "desertionno": desertionno,
        "note": "upright_vector = upright.jpg를 open_upright_rgb로 연 SigLIP 2 벡터, "
                "lying_exif6_fixed_vector = lying_exif6.jpg를 open_upright_rgb로 연 벡터(같은 서비스)",
        "upright_vector": [float(v) for v in live["upright_vector"]],
        "lying_exif6_fixed_vector": [float(v) for v in live["lying_fixed_vector"]],
    }
    (live_dir / "vectors.json").write_text(json.dumps(vectors), encoding="utf-8")
    info = {
        "desertionno": desertionno,
        "upright_size": list(size),
        "upright_sha256": hashlib.sha256(live["upright"]).hexdigest(),
        "lying_exif6_sha256": hashlib.sha256(live["lying"]).hexdigest(),
        "tool_cos_fixed_vs_upright": live["cos_fixed"],
        "tool_cos_old_vs_upright": live["cos_old"],
    }
    readme = [
        "exif_fix_check.py가 만든 실제 서버 확인(기획 6.4절)용 파일",
        f"원본: 공공 표 공고번호(desertionno) {desertionno}의 사진 1",
        f"upright.jpg: 바로 선 사진 U, JPEG 품질 {JPEG_QUALITY}, 회전 표시 없음, {size[0]}x{size[1]}, sha256 {info['upright_sha256']}",
        f"lying_exif6.jpg: U를 반시계 90도 돌린 누운 화소 + EXIF 회전 표시 6, JPEG 품질 {JPEG_QUALITY}, sha256 {info['lying_exif6_sha256']}",
        "vectors.json: 도구가 같은 SigLIP 2 서비스로 만든 벡터(upright_vector, lying_exif6_fixed_vector)",
        f"도구 측정: lying_exif6.jpg 고친 길 vs upright.jpg 코사인 {live['cos_fixed']}, 옛 길 {live['cos_old']}",
        "",
    ]
    (live_dir / "README.txt").write_text("\n".join(readme), encoding="utf-8")
    return info


def run(args) -> int:
    check_max_photos(args.max_photos)   # parse_args를 거치지 않고 불러도 상한을 지킨다
    started = datetime.datetime.now(datetime.timezone.utc)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    png_check = format_exif_supported("png")
    jpeg_check = format_exif_supported("jpeg")
    if not jpeg_check["supported"]:
        raise RuntimeError(f"JPEG에 넣은 회전 표시를 세우지 못합니다: {jpeg_check}")
    formats = FORMATS if png_check["supported"] else ("jpeg",)
    if not png_check["supported"]:
        logger.warning("이 Pillow에서는 PNG에 넣은 회전 표시가 세워지지 않습니다. JPEG만 씁니다: %s", png_check)

    client = bf.get_client()
    counts_before = table_counts(client)
    rows = load_rows(client)
    eligible = eligible_indices(rows)
    types = {i: rows[i]["animal_type"] for i in eligible}
    sample = rr.stratified_sample(eligible, types, args.max_photos, SEED)
    logger.info("public rows %d, eligible %d, sampled %d, formats %s", len(rows), len(eligible), len(sample), formats)

    import api_to_db
    from siglip2_service import get_siglip2_service

    service = get_siglip2_service()
    session = api_to_db.make_session()
    guard = bf.BlockedGuard()
    photos, failures, skipped, source_tags = [], [], [], []
    downloaded, stopped = 0, False
    live_info, large = None, None
    for count, i in enumerate(sample, start=1):
        if downloaded >= min(args.max_photos, MAX_PHOTOS_LIMIT):   # 도구 안의 두 번째 상한
            break
        row = rows[i]
        url = row["popfile1"].strip()
        try:
            downloaded += 1
            content = rr.download_bytes(session, url)
            tag = uio.exif_orientation(content)
            source_tags.append(tag)
            if is_already_rotated(tag):
                skipped.append({"id": row["id"], "orientation": tag})
            else:
                upright = uio.open_upright_rgb(content)
                record, live = measure_photo(service, upright, formats)
                photos.append({"id": row["id"], "type": row["animal_type"], "size": list(upright.size),
                               "source_orientation": tag, "formats": record})
                if large is None:
                    large = large_timing(upright)
                if args.live_dir and live_info is None and live and upright.size[0] != upright.size[1]:
                    live_info = write_live_files(Path(args.live_dir), row["id"], live, upright.size)
            outcome = "completed"
        except Exception as error:
            outcome = bf.classify_exception(error)
            failures.append({"id": row["id"], "outcome": outcome, "error": bf.error_text(error)[:300]})
        if guard.record(outcome):
            logger.warning("403/429가 연속 %d번 나와 멈춥니다. 차단을 우회하지 않습니다.", guard.limit)
            stopped = True
            break
        if count % 10 == 0:
            logger.info("progress %d/%d", count, len(sample))
        time.sleep(bf.REQUEST_PAUSE_SECONDS)

    counts_after = table_counts(client)
    agg = aggregate(photos, formats)
    skipped_values = [s["orientation"] for s in skipped]
    results = {
        "started_at": started.isoformat(),
        "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "seed": SEED,
        "sampling": "rotation_robustness_check.stratified_sample(축종 비율, 가장 큰 나머지), 개·고양이 + 사진 1 주소",
        "pillow_version": PIL.__version__,
        "png_check": png_check,
        "jpeg_check": jpeg_check,
        "formats": list(formats),
        "jpeg_quality": JPEG_QUALITY,
        "max_photos": args.max_photos,
        "public_rows_loaded": len(rows),
        "eligible": len(eligible),
        "eligible_by_type": {t: sum(1 for i in eligible if types[i] == t) for t in SEARCH_TYPES},
        "sampled": len(sample),
        "sampled_ids": [rows[i]["id"] for i in sample],
        "photos_downloaded": downloaded,
        "usable_photos": len(photos),
        "failures": failures,
        "stopped": stopped,
        "source_exif": {
            "checked": len(source_tags),
            "no_tag": sum(1 for t in source_tags if t is None),
            "tag_1": sum(1 for t in source_tags if t == 1),
            "skipped": len(skipped),
            "skipped_by_value": {str(v): skipped_values.count(v) for v in sorted(set(skipped_values))},
            "skipped_ids": skipped,
        },
        "row_counts": {"before": counts_before, "after": counts_after},
        "aggregate": agg,
        "expectations": expectations(agg),
        "large_timing": large,
        "live_files": live_info,
        "photos": photos,
    }
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "summary.md").write_text(build_summary(results), encoding="utf-8")
    print(f"결과: {out / 'summary.md'}")
    if stopped:
        return 2
    if not photos:
        print("쓸 수 있는 사진이 하나도 없습니다(받기·열기·벡터 실패 또는 모두 회전 표시 있음). failures를 보세요.")
        return 1
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="사진 회전 EXIF 처리 측정(읽기 전용)")
    parser.add_argument("--out", required=True, help="결과 폴더(results.json, summary.md)")
    parser.add_argument("--max-photos", type=int, default=MAX_PHOTOS_DEFAULT, metavar="N",
                        help=f"받을 사진 수 = 뽑을 동물 수(1~{MAX_PHOTOS_LIMIT}, 기본 {MAX_PHOTOS_DEFAULT})")
    parser.add_argument("--live-dir", default=None,
                        help="주면 사진 1장으로 실제 서버 확인용 파일(upright.jpg, lying_exif6.jpg, vectors.json, README.txt)을 만든다")
    args = parser.parse_args(argv)
    try:
        check_max_photos(args.max_photos)
    except ValueError as error:
        parser.error(str(error))
    return args


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    for noisy in ("httpx", "httpcore", "hpack"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # open_upright_rgb는 세울 때마다 INFO 한 줄을 남긴다. 여기서는 수백 번 부르므로 경고만 보인다(측정 시간에 로그 출력은 빠진다).
    logging.getLogger(uio.__name__).setLevel(logging.WARNING)
    args = parse_args(argv)
    try:
        return run(args)
    except Exception as error:
        logger.exception("예상 밖 오류: %s", type(error).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
