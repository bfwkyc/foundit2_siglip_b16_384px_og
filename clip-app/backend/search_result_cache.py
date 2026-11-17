"""공공 검색 결과 기억(서버 결과 캐시) (2026-11-18, 기획 `참고 문서/261118_더불러오기_결과기억_기획.md` 2절).

"더 불러오기"(같은 검색 + offset) 때 DB 벡터 검색을 다시 하지 않도록, 첫 검색에서 숨기기·품종 우선 정렬·상태 코드를
마친 정렬된 결과 행 전체와 query_info 일부를 프로세스 메모리에 잠깐 기억한다. Flask·DB를 부르지 않는 순수 모듈이다.

- 쪽 표(page token): secrets.token_urlsafe(32). 추측할 수 없는 불투명 값이다.
- 조건 지문(fingerprint): 임베딩·지역·축종·품종 코드(와 결과를 바꾸는 서버 설정)의 SHA-256. 임베딩 원본은 기억하지 않는다.
  쪽 표가 있어도 지문이 다르면 기억을 쓰지 않는다(조건이 바뀐 요청에 옛 결과를 주지 않는다).
- 만료(ttl_seconds): 넣은 때부터 센다. 꺼내도 늘어나지 않는다(결과가 최대 ttl만큼만 늦게 보이게).
- 개수 한도(max_entries): 넘치면 가장 오래 안 쓴 것(LRU)부터 버린다. 꺼내면 최근 쓴 것이 된다.
- ttl_seconds == 0이면 기능을 끈다(put·get 모두 None).
- 지금 백엔드는 Flask 한 프로세스라 threading.Lock으로 충분하다. 여러 프로세스로 늘리면 공유 저장소가 필요하다.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

TOKEN_BYTES = 32  # token_urlsafe(32) → 43글자


@dataclass(frozen=True)
class CacheEntry:
    """기억한 검색 하나. rows는 넣은 목록 그대로다(꺼낼 때 복사하지 않는다). 바꾸지 말고 잘라서만 쓴다."""
    fingerprint: str
    rows: list
    info: dict
    expires_at: float = field(repr=False)

    def slice(self, start: int, stop: int) -> list:
        """rows[start:stop] (새 목록, 행 사전은 같은 것)."""
        return self.rows[start:stop]


class ResultCache:
    """만료(TTL)와 개수 한도(LRU)가 있는 스레드 안전 기억 저장소."""

    def __init__(self, ttl_seconds: float, max_entries: int, clock=time.monotonic):
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be 0 or more")
        if max_entries < 1:
            raise ValueError("max_entries must be 1 or more")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.clock = clock
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.ttl_seconds > 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def _drop_expired(self, now: float) -> None:
        # 잠금 안에서만 부른다. 넣은 순서가 만료 순서와 같지 않으므로(꺼내면 LRU 순서가 바뀜) 모두 본다.
        expired = [token for token, entry in self._entries.items() if entry.expires_at <= now]
        for token in expired:
            del self._entries[token]

    def put(self, fingerprint: str, rows: list, info: dict) -> str | None:
        """행과 info를 기억하고 새 쪽 표를 돌려준다. 꺼져 있으면 None."""
        if not self.enabled:
            return None
        token = secrets.token_urlsafe(TOKEN_BYTES)
        with self._lock:
            now = self.clock()
            self._drop_expired(now)
            # info는 얕게 복사해 넣는다(부른 쪽이 나중에 사전을 바꿔도 기억은 그대로).
            self._entries[token] = CacheEntry(fingerprint, rows, dict(info), now + self.ttl_seconds)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
        return token

    def get(self, token, fingerprint: str) -> CacheEntry | None:
        """쪽 표의 기억. 없음·만료·지문 다름·꺼짐이면 None. 맞으면 최근 쓴 것으로 옮긴다(만료 시각은 그대로)."""
        if not self.enabled or not isinstance(token, str):
            return None
        with self._lock:
            # 만료된 기억은 꺼낼 때마다 함께 지운다(2026-11-18 독립 검토: 한가할 때 만료된 목록이 남아 메모리를 잡지 않게).
            self._drop_expired(self.clock())
            entry = self._entries.get(token)
            if entry is None:
                return None
            # 지문이 다르면 기억은 지우지 않는다(원래 조건으로 오는 요청이 계속 쓸 수 있게).
            if not secrets.compare_digest(entry.fingerprint, fingerprint):
                return None
            self._entries.move_to_end(token)
            return entry

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


def _normalized_sido(sido):
    # 검색 라우트와 같게 빈 문자열은 None(전체 지역)으로 본다.
    return None if sido == "" else sido


def _normalized_breed_codes(breed_codes):
    # None과 빈 목록은 둘 다 "품종 우선순위 없음"이다. 순서는 우선순위이므로 그대로 둔다.
    return list(breed_codes) if breed_codes else []


def make_fingerprint(embedding, sido, animal_type, breed_codes, extra=None) -> str:
    """검색 조건의 SHA-256 지문(16진수 64글자).

    embedding 값은 float으로 바꿔 넣는다(1과 1.0은 같은 값). extra에는 결과를 바꾸는 그 밖의 조건(검색 개수,
    임계값, 숨기기 설정 등)을 JSON으로 바꿀 수 있는 값으로 넣는다. 사전 키 순서와 상관없이 같은 지문이 나온다.
    """
    payload = {
        "embedding": [float(value) for value in embedding],
        "sido": _normalized_sido(sido),
        "animal_type": animal_type,
        "breed_codes": _normalized_breed_codes(breed_codes),
        "extra": extra,
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()
