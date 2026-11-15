"""exif_fix_check.py의 순수 함수 시험 (DB·네트워크·GPU 없음)."""
from __future__ import annotations

import argparse

import numpy as np
import pytest
from PIL import Image

import exif_fix_check as ef
import user_image_io as uio


def _marked(width=40, height=20):
    """왼쪽 위 칸만 빨강, 나머지 파랑(JPEG 손실에도 판별되는 큰 칸)."""
    image = Image.new("RGB", (width, height), (0, 0, 255))
    for x in range(width // 2):
        for y in range(height // 2):
            image.putpixel((x, y), (255, 0, 0))
    return image


def test_max_photos_cap():
    assert ef.check_max_photos(1) == 1
    assert ef.check_max_photos(200) == 200
    for bad in (0, 201, 1000):
        with pytest.raises(ValueError):
            ef.check_max_photos(bad)


def test_parse_args_default_and_cap():
    args = ef.parse_args(["--out", "x"])
    assert args.max_photos == 50 and args.live_dir is None
    with pytest.raises(SystemExit):
        ef.parse_args(["--out", "x", "--max-photos", "201"])


def test_run_rejects_over_cap_without_parse_args():
    with pytest.raises(ValueError):
        ef.run(argparse.Namespace(out="unused", max_photos=500, live_dir=None))


def test_installed_pillow_restores_png_and_jpeg_tags():
    # 기획 6.3절 4번: PNG에 넣은 표시가 다시 읽히고 exif_transpose가 세우는지 먼저 확인한다
    for fmt in ("png", "jpeg"):
        check = ef.format_exif_supported(fmt)
        assert check["supported"], (fmt, check)
        assert set(check["checks"]) == {"3", "6", "8"}


@pytest.mark.parametrize("orientation", ef.ORIENTATIONS)
def test_png_lying_file_restores_exact_pixels(orientation):
    upright = _marked()
    data = ef.encode(ef.lying_pixels(upright, orientation), "png", orientation)
    assert uio.exif_orientation(data) == orientation
    fixed = uio.open_upright_rgb(data)
    assert fixed.size == upright.size
    assert np.array_equal(np.asarray(fixed), np.asarray(upright))
    old = ef.old_open(data)
    if orientation in (6, 8):
        assert old.size == (upright.size[1], upright.size[0])     # 옛 길은 누운 채
    else:
        assert old.size == upright.size and old.getpixel((0, 0))[2] > 200   # 180°: 왼쪽 위가 파랑


@pytest.mark.parametrize("orientation", ef.ORIENTATIONS)
def test_jpeg_lying_file_restores_layout(orientation):
    upright = _marked()
    data = ef.encode(ef.lying_pixels(upright, orientation), "jpeg", orientation)
    assert uio.exif_orientation(data) == orientation
    fixed = uio.open_upright_rgb(data)
    assert fixed.size == (40, 20)
    assert fixed.getpixel((2, 2))[0] > 200 and fixed.getpixel((37, 17))[2] > 200


def test_encode_without_tag_has_no_orientation():
    for fmt in ("png", "jpeg"):
        assert uio.exif_orientation(ef.encode(_marked(), fmt)) is None


def test_lying_pixels_direction():
    upright = _marked(4, 2)
    # 6: 화면에 보이려면 시계 방향 90° 돌려야 하는 화소 = 바로 선 그림을 반시계 90° 돌린 것 → 빨강이 왼쪽 아래
    lying6 = ef.lying_pixels(upright, 6)
    assert lying6.size == (2, 4) and lying6.getpixel((0, 3))[0] == 255
    lying8 = ef.lying_pixels(upright, 8)
    assert lying8.size == (2, 4) and lying8.getpixel((1, 0))[0] == 255
    lying3 = ef.lying_pixels(upright, 3)
    assert lying3.size == (4, 2) and lying3.getpixel((3, 1))[0] == 255


def test_is_already_rotated():
    assert ef.is_already_rotated(None) is False
    assert ef.is_already_rotated(1) is False
    for value in (0, 3, 6, 8, 9):
        assert ef.is_already_rotated(value) is True


def test_eligible_indices():
    rows = [
        {"animal_type": "dog", "popfile1": "http://x/a.jpg"},
        {"animal_type": "cat", "popfile1": " "},
        {"animal_type": "other", "popfile1": "http://x/b.jpg"},
        {"animal_type": None, "popfile1": "http://x/c.jpg"},
        {"animal_type": "cat", "popfile1": "http://x/d.jpg"},
        {"animal_type": "dog", "popfile1": None},
    ]
    assert ef.eligible_indices(rows) == [0, 4]


def test_stats_and_cosine():
    assert ef.stats([]) == {"count": 0, "median": None, "min": None, "max": None}
    assert ef.stats([1.0, 0.5, 0.75]) == {"count": 3, "median": 0.75, "min": 0.5, "max": 1.0}
    a = np.array([1.0, 0.0], dtype=np.float32)
    assert ef.cosine(a, a * 3) == pytest.approx(1.0)
    assert ef.cosine(a, np.array([0.0, 2.0])) == pytest.approx(0.0)


def _item(cos_fixed, cos_old, equal=True, tag=6, ms_old=1.0, ms_fixed=1.5):
    return {"tag_read": tag, "pixels_equal": equal, "cos_fixed": cos_fixed, "cos_old": cos_old,
            "ms_old": ms_old, "ms_fixed": ms_fixed, "bytes": 10}


def _photo(png_items, jpeg_items):
    return {"formats": {"png": png_items, "jpeg": jpeg_items}}


def test_aggregate_and_expectations():
    photos = [
        _photo({"3": _item(1.0, 0.8, tag=3), "6": _item(1.0, 0.7), "8": _item(1.0, 0.6, tag=8)},
               {"3": _item(0.9995, 0.8, False, 3), "6": _item(0.998, 0.7, False), "8": _item(0.9999, 0.6, False, 8)}),
        _photo({"3": _item(1.0, 0.9, tag=3), "6": _item(1.0, 0.75), "8": _item(0.9985, 0.65, False, 8)},
               {"3": _item(0.9996, 0.8, False, 3), "6": _item(0.9997, 0.7, False), "8": _item(0.9999, 0.6, False, 8)}),
    ]
    agg = ef.aggregate(photos, ("png", "jpeg"))
    png, jpeg = agg["png"], agg["jpeg"]
    assert png["comparisons"] == 6 and png["pixels_equal"] == 5 and png["tag_read_ok"] == 6
    assert png["cos_fixed_below"] == 1 and png["cos_fixed"]["min"] == 0.9985
    assert png["by_orientation"]["8"]["pixels_equal"] == 1
    assert png["open_ms_extra"]["median"] == 0.5
    assert jpeg["cos_fixed_below"] == 1 and jpeg["pixels_equal"] == 0
    exp = ef.expectations(agg)
    assert exp == {"png_pixels_all_equal": False, "png_cos_all_ge_0.999": False}
    good = [_photo({t: _item(1.0, 0.5, tag=int(t)) for t in ("3", "6", "8")}, {})]
    assert ef.expectations(ef.aggregate(good, ("png",))) == {"png_pixels_all_equal": True, "png_cos_all_ge_0.999": True}
    assert ef.expectations(ef.aggregate([], ("jpeg",))) == {"png_pixels_all_equal": None, "png_cos_all_ge_0.999": None}


def _results(photos, formats=("png", "jpeg")):
    agg = ef.aggregate(photos, formats)
    return {
        "started_at": "s", "finished_at": "f", "pillow_version": "x", "public_rows_loaded": 0, "eligible": 0,
        "sampled": 0, "seed": 1, "photos_downloaded": 0, "max_photos": 50, "failures": [], "stopped": False,
        "usable_photos": len(photos), "png_check": {"supported": True},
        "source_exif": {"skipped": 0, "skipped_by_value": {}},
        "row_counts": {"before": {"public": 1, "user": 2}, "after": {"public": 1, "user": 2}},
        "aggregate": agg, "expectations": ef.expectations(agg), "large_timing": None, "live_files": None,
    }


def test_build_summary_without_photos():
    text = ef.build_summary(_results([]))
    assert "하지 못함" in text and "None" not in text


def test_build_summary_with_photos():
    photos = [_photo({"3": _item(1.0, 0.8, tag=3), "6": _item(1.0, 0.7), "8": _item(1.0, 0.6, tag=8)},
                     {"3": _item(0.9995, 0.8, False, 3), "6": _item(0.9996, 0.7, False), "8": _item(0.9999, 0.6, False, 8)})]
    text = ef.build_summary(_results(photos))
    assert "3/3" in text and "채움" in text and "None" not in text
