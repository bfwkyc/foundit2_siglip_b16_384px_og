"""이미지 프록시(/api/image-proxy)가 가져올 수 있는 주소를 허용 목록으로 제한한다 (2026-11-07, 공개 배포 전).

프록시가 `?url=`로 받은 아무 주소나 서버가 대신 가져가면, 공개 터널로 열었을 때 누구나 이 PC를 열린 프록시로 쓰거나
PC 안쪽 주소(127.0.0.1, 내부망, 클라우드 메타데이터 등)를 들여다볼 수 있다(SSRF). 프론트엔드가 보내는 주소는 항상
공공 API의 사진 주소(popfile1·popfile2·matched_image_url)이고 DB의 사진 주소는 모두 openapi.animal.go.kr다.

- 허용 목록: 환경 변수 IMAGE_PROXY_ALLOWED_HOSTS(쉼표로 구분, 기본 openapi.animal.go.kr). 호스트가 정확히 같을 때만 허용한다.
- http/https만, 포트는 기본(80·443)만, `user@host` 형태·공백·역슬래시·제어 문자가 든 주소는 거부한다.
"""
from __future__ import annotations

import os
from urllib.parse import urlsplit

DEFAULT_ALLOWED_HOSTS = ("openapi.animal.go.kr",)
ALLOWED_HOSTS_ENV = "IMAGE_PROXY_ALLOWED_HOSTS"


def _clean_host(host: str) -> str:
    return host.strip().lower().rstrip(".")


def allowed_hosts_from_env(environ=None) -> tuple[str, ...]:
    """환경 변수에서 허용 호스트 목록을 읽는다. 없거나 비면 기본값."""
    source = os.environ if environ is None else environ
    raw = source.get(ALLOWED_HOSTS_ENV)
    if raw is None or not raw.strip():
        return DEFAULT_ALLOWED_HOSTS
    hosts = tuple(_clean_host(item) for item in raw.split(",") if item.strip())
    return hosts or DEFAULT_ALLOWED_HOSTS


def image_proxy_allowed(url, allowed_hosts) -> bool:
    """url이 허용 목록의 호스트를 가리키는 http/https 주소일 때만 True."""
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url:
        return False
    if any(ord(char) < 32 or ord(char) == 127 or char in " \\" for char in url):
        return False   # 공백·제어 문자·역슬래시는 파서마다 해석이 달라 우회에 쓰인다
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https"):
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if not host or port not in (None, 80, 443):
        return False
    return _clean_host(host) in {_clean_host(item) for item in allowed_hosts}
