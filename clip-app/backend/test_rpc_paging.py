"""rpc_paging.fetch_all_pages 단위 시험 (DB·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_rpc_paging.py   (실패가 있으면 종료 코드 1)
"""
import sys

from rpc_paging import fetch_all_pages

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


class Source:
    """total행을 가진 가짜 서버. 요청한 범위를 돌려주고, 서버 Max Rows(cap)보다 많이는 주지 않는다."""

    def __init__(self, total, cap=1000):
        self.rows = [{"id": i} for i in range(total)]
        self.cap = cap
        self.calls = []

    def __call__(self, start, end):
        self.calls.append((start, end))
        return self.rows[start:end + 1][: self.cap]


def run(total, limit, page_size=1000, cap=1000):
    source = Source(total, cap)
    rows = fetch_all_pages(source, limit, page_size)
    return rows, source.calls


rows, calls = run(0, 10000)
check("행이 없으면 한 번 부르고 빈 목록", rows == [] and calls == [(0, 999)], calls)

rows, calls = run(638, 10000)
check("1000행 미만은 한 번만 부른다", len(rows) == 638 and calls == [(0, 999)], calls)

rows, calls = run(1000, 10000)
check("정확히 1000행이면 한 번 더 불러 끝을 확인한다", len(rows) == 1000 and calls == [(0, 999), (1000, 1999)], calls)

rows, calls = run(2500, 10000)
check("2500행은 3번에 나눠 모두 받는다", len(rows) == 2500 and calls == [(0, 999), (1000, 1999), (2000, 2999)], calls)
check("순서가 이어지고 중복이 없다", [r["id"] for r in rows] == list(range(2500)))

rows, calls = run(2500, 1500)
check("limit이 1500이면 1500행까지만, 둘째 쪽은 범위를 줄여 부른다", len(rows) == 1500 and calls == [(0, 999), (1000, 1499)], calls)

rows, calls = run(2500, 50)
check("limit이 쪽보다 작으면 그만큼만 요청한다", len(rows) == 50 and calls == [(0, 49)], calls)

rows, calls = run(638, 10000, page_size=100)
check("쪽 크기 100: 7번에 나눠 638행", len(rows) == 638 and len(calls) == 7 and [r["id"] for r in rows] == list(range(638)), calls)

rows, calls = run(5000, 10000, page_size=1000, cap=1000)
check("5000행 전부 받는다", len(rows) == 5000 and len(calls) == 6, len(calls))  # 5쪽 + 끝 확인 1번

rows, calls = run(0, 0)
check("limit이 0이면 부르지 않는다", rows == [] and calls == [])
rows, calls = run(10, 10, page_size=0)
check("쪽 크기가 0이면 부르지 않는다", rows == [] and calls == [])

none_calls = []
rows = fetch_all_pages(lambda s, e: none_calls.append((s, e)) or None, 100)
check("fetch_page가 None을 주면 빈 쪽으로 보고 멈춘다", rows == [] and len(none_calls) == 1)

# 서버 Max Rows(500)가 쪽 크기(1000)보다 작으면 첫 쪽이 작게 와서 거기서 멈춘다(문서에 적은 한계).
rows, calls = run(2000, 10000, page_size=1000, cap=500)
check("서버 Max Rows가 쪽 크기보다 작으면 잘린다(환경 변수로 쪽 크기를 맞춰야 함)", len(rows) == 500)
rows, calls = run(2000, 10000, page_size=500, cap=500)
check("쪽 크기를 서버 Max Rows에 맞추면 모두 받는다", len(rows) == 2000, len(rows))

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
