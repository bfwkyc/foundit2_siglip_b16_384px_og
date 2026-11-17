"""rpc_paging.fetch_all_pages·call_with_timeout_retry 단위 시험 (DB·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_rpc_paging.py   (실패가 있으면 종료 코드 1)
"""
import sys

from rpc_paging import call_with_timeout_retry, fetch_all_pages, is_statement_timeout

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

# ── call_with_timeout_retry: 시간 초과(57014)면 같은 호출을 한 번 더 (2026-11-17) ──


class CodedError(Exception):
    """postgrest APIError처럼 code 속성을 가진 가짜 오류."""

    def __init__(self, code):
        super().__init__(f"code {code}")
        self.code = code


class OtherError(Exception):
    pass


class Flaky:
    """앞의 오류들을 차례로 내고, 다 쓰면 value를 돌려준다."""

    def __init__(self, errors, value="ok"):
        self.errors = list(errors)
        self.value = value
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.value


class FakeLogger:
    def __init__(self):
        self.warnings = []

    def warning(self, fmt, *args):
        self.warnings.append(fmt % args)


def outcome(fn, **kwargs):
    try:
        return "value", call_with_timeout_retry(fn, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 시험에서 어떤 오류가 났는지 본다
        return "error", exc


check("is_statement_timeout: 문자열 57014", is_statement_timeout(CodedError("57014")))
check("is_statement_timeout: 숫자 57014도 문자열로 비교", is_statement_timeout(CodedError(57014)))
check("is_statement_timeout: 다른 코드·코드 없음은 아니다",
      not is_statement_timeout(CodedError("42883")) and not is_statement_timeout(CodedError(None))
      and not is_statement_timeout(OtherError("57014")))

fn = Flaky([])
log = FakeLogger()
check("성공하면 한 번만 부르고 로그 없음", outcome(fn, logger=log) == ("value", "ok") and fn.calls == 1 and log.warnings == [])

fn = Flaky([CodedError("57014")], value=[1, 2])
log = FakeLogger()
check("57014 한 번 뒤 성공: 결과를 돌려주고 2번 부른다", outcome(fn, logger=log) == ("value", [1, 2]) and fn.calls == 2, fn.calls)
check("다시 시도할 때 경고 1줄(코드·횟수만)", len(log.warnings) == 1 and "57014" in log.warnings[0]
      and "(1/1)" in log.warnings[0] and log.warnings[0].startswith("RPC "), log.warnings)

first, second = CodedError("57014"), CodedError("57014")
fn = Flaky([first, second])
kind, err = outcome(fn, logger=FakeLogger())
check("57014 두 번: 두 번째 오류를 그대로 낸다(2번만 부른다)", kind == "error" and err is second and fn.calls == 2, (kind, fn.calls))

fn = Flaky([CodedError("42883")])
log = FakeLogger()
kind, err = outcome(fn, logger=log)
check("다른 코드(42883)는 다시 시도하지 않는다", kind == "error" and err.code == "42883" and fn.calls == 1 and log.warnings == [], fn.calls)

fn = Flaky([OtherError("boom")])
kind, err = outcome(fn)
check("code 없는 오류는 다시 시도하지 않는다", kind == "error" and isinstance(err, OtherError) and fn.calls == 1)

fn = Flaky([CodedError("57014")])
kind, err = outcome(fn, exc_types=(OtherError,))
check("exc_types가 아닌 오류는 57014여도 다시 시도하지 않는다", kind == "error" and fn.calls == 1)

fn = Flaky([CodedError("57014")])
kind, err = outcome(fn, retries=0)
check("retries=0이면 다시 시도하지 않는다", kind == "error" and fn.calls == 1)

fn = Flaky([CodedError("57014"), CodedError("57014")])
log = FakeLogger()
check("retries=2면 두 번까지 다시 시도한다", outcome(fn, retries=2, logger=log) == ("value", "ok") and fn.calls == 3
      and len(log.warnings) == 2, (fn.calls, log.warnings))

fn = Flaky([CodedError("57014")])
check("logger가 없어도 다시 시도한다", outcome(fn) == ("value", "ok") and fn.calls == 2)

fn = Flaky([CodedError("57014")])
log = FakeLogger()
outcome(fn, logger=log, label="Public search RPC")
check("label이 경고 앞에 붙는다", log.warnings and log.warnings[0].startswith("Public search RPC hit statement timeout"), log.warnings)

# fetch_all_pages와 함께: 둘째 쪽만 한 번 시간 초과
source = Source(1500)
timeouts_left = {(1000, 1999): 1}


def page_with_one_timeout(start, end):
    def request():
        if timeouts_left.get((start, end), 0) > 0:
            timeouts_left[(start, end)] -= 1
            source.calls.append((start, end))
            raise CodedError("57014")
        return source(start, end)
    return call_with_timeout_retry(request)


rows = fetch_all_pages(page_with_one_timeout, 10000)
check("쪽 받기 중 시간 초과 1번: 같은 범위를 다시 불러 행을 잃지 않는다",
      [r["id"] for r in rows] == list(range(1500)) and source.calls == [(0, 999), (1000, 1999), (1000, 1999)], source.calls)

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
