"""사용자 사진을 EXIF 회전 표시대로 세워 여는 함수 (기획: 참고 문서/261115_사진회전_EXIF처리_기획.md 3.1절).

- 휴대폰 사진은 화소가 누운 채 저장되고 회전 표시(EXIF 0x0112)가 따로 붙는 일이 많다.
  브라우저는 표시대로 세워 보여 주므로, 서버도 같은 모습으로 벡터를 만들려고 먼저 세운다.
- 거울 표시(2·4·5·7)도 `ImageOps.exif_transpose`가 하는 그대로 따른다(기획 10절 7번).
- `app`·모델·DB를 불러오지 않는다. `.env` 없이 시험할 수 있고, 측정 도구도 운영과 같은 함수를 쓴다.
- 로그에는 표시 값만 남긴다. 파일 이름·화소·벡터는 남기지 않는다.
"""
from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

EXIF_ORIENTATION_TAG = 0x0112
# exif_transpose가 화소를 바꾸는 표시 값(1은 그대로, 1~8 밖의 값은 Pillow가 돌리지 않는다).
TRANSPOSING_ORIENTATIONS = frozenset(range(2, 9))


def open_upright_rgb(image_bytes: bytes) -> Image.Image:
    """받은 바이트를 열어 EXIF 회전 표시대로 세운 RGB 그림을 돌려준다.

    - 그림으로 읽을 수 없는 바이트(그림이 아님, 잘린 파일 등)는 예외를 낸다. 부르는 쪽이 지금처럼 400·500으로 처리한다.
    - 표시가 없거나 1, 또는 1~8 밖이면 화소를 바꾸지 않는다.
    - `exif_transpose`가 예외를 내면(깨진 EXIF) 경고 로그를 남기고 세우지 않은 원래 화소로 연다.
    """
    image = Image.open(BytesIO(image_bytes))
    # 화소를 먼저 다 읽는다. 읽기 실패는 EXIF 문제가 아니므로 아래 대비로 넘기지 않고 그대로 예외를 낸다.
    image.load()
    try:
        orientation = _orientation_of(image)
        image = ImageOps.exif_transpose(image)
    except Exception as error:
        logger.warning(
            "EXIF orientation could not be applied (%s); using the stored pixels as they are.",
            type(error).__name__,
        )
    else:
        if orientation in TRANSPOSING_ORIENTATIONS:
            logger.info("Applied EXIF orientation %s to the uploaded image.", orientation)
    return image.convert("RGB")


def exif_orientation(image_bytes: bytes) -> int | None:
    """회전 표시(0x0112) 값을 돌려준다. 표시가 없거나, 정수가 아니거나, 읽을 수 없으면 None.

    JPEG는 머리 부분만 읽고 화소는 풀지 않는다. 1~8 밖의 정수(0, 9 등)도 그대로 돌려주므로,
    "화소가 바뀌는 표시인지"는 `in TRANSPOSING_ORIENTATIONS`로 본다. 예외를 내지 않는다.
    """
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            return _orientation_of(image)
    except Exception:
        return None


def _orientation_of(image: Image.Image) -> int | None:
    value = image.getexif().get(EXIF_ORIENTATION_TAG)
    # exif_transpose는 정수 값으로만 돌린다(사전 조회). 같은 기준으로 정수만 표시로 본다.
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None
