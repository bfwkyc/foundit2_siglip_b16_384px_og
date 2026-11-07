"""image_proxy_guard.py와 /api/image-proxy 라우트 시험 (DB·모델·네트워크 없음).

라우트 시험은 requests.get을 가짜로 바꾼다. app을 불러오려면 backend/.env가 있어야 한다.
실행: cd clip-app/backend && .venv/bin/python test_image_proxy_guard.py   (실패가 있으면 종료 코드 1)
"""
import os
import sys
from urllib.parse import quote

import image_proxy_guard as g

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


HOSTS = g.DEFAULT_ALLOWED_HOSTS
GOOD = "http://openapi.animal.go.kr/openapi/service/rest/fileDownloadSrvc/files/shelter/2026/09/202609071709960.jpg"
GOOD_BRACKETS = "http://openapi.animal.go.kr/openapi/service/rest/fileDownloadSrvc/files/shelter/2026/09/20260909160915[1].jpg"

# ---- 허용
check("기본 허용 목록은 openapi.animal.go.kr", HOSTS == ("openapi.animal.go.kr",))
check("공공 사진 주소 허용", g.image_proxy_allowed(GOOD, HOSTS))
check("주소에 [1]이 들어 있어도 허용", g.image_proxy_allowed(GOOD_BRACKETS, HOSTS))
check("https도 허용", g.image_proxy_allowed(GOOD.replace("http://", "https://"), HOSTS))
check("대문자 호스트·끝의 점·기본 포트 허용", all(g.image_proxy_allowed(u, HOSTS) for u in (
    "http://OPENAPI.ANIMAL.GO.KR/a.jpg", "http://openapi.animal.go.kr./a.jpg", "http://openapi.animal.go.kr:80/a.jpg", "https://openapi.animal.go.kr:443/a.jpg")))
check("앞뒤 공백은 지우고 판단", g.image_proxy_allowed("  " + GOOD + "  ", HOSTS))

# ---- 거부
DENIED = {
    "로컬 주소": "http://127.0.0.1:5002/api/health",
    "localhost": "http://localhost:5002/api/health",
    "클라우드 메타데이터": "http://169.254.169.254/latest/meta-data/",
    "내부망": "http://192.168.0.1/",
    "IPv6 로컬": "http://[::1]:5002/",
    "10진수 IP": "http://2130706433/",
    "다른 사이트": "http://evil.com/a.jpg",
    "하위 도메인 속임(허용 호스트로 시작)": "http://openapi.animal.go.kr.evil.com/a.jpg",
    "허용 호스트를 경로에 넣기": "http://evil.com/openapi.animal.go.kr/a.jpg",
    "허용 호스트를 쿼리에 넣기": "http://evil.com/?h=openapi.animal.go.kr",
    "user@ 앞에 허용 호스트": "http://openapi.animal.go.kr@evil.com/a.jpg",
    "user@ 뒤에 허용 호스트": "http://evil.com@openapi.animal.go.kr/a.jpg",
    "역슬래시 우회": "http://evil.com\\@openapi.animal.go.kr/a.jpg",
    "공백이 든 주소": "http://openapi.animal.go.kr /a.jpg",
    "줄바꿈이 든 주소": "http://openapi.animal.go.kr/a.jpg\r\nHost: evil.com",
    "다른 포트": "http://openapi.animal.go.kr:5002/a.jpg",
    "file": "file:///etc/passwd",
    "ftp": "ftp://openapi.animal.go.kr/a.jpg",
    "gopher": "gopher://openapi.animal.go.kr/",
    "scheme 없음": "openapi.animal.go.kr/a.jpg",
    "// 로 시작": "//openapi.animal.go.kr/a.jpg",
    "빈 문자열": "",
    "공백만": "   ",
    "호스트 없음": "http:///a.jpg",
}
for label, url in DENIED.items():
    check(f"거부: {label}", not g.image_proxy_allowed(url, HOSTS), url)
check("문자열이 아니면 거부", not g.image_proxy_allowed(None, HOSTS) and not g.image_proxy_allowed(123, HOSTS) and not g.image_proxy_allowed(["http://openapi.animal.go.kr/"], HOSTS))
check("허용 목록이 비어 있으면 모두 거부", not g.image_proxy_allowed(GOOD, ()))

# ---- 환경 변수
check("환경 변수가 없으면 기본값", g.allowed_hosts_from_env({}) == HOSTS)
check("빈 값·쉼표뿐이면 기본값", g.allowed_hosts_from_env({"IMAGE_PROXY_ALLOWED_HOSTS": " "}) == HOSTS and g.allowed_hosts_from_env({"IMAGE_PROXY_ALLOWED_HOSTS": " , "}) == HOSTS)
check("쉼표로 여러 호스트(대소문자·공백·끝의 점 정리)", g.allowed_hosts_from_env({"IMAGE_PROXY_ALLOWED_HOSTS": " A.example.com , b.example.com. "}) == ("a.example.com", "b.example.com"))

# ---- 라우트 (가짜 requests.get)
import app as backend

calls = []


class FakeResponse:
    def __init__(self, status=200, content_type="image/jpeg", chunks=(b"abc", b"def")):
        self.status_code = status
        self.headers = {"Content-Type": content_type}
        self._chunks = chunks

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(response=self)

    def iter_content(self, chunk_size=8192):
        return iter(self._chunks)


next_response = FakeResponse()


def fake_get(url, **kwargs):
    calls.append((url, kwargs))
    return next_response


real_get = backend.requests.get
backend.requests.get = fake_get
client = backend.app.test_client()


def proxy(url=None, raw_query=None):
    calls.clear()
    path = "/api/image-proxy" + (f"?url={quote(url, safe='')}" if url is not None else (f"?{raw_query}" if raw_query else ""))
    return client.get(path)


try:
    response = proxy(GOOD)
    check("라우트: 허용 주소 200, 본문과 Content-Type 그대로", response.status_code == 200 and response.data == b"abcdef"
          and response.headers["Content-Type"] == "image/jpeg", (response.status_code, response.data))
    check("라우트: 가짜 get에 같은 주소, 리다이렉트 안 따라감", len(calls) == 1 and calls[0][0] == GOOD and calls[0][1].get("allow_redirects") is False, calls)
    response = proxy(GOOD_BRACKETS)
    check("라우트: [1]이 든 주소도 통과", response.status_code == 200 and calls and calls[0][0] == GOOD_BRACKETS)
    for label in ("로컬 주소", "localhost", "클라우드 메타데이터", "허용 호스트를 경로에 넣기", "user@ 뒤에 허용 호스트", "file", "scheme 없음"):
        response = proxy(DENIED[label])
        check(f"라우트: {label}는 403이고 가져오러 가지 않는다", response.status_code == 403 and not calls
              and "허용되지 않은" in (response.get_json(silent=True) or {}).get("error", ""), (response.status_code, calls))
    response = proxy(None)
    check("라우트: url이 없으면 400(기존 동작)", response.status_code == 400 and not calls)
    next_response = FakeResponse(status=302)
    response = proxy(GOOD)
    check("라우트: 허용된 주소의 리다이렉트 응답은 502로 막는다", response.status_code == 502 and len(calls) == 1, response.status_code)
    next_response = FakeResponse(status=404)
    response = proxy(GOOD)
    check("라우트: 원본이 404면 404(기존 동작)", response.status_code == 404, response.status_code)
    next_response = FakeResponse()

    os.environ["IMAGE_PROXY_ALLOWED_HOSTS"] = "img.example.com"
    try:
        check("라우트: 환경 변수로 허용 호스트를 바꾸면 새 호스트만 통과", proxy("http://img.example.com/a.jpg").status_code == 200
              and proxy(GOOD).status_code == 403)
    finally:
        os.environ.pop("IMAGE_PROXY_ALLOWED_HOSTS", None)
finally:
    backend.requests.get = real_get

print()
if failures:
    print(f"실패 {len(failures)}개: {failures}")
    sys.exit(1)
print("모두 통과")
