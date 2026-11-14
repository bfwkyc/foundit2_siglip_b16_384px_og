"""rotation_robustness_check.py의 순수 함수 시험 (DB·네트워크·GPU 없음)."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

import model_swap_compare as ms
import rotation_robustness_check as rr


def test_max_photos_cap():
    assert rr.check_max_photos(1) == 1
    assert rr.check_max_photos(200) == 200
    for bad in (0, 201, 1000):
        with pytest.raises(ValueError):
            rr.check_max_photos(bad)


def test_run_rejects_over_cap_without_parse_args():
    import argparse

    with pytest.raises(ValueError):
        rr.run(argparse.Namespace(out="unused", max_photos=500))


def test_parity_early_stop():
    assert rr.parity_early_stop([1.0] * 19 + [0.5]) is False            # 정확히 5%는 통과
    assert rr.parity_early_stop([1.0] * 18 + [0.5, 0.5]) is True
    assert rr.parity_early_stop([0.5] * 10) is False                     # 20개가 모이기 전에는 보지 않는다
    assert rr.parity_early_stop([1.0] * 18 + [0.5] * 3) is False         # 20개일 때 한 번만 본다


def test_exif_orientation_bad_value():
    class FakeExif(dict):
        pass

    class FakeImage:
        def getexif(self):
            return FakeExif({0x0112: (6, 6)})

    assert rr.exif_orientation(FakeImage()) is None


def test_write_summary_without_queries(tmp_path):
    results = {
        "started_at": "s", "finished_at": "f", "corpus_rows": 0, "eligible": 0, "sampled": 0, "seed": 1,
        "photos_downloaded": 0, "max_photos": 200, "download_failures": [], "stopped": False, "parity_stopped_early": False,
        "parity": {"checked": 0, "median": None, "min": None, "below": 0, "failed": True},
        "exif": {"checked": 0, "rotated": 0, "by_value": {}},
        "report": rr.build_report([], {"main": set()}, 1),
    }
    rr.write_summary(tmp_path / "summary.md", results)
    text = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "성공한 질의가 없어" in text and "None" not in text


def test_parse_args_rejects_over_cap():
    assert rr.parse_args(["--out", "x"]).max_photos == 200
    with pytest.raises(SystemExit):
        rr.parse_args(["--out", "x", "--max-photos", "201"])


def _marked_image():
    """2×3 그림: 왼쪽 위 화소만 빨강."""
    image = Image.new("RGB", (2, 3), (0, 0, 0))
    image.putpixel((0, 0), (255, 0, 0))
    return image


def test_transforms_are_clockwise():
    image = _marked_image()
    assert rr.apply_transform(image, "original").getpixel((0, 0)) == (255, 0, 0)
    mirror = rr.apply_transform(image, "mirror")
    assert mirror.size == (2, 3) and mirror.getpixel((1, 0)) == (255, 0, 0)
    rot90 = rr.apply_transform(image, "rot90")          # 시계 방향 90°: 왼쪽 위 → 오른쪽 위
    assert rot90.size == (3, 2) and rot90.getpixel((2, 0)) == (255, 0, 0)
    rot180 = rr.apply_transform(image, "rot180")
    assert rot180.size == (2, 3) and rot180.getpixel((1, 2)) == (255, 0, 0)
    rot270 = rr.apply_transform(image, "rot270")        # 시계 방향 270°: 왼쪽 위 → 왼쪽 아래
    assert rot270.size == (3, 2) and rot270.getpixel((0, 1)) == (255, 0, 0)
    with pytest.raises(ValueError):
        rr.apply_transform(image, "skew")


def _row(i, animal_type="dog", pair_cos=0.5, url="http://x/a.jpg", has2=True):
    v = np.zeros(4, dtype=np.float32)
    v[i % 4] = 1.0
    return {"id": f"{i:03d}", "animal_type": animal_type, "popfile1": url, "v1": v, "v2": v if has2 else None,
            "pair_cos": pair_cos if has2 else None}


def test_eligible_indices_filters():
    rows = [
        _row(0),
        _row(1, pair_cos=0.995),             # 거의 같은 사진
        _row(2, animal_type="other"),
        _row(3, url=" "),
        _row(4, has2=False),
        _row(5, animal_type="cat", pair_cos=0.99),   # 경계값은 포함
    ]
    assert rr.eligible_indices(rows) == [0, 5]


def test_stratified_sample_proportional_and_deterministic():
    indices = list(range(100))
    types = {i: ("dog" if i < 70 else "cat") for i in indices}
    first = rr.stratified_sample(indices, types, 10, 1)
    assert first == rr.stratified_sample(indices, types, 10, 1)
    assert len(first) == 10 and first == sorted(first)
    assert sum(1 for i in first if types[i] == "dog") == 7
    assert rr.stratified_sample(indices, types, 500, 1) == indices


def test_stratified_sample_largest_remainder():
    indices = list(range(10))
    types = {i: ("dog" if i < 5 else "cat") for i in indices}
    picked = rr.stratified_sample(indices, types, 3, 7)
    counts = {t: sum(1 for i in picked if types[i] == t) for t in ("dog", "cat")}
    assert sorted(counts.values()) == [1, 2]


def _corpus():
    # 행 0: 사진1 e0, 사진2 e1 / 행 1: 사진1 e1 / 행 2: 사진1 e2, 사진2 e0
    e = np.eye(3, dtype=np.float32)
    v1 = np.stack([e[0], e[1], e[2]])
    v2 = np.stack([e[1], np.zeros(3, dtype=np.float32), e[0]])
    has2 = np.array([True, False, True])
    return ms.Corpus(["a", "b", "c"], ["dog", "dog", "dog"], v1, v2, has2), e


def test_query_rank_excludes_query_photo():
    corpus, e = _corpus()
    # 질의 e0: 행 0은 사진 2(e1)로만 재서 0, 행 2는 사진 2가 e0이라 1 → 정답 행 0은 2위(빼지 않았다면 1위)
    assert rr.query_rank(corpus, [e[0]], 0) == 2.0
    assert rr.query_rank(corpus, [e[1]], 0) == 1.0     # 질의 e1이면 행 0(사진 2 = e1)과 행 1이 동점, 번호가 앞선 행 0이 1위


def test_query_rank_two_queries_uses_max():
    corpus, e = _corpus()
    single = rr.query_rank(corpus, [e[0]], 0)
    pair = rr.query_rank(corpus, [e[0], e[1]], 0)
    assert pair <= single
    assert pair == 1.0


def test_metric_values_and_paired_diff():
    ranks_a = [1.0, 2.0, 10.0]
    ranks_b = [1.0, 1.0, 1.0]
    assert rr.metric_values(ranks_a, "recall@1") == [1.0, 0.0, 0.0]
    assert rr.metric_values(ranks_a, "recall@5") == [1.0, 1.0, 0.0]
    assert rr.metric_values(ranks_a, "mrr") == [1.0, 0.5, 0.1]
    diff = rr.paired_diff(ranks_a, ranks_b, "recall@1", np.random.default_rng(0))
    assert diff["diff"] == pytest.approx(-2 / 3, abs=1e-4)
    assert diff["ci"][0] <= diff["diff"] <= diff["ci"][1]


def test_build_report_shapes():
    names = list(rr.TRANSFORMS) + [rr.PAIR_NAME]
    queries = [{"id": str(i), "ranks": {n: float(1 + (i % 3)) for n in names}} for i in range(6)]
    report = rr.build_report(queries, {"all": {q["id"] for q in queries}, "none": set()}, 1)
    assert report["all"]["queries"] == 6
    assert set(report["all"]["transforms"]) == set(names)
    assert set(report["all"]["diff_vs_original"]) == set(names[1:])
    assert report["all"]["diff_vs_original"]["mirror"]["recall@1"]["diff"] == 0.0
    assert report["none"]["queries"] == 0
    assert report["none"]["diff_vs_original"]["mirror"]["recall@1"] is None


def test_parity_failed():
    assert rr.parity_failed([]) is True
    assert rr.parity_failed([1.0] * 20) is False
    assert rr.parity_failed([1.0] * 19 + [0.5]) is False      # 5%는 통과
    assert rr.parity_failed([1.0] * 18 + [0.5, 0.5]) is True  # 10%는 실패


def test_exif_orientation():
    image = Image.new("RGB", (2, 2))
    assert rr.exif_orientation(image) is None
    exif = image.getexif()
    exif[0x0112] = 6
    from io import BytesIO

    buffer = BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    with Image.open(BytesIO(buffer.getvalue())) as loaded:
        assert rr.exif_orientation(loaded) == 6
