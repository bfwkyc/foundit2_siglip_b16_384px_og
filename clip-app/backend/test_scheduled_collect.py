"""scheduled_collect.py 시험 (DB·네트워크·GPU 없음. api_to_db.run과 형식 검사를 가짜로 바꾼다).

실행: cd clip-app/backend && .venv/bin/python -m pytest -q test_scheduled_collect.py
"""
from __future__ import annotations

import csv
import datetime
import json

import pytest

import scheduled_collect as sc

FIXED_NOW = datetime.datetime(2026, 11, 16, 4, 30, 0)


def _arg_value(argv, name):
    return argv[argv.index(name) + 1]


class FakePages:
    """api_to_db.run 대신 쓴다. 쪽마다 (종료 코드, plan_summary, counts, stopped)를 정해 두고 가짜 JSON 로그를 쓴다."""

    def __init__(self, pages: dict[int, dict], api_total: int | None = 10_000):
        self.pages = pages
        self.api_total = api_total
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        page = int(_arg_value(argv, "--page"))
        spec = self.pages[page]
        if spec.get("write_log", True):
            log = {
                "request": {"num_rows": int(_arg_value(argv, "--num-rows")), "page": page, "limit": None},
                "api_total": self.api_total,
                "plan_summary": {"insert": spec.get("insert", 0), "refresh": spec.get("refresh", 0),
                                 "skip_no_photo": 0, "skip_invalid": 0},
                "counts": {"inserted": spec.get("inserted", 0), "refreshed": spec.get("refreshed", 0),
                           "photo1_failed": spec.get("photo1_failed", 0), "db_errors": spec.get("db_errors", 0)},
                "stopped": spec.get("stopped", False),
                "finished": not spec.get("stopped", False),
            }
            with open(_arg_value(argv, "--log"), "w", encoding="utf-8") as file:
                json.dump(log, file)
        return spec.get("code", 0)


class FakeFormat:
    def __init__(self, code=0):
        self.code = code
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        return self.code


def _args(tmp_path, *extra):
    return sc.parse_args(["--log-dir", str(tmp_path / "logs"), "--lock", str(tmp_path / "collect.lock"), *extra])


def _history(tmp_path):
    with open(tmp_path / "logs" / sc.HISTORY_NAME, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _run(tmp_path, pages, *extra, format_code=0, api_total=10_000):
    fake_pages, fake_format = FakePages(pages, api_total), FakeFormat(format_code)
    code = sc.collect(_args(tmp_path, *extra), page_runner=fake_pages, format_runner=fake_format, now=lambda: FIXED_NOW)
    return code, fake_pages, fake_format


# ---- 순수 함수
def test_max_pages_validation():
    assert sc.parse_args(["--log-dir", "x"]).max_pages == 3
    assert sc.parse_args(["--log-dir", "x", "--max-pages", "1"]).max_pages == 1
    for bad in ("0", "4", "-1", "10"):
        with pytest.raises(SystemExit):
            sc.parse_args(["--log-dir", "x", "--max-pages", bad])
    with pytest.raises(SystemExit):
        sc.parse_args([])   # --log-dir 필수
    with pytest.raises(ValueError):
        sc.check_max_pages(4)


def test_page_argv_check_mode_has_no_apply():
    assert sc.page_argv(1, "/l/a.json", apply=True) == ["--apply", "--num-rows", "1000", "--page", "1", "--log", "/l/a.json"]
    assert "--apply" not in sc.page_argv(2, "/l/b.json", apply=False)


@pytest.mark.parametrize("codes, expected", [
    ([0], 0), ([0, 0, 0], 0), ([2], 2), ([0, 2], 2), ([1], 1), ([2, 1], 1), ([1, 2], 1), ([0, 0, 1], 1),
    ([0, 5], 1), ([], 0),
])
def test_worst_code(codes, expected):
    assert sc.worst_code(codes) == expected


@pytest.mark.parametrize("collect_exit, format_exit, expected", [
    (0, 0, 0), (0, 1, 0), (0, 2, 2), (0, None, 0),
    (1, 0, 1), (1, 1, 1), (1, 2, 1), (2, 0, 2), (2, 1, 2), (2, 2, 2),
])
def test_final_exit(collect_exit, format_exit, expected):
    assert sc.final_exit(collect_exit, format_exit) == expected


def _log(insert, refresh, stopped=False, total=10_000, num_rows=1000):
    return {"plan_summary": {"insert": insert, "refresh": refresh}, "stopped": stopped, "api_total": total,
            "request": {"num_rows": num_rows}}


def test_decide_next_page():
    assert sc.decide_next_page(0, _log(1000, 0), 1, 3) is True          # 전부 새 동물 → 빈틈
    assert sc.decide_next_page(0, _log(170, 830), 1, 3) is False        # 이미 있는 동물이 있음
    assert sc.decide_next_page(0, _log(0, 0), 1, 3) is False            # 새 동물 없음
    assert sc.decide_next_page(0, _log(1000, 0), 3, 3) is False         # 최대 쪽
    assert sc.decide_next_page(2, _log(1000, 0), 1, 3) is False         # 멈춤
    assert sc.decide_next_page(1, _log(1000, 0), 1, 3) is False         # 오류
    assert sc.decide_next_page(0, _log(1000, 0, stopped=True), 1, 3) is False
    assert sc.decide_next_page(0, None, 1, 3) is False                  # 로그 없음
    assert sc.decide_next_page(0, {"plan_summary": {}}, 1, 3) is False  # 계획 값 없음
    assert sc.decide_next_page(0, _log(500, 0, total=1500), 2, 3) is False   # API 목록이 이 쪽에서 끝남
    assert sc.decide_next_page(0, _log(500, 0, total=None), 2, 3) is True


# ---- collect(가짜 수집 도구)
def test_normal_day_runs_one_page(tmp_path):
    code, pages, fmt = _run(tmp_path, {1: {"insert": 170, "refresh": 830, "inserted": 168, "refreshed": 830, "photo1_failed": 2}})
    assert code == 0
    assert len(pages.calls) == 1 and "--apply" in pages.calls[0]
    assert _arg_value(pages.calls[0], "--log").endswith("20261116_043000_p1.json")
    assert fmt.calls == [["--json", str(tmp_path / "logs" / "20261116_043000_format.json")]]
    rows = _history(tmp_path)
    assert len(rows) == 1
    row = rows[0]
    assert row["mode"] == "apply" and row["pages_run"] == "1"
    assert (row["inserted"], row["refreshed"], row["photo1_failed"], row["db_errors"]) == ("168", "830", "2", "0")
    assert row["stopped"] == "False" and row["collect_exit"] == "0" and row["format_exit"] == "0" and row["final_exit"] == "0"
    assert row["started_at"].startswith("2026-11-16T04:30:00")


def test_gap_fetches_next_page_then_stops_on_refresh(tmp_path):
    code, pages, _ = _run(tmp_path, {1: {"insert": 1000, "inserted": 1000}, 2: {"insert": 300, "refresh": 700, "inserted": 300}})
    assert code == 0
    assert [_arg_value(call, "--page") for call in pages.calls] == ["1", "2"]
    row = _history(tmp_path)[0]
    assert row["pages_run"] == "2" and row["inserted"] == "1300" and "gap_filled_2pages" in row["note"]


def test_gap_stops_at_max_pages(tmp_path):
    all_new = {"insert": 1000, "inserted": 1000}
    code, pages, _ = _run(tmp_path, {1: all_new, 2: all_new, 3: all_new, 4: all_new})
    assert code == 0
    assert [_arg_value(call, "--page") for call in pages.calls] == ["1", "2", "3"]
    row = _history(tmp_path)[0]
    assert row["pages_run"] == "3" and row["inserted"] == "3000" and "gap_max_pages_reached" in row["note"]


def test_gap_respects_smaller_max_pages(tmp_path):
    all_new = {"insert": 1000, "inserted": 1000}
    _, pages, _ = _run(tmp_path, {1: all_new, 2: all_new}, "--max-pages", "1")
    assert len(pages.calls) == 1


def test_stopped_page_stops_and_returns_2(tmp_path):
    code, pages, fmt = _run(tmp_path, {1: {"code": 2, "insert": 1000, "inserted": 40, "stopped": True}, 2: {}})
    assert code == 2
    assert len(pages.calls) == 1
    assert len(fmt.calls) == 1   # 읽기 전용 형식 검사는 그래도 돈다
    row = _history(tmp_path)[0]
    assert row["stopped"] == "True" and row["collect_exit"] == "2" and row["final_exit"] == "2" and "p1_exit2" in row["note"]


def test_error_page_without_log_returns_1(tmp_path):
    code, pages, fmt = _run(tmp_path, {1: {"code": 1, "write_log": False}, 2: {}})
    assert code == 1
    assert len(pages.calls) == 1 and len(fmt.calls) == 1
    row = _history(tmp_path)[0]
    assert row["collect_exit"] == "1" and row["final_exit"] == "1"
    assert "p1_exit1" in row["note"] and "p1_log_missing" in row["note"] and row["inserted"] == "0"


def test_format_issues_do_not_fail_but_format_error_does(tmp_path):
    code, _, _ = _run(tmp_path, {1: {"insert": 10, "refresh": 990}}, format_code=1)
    assert code == 0
    assert _history(tmp_path)[-1]["format_exit"] == "1" and "format_issues" in _history(tmp_path)[-1]["note"]
    code, _, _ = _run(tmp_path, {1: {"insert": 10, "refresh": 990}}, format_code=2)
    assert code == 2
    assert _history(tmp_path)[-1]["final_exit"] == "2" and "format_error" in _history(tmp_path)[-1]["note"]


def test_check_mode_does_not_pass_apply(tmp_path):
    code, pages, _ = _run(tmp_path, {1: {"insert": 1000}, 2: {"insert": 5, "refresh": 995}}, "--check")
    assert code == 0
    assert len(pages.calls) == 2 and all("--apply" not in call for call in pages.calls)
    assert _history(tmp_path)[0]["mode"] == "check"


def test_csv_header_written_once_and_rows_appended(tmp_path):
    for _ in range(3):
        _run(tmp_path, {1: {"insert": 1, "refresh": 999}})
    text = (tmp_path / "logs" / sc.HISTORY_NAME).read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0] == ",".join(sc.CSV_COLUMNS)
    assert sum(1 for line in lines if line.startswith("started_at")) == 1
    assert len(lines) == 4 and "\r" not in text


def test_log_dir_is_created(tmp_path):
    assert not (tmp_path / "logs").exists()
    _run(tmp_path, {1: {"insert": 1, "refresh": 1}})
    assert (tmp_path / "logs" / sc.HISTORY_NAME).exists()


def test_lock_contention_skips_and_records(tmp_path, capsys):
    lock_path = str(tmp_path / "collect.lock")
    holder = sc.try_lock(lock_path)   # 다른 수집이 잡고 있는 상황(같은 프로세스라도 다른 열린 파일이면 flock은 겹친다)
    assert holder is not None
    try:
        code, pages, fmt = _run(tmp_path, {1: {"insert": 1000}})
    finally:
        holder.close()
    assert code == 0
    assert pages.calls == [] and fmt.calls == []
    rows = _history(tmp_path)
    assert len(rows) == 1 and rows[0]["note"] == "skipped_locked" and rows[0]["final_exit"] == "0" and rows[0]["pages_run"] == "0"
    assert "건너뜁니다" in capsys.readouterr().out
    # 잠금이 풀리면 다시 돈다
    code, pages, _ = _run(tmp_path, {1: {"insert": 1, "refresh": 1}})
    assert code == 0 and len(pages.calls) == 1 and len(_history(tmp_path)) == 2


def test_lock_released_after_run(tmp_path):
    _run(tmp_path, {1: {"insert": 1, "refresh": 1}})
    handle = sc.try_lock(str(tmp_path / "collect.lock"))
    assert handle is not None
    handle.close()


def test_default_page_runner_maps_bad_args_to_error():
    assert sc.default_page_runner(["--page", "0"]) == 1   # api_to_db.parse_args 오류(네트워크 없음)
