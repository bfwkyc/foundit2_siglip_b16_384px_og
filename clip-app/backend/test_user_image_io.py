"""user_image_io.py 시험 (DB·네트워크·GPU 없음). EXIF 기획 6.1절.

합성 그림: 가로 40 × 세로 20, 왼쪽 위 칸(가로 20 × 세로 10)만 빨강, 나머지는 파랑.
"누운 화소 + 표시" 파일은 바로 선 그림을 표시의 반대로 바꾼 화소에 표시를 붙여 메모리에서 만든다.
실행: cd clip-app/backend && .venv/bin/python -m pytest -q test_user_image_io.py
"""
from __future__ import annotations

import logging
from io import BytesIO

import pytest
from PIL import Image, ImageOps

import user_image_io as uio

WIDTH, HEIGHT = 40, 20
RED, BLUE = (255, 0, 0), (0, 0, 255)
T = Image.Transpose
# exif_transpose가 표시마다 하는 변환의 반대(누운 화소 만들기). PIL의 ROTATE_n은 반시계 방향이다.
STORED_TRANSFORM = {
    2: T.FLIP_LEFT_RIGHT,
    3: T.ROTATE_180,
    4: T.FLIP_TOP_BOTTOM,
    5: T.TRANSPOSE,
    6: T.ROTATE_90,
    7: T.TRANSVERSE,
    8: T.ROTATE_270,
}


def upright() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BLUE)
    image.paste(RED, (0, 0, WIDTH // 2, HEIGHT // 2))
    return image


def encode(image: Image.Image, orientation=None, fmt="JPEG") -> bytes:
    buffer = BytesIO()
    options = {"quality": 95} if fmt == "JPEG" else {}
    if orientation is not None:
        exif = Image.Exif()
        exif[uio.EXIF_ORIENTATION_TAG] = orientation
        options["exif"] = exif.tobytes()
    image.save(buffer, format=fmt, **options)
    return buffer.getvalue()


def lying_file(orientation: int, fmt="JPEG") -> bytes:
    return encode(upright().transpose(STORED_TRANSFORM[orientation]), orientation, fmt)


def red_quadrant(image: Image.Image) -> str:
    """사분면 가운데 화소로 빨강 칸이 어디인지 본다(JPEG 손실에도 판별되게 큰 칸만 본다)."""
    w, h = image.size
    centers = {
        "top-left": (w // 4, h // 4), "top-right": (3 * w // 4, h // 4),
        "bottom-left": (w // 4, 3 * h // 4), "bottom-right": (3 * w // 4, 3 * h // 4),
    }
    is_red = lambda p: p[0] > 180 and p[1] < 80 and p[2] < 80
    is_blue = lambda p: p[2] > 180 and p[0] < 80 and p[1] < 80
    reds = [name for name, xy in centers.items() if is_red(image.getpixel(xy))]
    blues = [name for name, xy in centers.items() if is_blue(image.getpixel(xy))]
    assert len(reds) == 1 and len(blues) == 3, (reds, blues)
    return reds[0]


@pytest.mark.parametrize("orientation, stored", [(3, T.ROTATE_180), (6, T.ROTATE_90), (8, T.ROTATE_270)])
def test_rotation_tags_are_made_upright(orientation, stored):
    assert STORED_TRANSFORM[orientation] == stored          # 기획 6.1절의 짝 그대로
    data = lying_file(orientation)
    with Image.open(BytesIO(data)) as raw:
        assert raw.size == ((HEIGHT, WIDTH) if orientation in (6, 8) else (WIDTH, HEIGHT))
        assert red_quadrant(raw.convert("RGB")) != "top-left"            # 옛 열기는 누운 채다
    image = uio.open_upright_rgb(data)
    assert image.mode == "RGB"
    assert image.size == (WIDTH, HEIGHT)
    assert red_quadrant(image) == "top-left"


@pytest.mark.parametrize("orientation", [2, 4, 5, 7])
def test_mirror_tags_follow_exif_transpose(orientation):
    image = uio.open_upright_rgb(lying_file(orientation))
    assert image.size == (WIDTH, HEIGHT)
    assert red_quadrant(image) == "top-left"


def test_mirror_tag_2_on_upright_pixels_flips_left_right():
    image = uio.open_upright_rgb(encode(upright(), 2))
    assert image.size == (WIDTH, HEIGHT)
    assert red_quadrant(image) == "top-right"


@pytest.mark.parametrize("orientation", [None, 1, 0, 9])
def test_no_rotation_for_missing_one_or_out_of_range(orientation):
    data = encode(upright(), orientation)
    image = uio.open_upright_rgb(data)
    assert image.size == (WIDTH, HEIGHT)
    assert red_quadrant(image) == "top-left"
    with Image.open(BytesIO(data)) as raw:
        assert image.tobytes() == raw.convert("RGB").tobytes()               # 옛 열기와 화소가 같다


def test_png_with_exif_tag_is_made_upright_exactly():
    data = lying_file(6, fmt="PNG")
    image = uio.open_upright_rgb(data)
    assert image.size == (WIDTH, HEIGHT)
    assert image.tobytes() == upright().tobytes()                          # 무손실이라 화소가 정확히 같다


def test_exif_transpose_exception_falls_back_to_raw_pixels(monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise SyntaxError("broken EXIF")

    monkeypatch.setattr(uio.ImageOps, "exif_transpose", broken)
    data = lying_file(6)
    with caplog.at_level(logging.WARNING, logger=uio.logger.name):
        image = uio.open_upright_rgb(data)
    with Image.open(BytesIO(data)) as raw:
        expected = raw.convert("RGB")
    assert image.mode == "RGB" and image.size == (HEIGHT, WIDTH)           # 세우지 않은 원래 화소
    assert image.tobytes() == expected.tobytes()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "SyntaxError" in warnings[0].getMessage()
    assert "broken EXIF" not in warnings[0].getMessage()                    # 예외 내용(바이트 일부일 수 있음)은 남기지 않는다


def test_malformed_exif_segment_still_opens():
    """깨진 APP1(Exif 머리 뒤가 쓰레기)도 Pillow가 표시 없음으로 읽는다. 예외 없이 그대로 연다."""
    base = encode(upright())
    payload = b"Exif\x00\x00" + b"garbage!" * 4
    data = base[:2] + b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload + base[2:]
    image = uio.open_upright_rgb(data)
    assert image.size == (WIDTH, HEIGHT) and red_quadrant(image) == "top-left"
    assert uio.exif_orientation(data) is None


@pytest.mark.parametrize("data", [b"", b"not an image at all", b"\xff\xd8\xff\xe0garbage"])
def test_non_image_bytes_raise(data):
    with pytest.raises(Exception):
        uio.open_upright_rgb(data)


def test_truncated_image_raises_without_exif_warning(caplog):
    data = lying_file(6)
    with caplog.at_level(logging.WARNING, logger=uio.logger.name):
        with pytest.raises(OSError):
            uio.open_upright_rgb(data[: len(data) // 2])
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_rgba_png_becomes_rgb():
    rgba = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 255, 128))
    rgba.paste((255, 0, 0, 255), (0, 0, WIDTH // 2, HEIGHT // 2))
    image = uio.open_upright_rgb(encode(rgba, fmt="PNG"))
    assert image.mode == "RGB" and image.size == (WIDTH, HEIGHT)
    assert red_quadrant(image) == "top-left"


def test_rotation_info_log_has_only_the_tag_value(caplog):
    with caplog.at_level(logging.INFO, logger=uio.logger.name):
        uio.open_upright_rgb(lying_file(6))
        uio.open_upright_rgb(encode(upright(), 1))
    messages = [r.getMessage() for r in caplog.records]
    assert messages == ["Applied EXIF orientation 6 to the uploaded image."]


@pytest.mark.parametrize("orientation", [1, 2, 3, 6, 8, 0, 9])
def test_exif_orientation_reads_the_tag(orientation):
    assert uio.exif_orientation(encode(upright(), orientation)) == orientation
    assert uio.exif_orientation(encode(upright(), orientation, fmt="PNG")) == orientation


def test_exif_orientation_missing_or_unreadable_is_none():
    assert uio.exif_orientation(encode(upright())) is None
    assert uio.exif_orientation(encode(upright(), fmt="PNG")) is None
    assert uio.exif_orientation(b"not an image") is None
    assert uio.exif_orientation(b"") is None


def test_exif_orientation_does_not_decode_jpeg_pixels(monkeypatch):
    data = lying_file(6)   # 만들 때의 load는 세지 않는다
    calls = []
    original_load = Image.Image.load

    def counting_load(self):
        calls.append(self.format)
        return original_load(self)

    monkeypatch.setattr(Image.Image, "load", counting_load)
    monkeypatch.setattr(ImageOps, "exif_transpose", lambda *a, **k: pytest.fail("exif_transpose called"))
    assert uio.exif_orientation(data) == 6
    assert calls == []


def test_exif_orientation_ignores_non_integer_values():
    class FakeImage:
        def __init__(self, value):
            self.value = value

        def getexif(self):
            return {uio.EXIF_ORIENTATION_TAG: self.value}

    for value in ("6", 6.0, (6, 6), True, None):
        assert uio._orientation_of(FakeImage(value)) is None
    assert uio._orientation_of(FakeImage(6)) == 6
