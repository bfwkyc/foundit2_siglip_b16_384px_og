"""/api/upload_user_image의 EXIF 회전 처리 라우트 시험 (Flask 테스트 클라이언트). EXIF 기획 6.2절.

SigLIP 2 서비스·Supabase 클라이언트·품종 분류기를 가짜로 바꿔 DB·모델·네트워크를 부르지 않는다.
다만 app을 불러오려면 backend/.env가 있어야 한다(test_search_priority_route.py와 같다).
실행: cd clip-app/backend && .venv/bin/python test_upload_exif_route.py   (실패가 있으면 종료 코드 1)
"""
import hashlib
import logging
import sys
import types
from io import BytesIO

import numpy as np
from PIL import Image

import app as backend
import user_image_io as uio

WIDTH, HEIGHT = 40, 20
RED, BLUE = (255, 0, 0), (0, 0, 255)
FILENAME = "secret_name_rotated.jpg"     # 로그에 파일 이름이 남지 않는지 보려고 눈에 띄는 이름을 쓴다
DIM = backend.SIGLIP2_EMBEDDING_DIM
STORED_VECTOR = [0.02] * DIM


def upright():
    image = Image.new("RGB", (WIDTH, HEIGHT), BLUE)
    image.paste(RED, (0, 0, WIDTH // 2, HEIGHT // 2))
    return image


def jpeg(image, orientation=None):
    buffer = BytesIO()
    options = {"quality": 95}
    if orientation is not None:
        exif = Image.Exif()
        exif[uio.EXIF_ORIENTATION_TAG] = orientation
        options["exif"] = exif.tobytes()
    image.save(buffer, format="JPEG", **options)
    return buffer.getvalue()


EXIF6_BYTES = jpeg(upright().transpose(Image.Transpose.ROTATE_90), 6)   # 누운 화소 + 표시 6
PLAIN_BYTES = jpeg(upright())
_payload = b"Exif\x00\x00" + b"garbage!" * 4                            # 깨진 APP1(Exif 머리 뒤가 쓰레기)
BROKEN_EXIF_BYTES = PLAIN_BYTES[:2] + b"\xff\xe1" + (len(_payload) + 2).to_bytes(2, "big") + _payload + PLAIN_BYTES[2:]


def red_quadrant(image):
    w, h = image.size
    centers = {"top-left": (w // 4, h // 4), "top-right": (3 * w // 4, h // 4),
               "bottom-left": (w // 4, 3 * h // 4), "bottom-right": (3 * w // 4, 3 * h // 4)}
    reds = [n for n, xy in centers.items() if (lambda p: p[0] > 180 and p[1] < 80 and p[2] < 80)(image.getpixel(xy))]
    return reds[0] if len(reds) == 1 else f"unclear {reds}"


# ---------------------------------------------------------------------------------------------
# 가짜 SigLIP 2 서비스: 받은 그림의 모양을 기록한다.
# ---------------------------------------------------------------------------------------------
class FakeSiglip2Service:
    def __init__(self):
        self.received = []

    def generate_image_embedding_from_image(self, image):
        self.received.append({"size": image.size, "mode": image.mode, "red": red_quadrant(image)})
        return np.full(DIM, 0.03, dtype=np.float32)


fake_service = FakeSiglip2Service()
backend.get_siglip2_embedding_service = lambda: fake_service


# ---------------------------------------------------------------------------------------------
# 가짜 Supabase: select(...).eq('image_hash', h).execute(), insert(d).execute(), update(d).eq(...).execute()
# ---------------------------------------------------------------------------------------------
class FakeQuery:
    def __init__(self, db, op, payload=None):
        self.db, self.op, self.payload, self.filters = db, op, payload, []

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def execute(self):
        if self.op == "select":
            self.db.selects.append(self.filters)
            return types.SimpleNamespace(data=[dict(self.db.existing_row)] if self.db.existing_row else [])
        if self.op == "insert":
            self.db.inserts.append(self.payload)
            return types.SimpleNamespace(data=[self.payload])
        self.db.updates.append((self.payload, self.filters))
        return types.SimpleNamespace(data=[self.payload])


class FakeTable:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def select(self, columns):
        return FakeQuery(self.db, "select")

    def insert(self, payload):
        return FakeQuery(self.db, "insert", payload)

    def update(self, payload):
        return FakeQuery(self.db, "update", payload)


class FakeSupabase:
    def __init__(self):
        self.reset(None)

    def reset(self, existing_row):
        self.existing_row = existing_row
        self.selects, self.inserts, self.updates, self.tables = [], [], [], []

    def table(self, name):
        self.tables.append(name)
        return FakeTable(self, name)


fake_db = FakeSupabase()
backend.clip_service.get_supabase_client = lambda: fake_db


# ---------------------------------------------------------------------------------------------
# 가짜 품종 분류기: 축종 판별만 흉내 낸다.
# ---------------------------------------------------------------------------------------------
class FakeClassifier:
    def classify_animal_type(self, embedding):
        return types.SimpleNamespace(
            predicted="dog",
            meta={"prompt_catalog_version": "fake"},
            public_dict=lambda: {"ai_predicted_animal_type": "dog", "animal_type_candidates": ["dog", "cat"]},
        )


backend.get_breed_classifier = lambda: FakeClassifier()


# ---------------------------------------------------------------------------------------------
# 로그 잡기 (app·user_image_io 둘 다)
# ---------------------------------------------------------------------------------------------
class Capture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.INFO)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def warnings(self):
        return [r.getMessage() for r in self.records if r.levelno >= logging.WARNING]

    def all_text(self):
        return "\n".join(r.getMessage() for r in self.records)


capture = Capture()
backend.logger.addHandler(capture)
uio.logger.addHandler(capture)
uio.logger.setLevel(logging.INFO)

client = backend.app.test_client()
failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def upload(data, existing_row=None, filename=FILENAME):
    fake_db.reset(existing_row)
    fake_service.received.clear()
    capture.records.clear()
    response = client.post(
        "/api/upload_user_image",
        data={"image": (BytesIO(data), filename)},
        content_type="multipart/form-data",
    )
    return response.status_code, response.get_json(silent=True)


UPRIGHT = {"size": (WIDTH, HEIGHT), "mode": "RGB", "red": "top-left"}
duplicate_warnings = lambda: [m for m in capture.warnings() if "Duplicate upload with EXIF orientation" in m]

# 0. 시험 파일 자체 확인: 옛 열기(표시 무시)는 누운 그림이다
with Image.open(BytesIO(EXIF6_BYTES)) as raw:
    check("시험 파일: EXIF 6 파일의 화소는 누운 채(20×40, 빨강이 왼쪽 아래)",
          raw.size == (HEIGHT, WIDTH) and red_quadrant(raw.convert("RGB")) == "bottom-left", raw.size)

# 1. 새 업로드 + EXIF 6 → 서비스가 바로 선 그림을 받고, 해시는 받은 바이트 그대로
code, body = upload(EXIF6_BYTES)
check("새 업로드 EXIF 6: 201, is_duplicate 거짓", code == 201 and body and body["is_duplicate"] is False, (code, body))
check("새 업로드 EXIF 6: 서비스가 바로 선 그림(40×20, 빨강 왼쪽 위)을 한 번 받는다",
      fake_service.received == [UPRIGHT], fake_service.received)
check("새 업로드 EXIF 6: DB에 넣는 image_hash = 받은 바이트의 SHA-256",
      len(fake_db.inserts) == 1 and fake_db.inserts[0]["image_hash"] == hashlib.sha256(EXIF6_BYTES).hexdigest(),
      [i.get("image_hash") for i in fake_db.inserts])
check("새 업로드 EXIF 6: 중복 확인도 같은 해시로 한다",
      fake_db.selects == [[("image_hash", hashlib.sha256(EXIF6_BYTES).hexdigest())]], fake_db.selects)
check("새 업로드 EXIF 6: 저장 벡터·응답 벡터는 서비스가 만든 값, 축종은 가짜 분류기 값",
      fake_db.inserts[0]["image_embedding_siglip2"] == body["embedding"] and len(body["embedding"]) == DIM
      and body["ai_predicted_animal_type"] == "dog" and fake_db.inserts[0]["ai_predicted_animal_type"] == "dog")
check("새 업로드 EXIF 6: 표시 값만 남긴 정보 로그 1건, 경고 없음, 로그에 파일 이름 없음",
      [r.getMessage() for r in capture.records if r.name == uio.logger.name]
      == ["Applied EXIF orientation 6 to the uploaded image."]
      and capture.warnings() == [] and FILENAME not in "\n".join(r.getMessage() for r in capture.records if r.name == uio.logger.name))

code, body = upload(PLAIN_BYTES)
check("새 업로드 표시 없음: 201, 서비스가 받은 그림은 지금과 같다(바로 선 그대로)",
      code == 201 and fake_service.received == [UPRIGHT], (code, fake_service.received))

# 2. 중복 + SigLIP 2 벡터 없는 옛 행 → 같은 함수로 연다(바로 선 그림), 벡터를 채운다
old_row = {"user_image_id": "old-1", "image_embedding_siglip2": None, "ai_predicted_animal_type": None}
code, body = upload(EXIF6_BYTES, existing_row=old_row)
check("중복 + 벡터 없음: 200, is_duplicate 참", code == 200 and body and body["is_duplicate"] is True, (code, body))
check("중복 + 벡터 없음: 서비스가 바로 선 그림을 받는다", fake_service.received == [UPRIGHT], fake_service.received)
check("중복 + 벡터 없음: 새 행을 넣지 않고 그 행에 벡터를 채운다",
      not fake_db.inserts and len(fake_db.updates) == 1
      and fake_db.updates[0][0]["image_embedding_siglip2"] == body["embedding"]
      and fake_db.updates[0][1] == [("user_image_id", "old-1")], (fake_db.inserts, fake_db.updates))
check("중복 + 벡터 없음: 옛 벡터 경고는 남기지 않는다(새로 세워 만들었으므로)", duplicate_warnings() == [], capture.warnings())

# 3. 중복 + 저장 벡터 있음 + 회전 표시 → 서비스 안 부름, 저장 벡터 그대로, 경고 1건
stored_row = {"user_image_id": "stored-1", "image_embedding_siglip2": STORED_VECTOR, "ai_predicted_animal_type": "cat"}
code, body = upload(EXIF6_BYTES, existing_row=stored_row)
check("중복 + 저장 벡터 + 표시 6: 200, 저장 벡터를 그대로 돌려준다",
      code == 200 and body["is_duplicate"] is True and body["embedding"] == STORED_VECTOR
      and body["user_image_id"] == "stored-1" and body["ai_predicted_animal_type"] == "cat", (code, body and body.get("user_image_id")))
check("중복 + 저장 벡터 + 표시 6: 서비스를 부르지 않는다", fake_service.received == [], fake_service.received)
check("중복 + 저장 벡터 + 표시 6: DB에 쓰지 않는다(4절 A)", not fake_db.inserts and not fake_db.updates, (fake_db.inserts, fake_db.updates))
warnings = duplicate_warnings()
check("중복 + 저장 벡터 + 표시 6: 경고 로그 1건(표시 값만, 행 id·파일 이름 없음)",
      len(warnings) == 1 and "orientation 6" in warnings[0] and "stored-1" not in warnings[0] and FILENAME not in warnings[0],
      capture.warnings())
check("중복 + 저장 벡터 + 표시 6: 경고는 그 한 건뿐", capture.warnings() == warnings, capture.warnings())

stored_row_json = dict(stored_row, image_embedding_siglip2="[" + ",".join(["0.02"] * DIM) + "]")   # Supabase가 문자열로 줄 때
for label, data in (("표시 없음", PLAIN_BYTES), ("표시 1", jpeg(upright(), 1)), ("표시 0", jpeg(upright(), 0)),
                    ("깨진 EXIF", BROKEN_EXIF_BYTES)):
    code, body = upload(data, existing_row=stored_row_json)
    check(f"중복 + 저장 벡터 + {label}: 200, 서비스 안 부름, 경고 없음",
          code == 200 and body["embedding"] == STORED_VECTOR and fake_service.received == [] and capture.warnings() == [],
          (code, fake_service.received, capture.warnings()))

# 4. 깨진 EXIF → 201
code, body = upload(BROKEN_EXIF_BYTES)
check("깨진 EXIF(쓰레기 APP1): 201, 그림은 그대로(바로 선) 서비스로 간다",
      code == 201 and fake_service.received == [UPRIGHT] and len(fake_db.inserts) == 1
      and fake_db.inserts[0]["image_hash"] == hashlib.sha256(BROKEN_EXIF_BYTES).hexdigest(), (code, fake_service.received))

original_transpose = uio.ImageOps.exif_transpose


def raising_transpose(*args, **kwargs):
    raise SyntaxError("broken EXIF")


uio.ImageOps.exif_transpose = raising_transpose
try:
    code, body = upload(EXIF6_BYTES)
    check("exif_transpose 예외: 201로 끝난다", code == 201 and body["is_duplicate"] is False, (code, body))
    check("exif_transpose 예외: 세우지 않은 원래 화소(20×40, 빨강 왼쪽 아래)로 서비스에 간다",
          fake_service.received == [{"size": (HEIGHT, WIDTH), "mode": "RGB", "red": "bottom-left"}], fake_service.received)
    check("exif_transpose 예외: 경고 1건(예외 이름만, 파일 이름 없음)",
          len(capture.warnings()) == 1 and "SyntaxError" in capture.warnings()[0] and FILENAME not in capture.warnings()[0],
          capture.warnings())
finally:
    uio.ImageOps.exif_transpose = original_transpose

# 5. 그림이 아닌 파일 → 지금처럼 400
for label, data in (("글자 바이트", b"not an image at all"), ("빈 파일", b""), ("잘린 JPEG", EXIF6_BYTES[: len(EXIF6_BYTES) // 2])):
    code, body = upload(data)
    check(f"그림 아님({label}): 400 '이미지 파일을 열 수 없습니다.', 서비스·저장 안 함",
          code == 400 and body == {"error": "이미지 파일을 열 수 없습니다."} and fake_service.received == [] and not fake_db.inserts,
          (code, body, fake_service.received))

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
