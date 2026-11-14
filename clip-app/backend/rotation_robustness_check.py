"""사진이 돌아가거나 뒤집혀도 같은 동물을 찾는지 잰다 (2026-11-15). 읽기 전용(DB 읽기, 사진 받기, GPU).

기획: 참고 문서/261115_사진회전_검색시험_기획.md

- 공공 동물 중 두 사진이 많이 다른(SigLIP 2 코사인 0.99 이하) 개·고양이를 씨앗으로 뽑는다(기본 200마리).
- 뽑은 동물의 사진 1만 보호소 서버에서 받는다(한 마리 1장, 시험 상한 200장. 규칙 `2. 프로젝트 가이드라인.mdc` 5.8).
- 사진 1을 그대로·좌우 반전·90°·180°·270°(시계 방향)로 바꿔 SigLIP 2 벡터를 만들고, 같은 축종 전체 후보 중
  같은 동물의 사진 2가 몇 위인지 센다. 후보 쪽은 DB에 저장된 벡터를 그대로 쓴다(검색 RPC처럼 사진 1·2 중 큰 값,
  정답 동물은 질의 사진을 빼고 사진 2로만 잰다). 순위 규칙은 model_swap_compare.Corpus와 같다.
- 참고: "그대로 + 좌우 반전" 두 장을 넣고 네 쌍 중 최댓값을 쓴 순위.
- 받은 사진은 파일로 저장하지 않는다. 공공 API 목록은 부르지 않는다(DB의 사진 주소를 쓴다).

실행 (WSL, GPU):
    cd /mnt/c/code/foundit2_siglip_b16_384px_og/clip-app/backend && source .venv/bin/activate
    python rotation_robustness_check.py --out "<결과 폴더>"                    # 200마리
    python rotation_robustness_check.py --out "<결과 폴더>" --max-photos 5     # 빠른 확인

종료 코드: 0 정상, 1 오류(성공한 질의가 하나도 없을 때 포함), 2 차단 의심(403·429 3번)으로 멈춤,
3 기준 확인 실패(다시 만든 벡터가 저장 벡터와 다른 질의가 5% 넘음. 성공 질의 20개가 모였을 때 한 번 먼저 보고, 넘으면 바로 멈춘다).
"""
from __future__ import annotations

import argparse
import datetime
import json
import logging
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

import backfill_siglip2_embeddings as bf
import breed_eval_metrics as metrics
import model_swap_compare as ms
import prompt_catalog as pc

logger = logging.getLogger("rotation_robustness_check")

SEED = 20261115
BOOTSTRAP_ROUNDS = 1000
MAX_PHOTOS_LIMIT = 200          # 시험 때 받는 사진 상한(사용자 결정 2026-11-15)
DISTINCT_COS = 0.99             # 두 사진이 거의 같으면 둘 다 1위라 뺀다(앞 시험과 같은 기준)
HARD_COS = 0.95
PARITY_COS = 0.999              # "그대로" 사진을 다시 만든 벡터와 저장 벡터의 코사인 기준
PARITY_FAIL_RATE = 0.05
PARITY_EARLY_CHECK = 20         # 성공한 질의가 이만큼 모이면 기준 확인을 먼저 한 번 한다
TRANSFORMS = ("original", "mirror", "rot90", "rot180", "rot270")
TRANSFORM_LABEL = {
    "original": "그대로",
    "mirror": "좌우 반전",
    "rot90": "90° 회전(시계 방향)",
    "rot180": "180° 회전",
    "rot270": "270° 회전(시계 방향)",
}
PAIR_NAME = "original+mirror"
METRICS = ("recall@1", "recall@5", "recall@20", "mrr")
SEARCH_TYPES = ("dog", "cat")
DB_PAGE_SIZE = 200
COLUMNS = "desertionno, upkindcd, popfile1, image_embedding_siglip2, image_embedding_2_siglip2"


# ----------------------------------------------------------------------------------------------
# 순수 함수 (DB·네트워크·GPU 없음, test_rotation_robustness_check.py가 시험한다)
# ----------------------------------------------------------------------------------------------
def check_max_photos(value: int) -> int:
    if not 1 <= value <= MAX_PHOTOS_LIMIT:
        raise ValueError(f"--max-photos는 1~{MAX_PHOTOS_LIMIT}이어야 합니다(시험 사진 상한)")
    return value


def apply_transform(image: Image.Image, name: str) -> Image.Image:
    """이름의 변형을 한 새 그림. 회전은 시계 방향 각도다(PIL의 ROTATE_n은 반시계 방향)."""
    if name == "original":
        return image.copy()
    if name == "mirror":
        return ImageOps.mirror(image)
    if name == "rot90":
        return image.transpose(Image.Transpose.ROTATE_270)
    if name == "rot180":
        return image.transpose(Image.Transpose.ROTATE_180)
    if name == "rot270":
        return image.transpose(Image.Transpose.ROTATE_90)
    raise ValueError(f"unknown transform {name!r}")


def eligible_indices(rows: list[dict]) -> list[int]:
    """개·고양이, 사진 1 주소와 사진 1·2 벡터가 있고, 두 사진 코사인이 DISTINCT_COS 이하인 행."""
    out = []
    for i, row in enumerate(rows):
        if row["animal_type"] not in SEARCH_TYPES or not (row.get("popfile1") or "").strip():
            continue
        if row["v1"] is None or row["v2"] is None:
            continue
        if row["pair_cos"] <= DISTINCT_COS:
            out.append(i)
    return out


def stratified_sample(indices: list[int], types: dict[int, str], n: int, seed: int) -> list[int]:
    """축종 비율대로 n개를 뽑는다(가장 큰 나머지 방식). 같은 씨앗이면 같은 결과, 결과는 번호 순."""
    if n >= len(indices):
        return sorted(indices)
    rng = np.random.default_rng(seed)
    by_type: dict[str, list[int]] = {}
    for i in sorted(indices):
        by_type.setdefault(types[i], []).append(i)
    total = len(indices)
    quotas = {t: n * len(members) / total for t, members in by_type.items()}
    counts = {t: int(q) for t, q in quotas.items()}
    left = n - sum(counts.values())
    for t in sorted(by_type, key=lambda key: (-(quotas[key] - counts[key]), key))[:left]:
        counts[t] += 1
    picked = []
    for t in sorted(by_type):
        members = by_type[t]
        chosen = rng.choice(len(members), size=counts[t], replace=False)
        picked.extend(members[j] for j in chosen)
    return sorted(picked)


def query_rank(corpus: ms.Corpus, vectors: list[np.ndarray], row_index: int) -> float:
    """질의 벡터들(1장 또는 2장)의 점수 중 큰 값으로 매긴 정답 행 순위. 정답 행은 사진 2로만 잰다."""
    scores = None
    for vector in vectors:
        s = corpus.scores(ms.unit(vector), (row_index, 1))
        scores = s if scores is None else np.maximum(scores, s)
    return corpus.target_rank(scores, row_index)


def summarize(ranks: list[float]) -> dict:
    return {
        "queries": len(ranks),
        **{f"recall@{k}": None if (v := metrics.recall_at_k(ranks, k)) is None else round(v, 4) for k in ms.RECALL_KS},
        "mrr": None if (m := metrics.mrr(ranks)) is None else round(m, 4),
        "median_rank": metrics.median_rank(ranks),
    }


def metric_values(ranks: list[float], metric: str) -> list[float]:
    if metric == "mrr":
        return [1.0 / r for r in ranks]
    k = int(metric.split("@")[1])
    return [1.0 if r <= k else 0.0 for r in ranks]


def paired_diff(ranks_a: list[float], ranks_b: list[float], metric: str, rng: np.random.Generator) -> dict | None:
    """mean(a − b)과 짝 부트스트랩 95% 구간(같은 질의끼리 짝)."""
    result = metrics.paired_bootstrap_diff(metric_values(ranks_a, metric), metric_values(ranks_b, metric), rng, BOOTSTRAP_ROUNDS)
    if result is None:
        return None
    mean, (low, high) = result
    return {"queries": len(ranks_a), "diff": round(mean, 4), "ci": [round(low, 4), round(high, 4)]}


def build_report(queries: list[dict], subsets: dict[str, set[str]], seed: int) -> dict:
    """질의 목록(각 질의: id, ranks{변형: 순위})으로 구간별 요약과 '변형 − 그대로' 차이를 만든다."""
    rng = np.random.default_rng(seed)
    names = list(TRANSFORMS) + [PAIR_NAME]
    report = {}
    for subset, ids in subsets.items():
        chosen = [q for q in queries if q["id"] in ids]
        entry = {"queries": len(chosen), "transforms": {}, "diff_vs_original": {}}
        for name in names:
            entry["transforms"][name] = summarize([q["ranks"][name] for q in chosen])
        base = [q["ranks"]["original"] for q in chosen]
        for name in names[1:]:
            entry["diff_vs_original"][name] = {
                metric: paired_diff([q["ranks"][name] for q in chosen], base, metric, rng) for metric in METRICS
            }
        report[subset] = entry
    return report


def parity_failed(parities: list[float]) -> bool:
    if not parities:
        return True
    bad = sum(1 for value in parities if value < PARITY_COS)
    return bad / len(parities) > PARITY_FAIL_RATE


def exif_orientation(image: Image.Image) -> int | None:
    try:
        value = image.getexif().get(0x0112)
        return int(value) if value is not None else None
    except Exception:   # 깨진 EXIF(값이 여러 개 등)는 표시 없음으로 본다. 질의는 버리지 않는다
        return None


def parity_early_stop(parities: list[float]) -> bool:
    """처음 PARITY_EARLY_CHECK개가 모이면 한 번 본다. 그때 기준을 못 넘으면 사진을 더 받지 않고 멈춘다(기획 4절 2번)."""
    return len(parities) == PARITY_EARLY_CHECK and parity_failed(parities)


# ----------------------------------------------------------------------------------------------
# 입출력 (DB·네트워크·GPU)
# ----------------------------------------------------------------------------------------------
def load_rows(client) -> list[dict]:
    rows, start = [], 0
    while True:
        page = (
            client.table(ms.PUBLIC_TABLE).select(COLUMNS)
            .not_.is_("image_embedding_siglip2", "null")
            .order("desertionno").range(start, start + DB_PAGE_SIZE - 1).execute().data
        ) or []
        for r in page:
            v1 = ms.parse_vector(r["image_embedding_siglip2"])
            v2 = ms.parse_vector(r.get("image_embedding_2_siglip2"))
            pair_cos = float(ms.unit(v1) @ ms.unit(v2)) if v2 is not None else None
            rows.append({
                "id": str(r["desertionno"]),
                "animal_type": pc.UPKIND_TO_ANIMAL_TYPE.get(r["upkindcd"]),
                "popfile1": r.get("popfile1"),
                "v1": v1,
                "v2": v2,
                "pair_cos": pair_cos,
            })
        if len(page) < DB_PAGE_SIZE:
            return rows
        start += DB_PAGE_SIZE


def build_corpus(rows: list[dict]) -> ms.Corpus:
    dim = rows[0]["v1"].shape[0]
    v1 = np.stack([r["v1"] for r in rows])
    v2 = np.stack([r["v2"] if r["v2"] is not None else np.zeros(dim, dtype=np.float32) for r in rows])
    has2 = np.array([r["v2"] is not None for r in rows])
    return ms.Corpus([r["id"] for r in rows], [r["animal_type"] or "" for r in rows], v1, v2, has2)


def download_bytes(session, url: str) -> bytes:
    response = session.get(url, timeout=(bf.CONNECT_TIMEOUT, bf.READ_TIMEOUT), stream=True)
    try:
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > bf.MAX_IMAGE_BYTES:
                raise ValueError(f"image is too large: more than {bf.MAX_IMAGE_BYTES} bytes")
            chunks.append(chunk)
    finally:
        response.close()
    return b"".join(chunks)


def embed(service, image: Image.Image) -> np.ndarray:
    return bf.validate_vector(service.generate_image_embedding_from_image(image)).astype(np.float32)


def write_summary(path: Path, results: dict) -> None:
    lines = [
        "# 사진 회전·반전 검색 시험 결과",
        "",
        f"- 실행: {results['started_at']} ~ {results['finished_at']} (UTC)",
        f"- 공공 표 후보 {results['corpus_rows']}행, 조건에 맞는 동물 {results['eligible']}마리 중 {results['sampled']}마리 뽑음(씨앗 {results['seed']})",
        f"- 받기 시도 {results['photos_downloaded']}장(상한 {results['max_photos']}), 실패(받기·열기·벡터) {len(results['download_failures'])}장, "
        f"차단 의심 멈춤: {results['stopped']}, 기준 확인 실패로 일찍 멈춤: {results['parity_stopped_early']}",
        "- 기준 확인: 성공한 질의가 없어 하지 못함" if not results["parity"]["checked"] else
        f"- 기준 확인: 다시 만든 '그대로' 벡터와 저장 벡터 코사인 중앙값 {results['parity']['median']}, 최솟값 {results['parity']['min']}, "
        f"{PARITY_COS} 미만 {results['parity']['below']}개 → {'실패' if results['parity']['failed'] else '통과'}",
        "- 후보에는 보호가 끝났거나 공고 기간이 지난 동물도 들어 있다(운영 검색은 이들을 거른다). 그래서 순위가 실제 검색보다 조금 나쁠 수 있다.",
        f"- EXIF 회전 표시(1이 아닌 값)가 있는 사진: {results['exif']['rotated']}장 / {results['exif']['checked']}장 (값별 {results['exif']['by_value']})",
        "",
    ]
    for subset, entry in results["report"].items():
        lines += [f"## {subset} (질의 {entry['queries']}개)", "", "| 변형 | recall@1 | recall@5 | recall@20 | MRR | 1위 차이 [95% 구간] |", "|---|---|---|---|---|---|"]
        for name, summary in entry["transforms"].items():
            diff = entry["diff_vs_original"].get(name, {}).get("recall@1")
            diff_text = "기준" if name == "original" else (f"{diff['diff']:+.3f} [{diff['ci'][0]:+.3f}, {diff['ci'][1]:+.3f}]" if diff else "—")
            label = TRANSFORM_LABEL.get(name, "참고: 그대로 + 좌우 반전 두 장(네 쌍 최댓값)")
            lines.append(f"| {label} | {ms.fmt(summary['recall@1'])} | {ms.fmt(summary['recall@5'])} | {ms.fmt(summary['recall@20'])} | {ms.fmt(summary['mrr'])} | {diff_text} |")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def run(args) -> int:
    check_max_photos(args.max_photos)   # parse_args를 거치지 않고 불러도 상한을 지킨다
    started = datetime.datetime.now(datetime.timezone.utc)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    client = bf.get_client()
    rows = load_rows(client)
    corpus = build_corpus(rows)
    eligible = eligible_indices(rows)
    types = {i: rows[i]["animal_type"] for i in eligible}
    sample = stratified_sample(eligible, types, args.max_photos, SEED)
    logger.info("corpus %d rows, eligible %d, sampled %d", len(rows), len(eligible), len(sample))

    import api_to_db
    from siglip2_service import get_siglip2_service

    service = get_siglip2_service()
    session = api_to_db.make_session()
    guard = bf.BlockedGuard()
    queries, failures, parities, exif_values = [], [], [], []
    downloaded, stopped, parity_stopped = 0, False, False
    for count, i in enumerate(sample, start=1):
        if downloaded >= min(args.max_photos, MAX_PHOTOS_LIMIT):   # 도구 안의 두 번째 상한
            break
        row = rows[i]
        url = row["popfile1"].strip()
        try:
            downloaded += 1
            content = download_bytes(session, url)
            with Image.open(BytesIO(content)) as raw:
                exif_values.append(exif_orientation(raw))
                image = raw.convert("RGB")
            vectors = {name: embed(service, apply_transform(image, name)) for name in TRANSFORMS}
            outcome = "completed"
        except Exception as error:
            outcome = bf.classify_exception(error)
            failures.append({"id": row["id"], "outcome": outcome, "error": bf.error_text(error)[:300]})
            vectors = None
        if vectors is not None:
            parity = float(ms.unit(vectors["original"]) @ ms.unit(row["v1"]))
            parities.append(parity)
            ranks = {name: query_rank(corpus, [vectors[name]], i) for name in TRANSFORMS}
            ranks[PAIR_NAME] = query_rank(corpus, [vectors["original"], vectors["mirror"]], i)
            queries.append({"id": row["id"], "type": row["animal_type"], "pair_cos": round(row["pair_cos"], 4),
                            "parity": round(parity, 5), "ranks": ranks})
            if parity_early_stop(parities):
                logger.warning("기준 확인 실패: 처음 %d개 질의 중 5%%를 넘게 저장 벡터와 다릅니다. 멈춥니다.", PARITY_EARLY_CHECK)
                parity_stopped = True
                break
        if guard.record(outcome):
            logger.warning("403/429가 연속 %d번 나와 멈춥니다. 차단을 우회하지 않습니다.", guard.limit)
            stopped = True
            break
        if count % 25 == 0:
            logger.info("progress %d/%d", count, len(sample))
        time.sleep(bf.REQUEST_PAUSE_SECONDS)

    usable = [q for q in queries if q["parity"] >= PARITY_COS]
    by_id = {q["id"]: q for q in usable}
    subsets = {
        "main_distinct_le_0.99": set(by_id),
        "dog": {k for k, q in by_id.items() if q["type"] == "dog"},
        "cat": {k for k, q in by_id.items() if q["type"] == "cat"},
        "hard_le_0.95": {k for k, q in by_id.items() if q["pair_cos"] <= HARD_COS},
    }
    rotated = [v for v in exif_values if v not in (None, 1)]
    by_value = {str(v): rotated.count(v) for v in sorted(set(rotated))}
    results = {
        "started_at": started.isoformat(),
        "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "seed": SEED,
        "max_photos": args.max_photos,
        "corpus_rows": len(rows),
        "corpus_by_type": {t: int((corpus.types == t).sum()) for t in SEARCH_TYPES},
        "eligible": len(eligible),
        "sampled": len(sample),
        "sampled_ids": [rows[i]["id"] for i in sample],
        "photos_downloaded": downloaded,
        "download_failures": failures,          # 받기·열기·벡터 만들기 중 어디서든 실패한 사진
        "stopped": stopped,
        "parity_stopped_early": parity_stopped,
        "parity": {
            "checked": len(parities),
            "median": round(float(np.median(parities)), 5) if parities else None,
            "min": round(float(min(parities)), 5) if parities else None,
            "below": sum(1 for p in parities if p < PARITY_COS),
            "failed": parity_failed(parities),
        },
        "exif": {"checked": len(exif_values), "rotated": len(rotated), "by_value": by_value},
        "report": build_report(usable, subsets, SEED),
        "queries": queries,
    }
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    write_summary(out / "summary.md", results)
    print(f"결과: {out / 'summary.md'}")
    if stopped:
        return 2
    if not parities:
        print("성공한 질의가 하나도 없습니다(사진 받기·열기·벡터 만들기 실패). download_failures를 보세요.")
        return 1
    if results["parity"]["failed"]:
        print("기준 확인 실패: 다시 만든 벡터가 저장 벡터와 다른 질의가 5%를 넘습니다.")
        return 3
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="사진 회전·반전 검색 시험(읽기 전용)")
    parser.add_argument("--out", required=True, help="결과 폴더(results.json, summary.md)")
    parser.add_argument("--max-photos", type=int, default=MAX_PHOTOS_LIMIT, metavar="N",
                        help=f"받을 사진 수 = 뽑을 동물 수(1~{MAX_PHOTOS_LIMIT}, 기본 {MAX_PHOTOS_LIMIT})")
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
    args = parse_args(argv)
    try:
        return run(args)
    except Exception as error:
        logger.exception("예상 밖 오류: %s", type(error).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
