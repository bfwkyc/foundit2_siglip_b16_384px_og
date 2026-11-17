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
    """api_to_db.run 대신 쓴다. 쪽마다 (종료 코드, api_items, plan_summary, counts, stopped)를 정해 두고 가짜 JSON 로그를 쓴다.
    api_items를 정하지 않으면 꽉 찬 쪽(num_rows개)으로 본다."""

    def __init__(self, pages: dict[int, dict], api_total: int | None = 1000):
        self.pages = pages
        self.api_total = api_total
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        page = int(_arg_value(argv, "--page"))
        spec = self.pages[page]
        if spec.get("write_log", True):
            num_rows = int(_arg_value(argv, "--num-rows"))
            log = {
                "request": {"num_rows": num_rows, "page": page, "limit": None},
                "api_items": spec.get("api_items", num_rows),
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


class FakeWarmup:
    """데우기 실행기 대신 쓴다(실제 DB를 부르지 않는다). notes를 돌려주거나 error를 낸다."""

    def __init__(self, notes=None, error: Exception | None = None, order: list | None = None):
        self.notes = notes or []
        self.error = error
        self.calls = 0
        self.order = order

    def __call__(self):
        self.calls += 1
        if self.order is not None:
            self.order.append("warmup")
        if self.error is not None:
            raise self.error
        return list(self.notes)


def _args(tmp_path, *extra):
    return sc.parse_args(["--log-dir", str(tmp_path / "logs"), "--lock", str(tmp_path / "collect.lock"), *extra])


def _history(tmp_path):
    with open(tmp_path / "logs" / sc.HISTORY_NAME, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _run(tmp_path, pages, *extra, format_code=0, api_total=1000, warmup=None):
    """api_total 기본 1000: 1쪽(1,000마리)에서 목록이 끝난다. 여러 쪽을 시험할 때는 api_total을 늘린다.
    warmup을 주지 않으면 note가 없는 가짜 데우기를 쓴다(기본 실행기는 실제 DB를 부르므로 시험에서 쓰지 않는다)."""
    fake_pages, fake_format = FakePages(pages, api_total), FakeFormat(format_code)
    fake_warmup = warmup if warmup is not None else FakeWarmup()
    code = sc.collect(_args(tmp_path, *extra), page_runner=fake_pages, format_runner=fake_format, now=lambda: FIXED_NOW,
                      warmup_runner=fake_warmup)
    return code, fake_pages, fake_format


# ---- 순수 함수
def test_max_pages_validation():
    assert sc.MAX_PAGES_LIMIT == 15
    assert sc.parse_args(["--log-dir", "x"]).max_pages == 15
    assert sc.parse_args(["--log-dir", "x", "--max-pages", "1"]).max_pages == 1
    assert sc.parse_args(["--log-dir", "x", "--max-pages", "15"]).max_pages == 15
    for bad in ("0", "16", "-1", "100"):
        with pytest.raises(SystemExit):
            sc.parse_args(["--log-dir", "x", "--max-pages", bad])
    with pytest.raises(SystemExit):
        sc.parse_args([])   # --log-dir 필수
    for bad in (0, 16):
        with pytest.raises(ValueError):
            sc.check_max_pages(bad)
    assert sc.check_max_pages(15) == 15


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


def _log(items=1000, stopped=False, total=7124, num_rows=1000, insert=10, refresh=990):
    return {"plan_summary": {"insert": insert, "refresh": refresh}, "stopped": stopped, "api_total": total,
            "api_items": items, "request": {"num_rows": num_rows}}


def test_decide_next_page():
    assert sc.decide_next_page(0, _log(), 1, 15) is True                       # 목록이 남음(1000 < 7124)
    assert sc.decide_next_page(0, _log(insert=0, refresh=1000), 1, 15) is True   # 새 동물이 없어도 끝까지 훑는다
    assert sc.decide_next_page(0, _log(), 7, 15) is True                       # 7000 < 7124
    assert sc.decide_next_page(0, _log(items=124), 8, 15) is False             # 마지막 쪽(항목 < num_rows)
    assert sc.decide_next_page(0, _log(total=8000), 8, 15) is False            # 8 × 1000 ≥ 8000
    assert sc.decide_next_page(0, _log(items=0), 9, 15) is False               # 빈 쪽
    assert sc.decide_next_page(0, _log(), 15, 15) is False                     # 상한
    assert sc.decide_next_page(2, _log(), 1, 15) is False                      # 멈춤
    assert sc.decide_next_page(1, _log(), 1, 15) is False                      # 오류
    assert sc.decide_next_page(0, _log(stopped=True), 1, 15) is False
    assert sc.decide_next_page(0, None, 1, 15) is False                        # 로그 없음
    assert sc.decide_next_page(0, {"plan_summary": {}}, 1, 15) is False        # api_items 없음 → 알 수 없으면 멈춤
    assert sc.decide_next_page(0, _log(total=None), 2, 15) is True             # 전체 수가 없어도 꽉 찬 쪽이면 계속
    assert sc.decide_next_page(0, {"api_items": 1000, "api_total": 5000}, 1, 15) is True   # num_rows 없으면 1000으로 본다


def test_hit_max_pages():
    assert sc.hit_max_pages(0, _log(total=20_000), 15, 15) is True
    assert sc.hit_max_pages(0, _log(total=None), 15, 15) is True
    assert sc.hit_max_pages(0, _log(items=124, total=20_000), 15, 15) is False   # 상한 쪽에서 목록도 끝남(항목 < num_rows)
    assert sc.hit_max_pages(0, _log(total=15_000), 15, 15) is False             # 15 × 1000 ≥ 15000
    assert sc.hit_max_pages(0, _log(), 3, 15) is False
    assert sc.hit_max_pages(1, _log(), 15, 15) is False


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


def _pages_called(fake_pages):
    return [_arg_value(call, "--page") for call in fake_pages.calls]


def test_full_sweep_continues_until_list_end_by_items(tmp_path, capsys):
    # API 전체 7,124마리: 1~7쪽은 꽉 차고 8쪽은 124마리 → 8쪽에서 끝
    pages = {p: {"refresh": 1000, "refreshed": 1000} for p in range(1, 8)}
    pages[8] = {"api_items": 124, "insert": 24, "refresh": 100, "inserted": 24, "refreshed": 100}
    code, fake, fmt = _run(tmp_path, pages, api_total=7124)
    assert code == 0
    assert _pages_called(fake) == [str(p) for p in range(1, 9)]
    assert all("--apply" in call and _arg_value(call, "--num-rows") == "1000" for call in fake.calls)
    assert len(fmt.calls) == 1   # 형식 검사는 모든 쪽 뒤에 한 번
    row = _history(tmp_path)[0]
    assert row["pages_run"] == "8" and row["refreshed"] == "7100" and row["inserted"] == "24"
    assert row["note"] == "" and row["final_exit"] == "0"
    assert "목록이 끝났습니다" in capsys.readouterr().out


def test_full_sweep_continues_even_without_new_animals(tmp_path):
    # 1쪽에 새 동물이 없어도(예전 방식이면 멈췄다) 2쪽 이후의 늦게 올라온 동물을 받으러 간다
    pages = {1: {"refresh": 1000}, 2: {"insert": 496, "refresh": 504, "inserted": 496}}
    code, fake, _ = _run(tmp_path, pages, api_total=2000)
    assert code == 0 and _pages_called(fake) == ["1", "2"]
    assert _history(tmp_path)[0]["inserted"] == "496"


def test_full_sweep_stops_at_list_end_by_api_total(tmp_path):
    # 마지막 쪽이 꽉 찼어도 쪽 × num_rows ≥ api_total이면 더 부르지 않는다(3쪽은 정해 두지 않아 부르면 KeyError)
    code, fake, _ = _run(tmp_path, {1: {}, 2: {}}, api_total=2000)
    assert code == 0 and _pages_called(fake) == ["1", "2"]


def test_full_sweep_stops_when_items_less_than_num_rows(tmp_path):
    code, fake, _ = _run(tmp_path, {1: {}, 2: {"api_items": 999}}, api_total=None)
    assert code == 0 and _pages_called(fake) == ["1", "2"]


def test_full_sweep_stops_on_empty_page(tmp_path):
    code, fake, _ = _run(tmp_path, {1: {}, 2: {"api_items": 0}}, api_total=None)
    assert code == 0 and _pages_called(fake) == ["1", "2"]
    assert _history(tmp_path)[0]["pages_run"] == "2"


@pytest.mark.parametrize("bad_page, expected_exit, expected_note", [
    ({"code": 1}, 1, "p2_exit1"),
    ({"code": 2, "stopped": True}, 2, "p2_exit2"),
    ({"code": 1, "write_log": False}, 1, "p2_log_missing"),
    ({"code": 0, "write_log": False}, 0, "p2_log_missing"),
    ({"code": 0, "stopped": True}, 0, ""),
])
def test_full_sweep_stops_on_error_stop_or_missing_log(tmp_path, bad_page, expected_exit, expected_note):
    code, fake, fmt = _run(tmp_path, {1: {}, 2: bad_page, 3: {}}, api_total=5000)
    assert code == expected_exit
    assert _pages_called(fake) == ["1", "2"]   # 2쪽에서 멈추고 3쪽은 부르지 않는다
    assert len(fmt.calls) == 1
    row = _history(tmp_path)[0]
    assert row["pages_run"] == "2" and expected_note in row["note"] and "max_pages_reached" not in row["note"]


def test_full_sweep_stops_at_cap_15(tmp_path, capsys):
    pages = {p: {"refresh": 1000, "refreshed": 1000} for p in range(1, 17)}
    code, fake, _ = _run(tmp_path, pages, api_total=100_000)
    assert code == 0
    assert _pages_called(fake) == [str(p) for p in range(1, 16)]
    row = _history(tmp_path)[0]
    assert row["pages_run"] == "15" and row["refreshed"] == "15000" and "max_pages_reached" in row["note"]
    assert "경고" in capsys.readouterr().out


def test_cap_not_reported_when_list_ends_on_last_allowed_page(tmp_path):
    code, fake, _ = _run(tmp_path, {1: {}, 2: {"api_items": 500}}, "--max-pages", "2", api_total=1500)
    assert code == 0 and _pages_called(fake) == ["1", "2"]
    assert "max_pages_reached" not in _history(tmp_path)[0]["note"]


def test_smaller_max_pages_is_respected(tmp_path):
    code, fake, _ = _run(tmp_path, {1: {}, 2: {}}, "--max-pages", "1", api_total=5000)
    assert code == 0 and _pages_called(fake) == ["1"]
    assert "max_pages_reached" in _history(tmp_path)[0]["note"]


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
    code, pages, _ = _run(tmp_path, {1: {"insert": 1000}, 2: {"insert": 5, "refresh": 995}, 3: {"api_items": 10}},
                          "--check", api_total=2010)
    assert code == 0
    assert len(pages.calls) == 3 and all("--apply" not in call for call in pages.calls)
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
    warmup = FakeWarmup(["warm_dog=0.10s", "warm_cat=0.10s"])
    try:
        code, pages, fmt = _run(tmp_path, {1: {"insert": 1000}}, warmup=warmup)
    finally:
        holder.close()
    assert code == 0
    assert pages.calls == [] and fmt.calls == [] and warmup.calls == 0   # 건너뛴 차례에는 데우기도 하지 않는다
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


# ---- 데우기(기획 261117 §5)
def test_warmup_notes_recorded_after_other_notes(tmp_path):
    warmup = FakeWarmup(["warm_dog=0.42s", "warm_cat=0.31s"])
    code, _, _ = _run(tmp_path, {1: {}}, format_code=1, warmup=warmup)
    assert code == 0 and warmup.calls == 1
    assert _history(tmp_path)[0]["note"] == "format_issues;warm_dog=0.42s;warm_cat=0.31s"


def test_warmup_runs_after_format_check(tmp_path):
    order: list[str] = []

    class OrderedFormat(FakeFormat):
        def __call__(self, argv):
            order.append("format")
            return super().__call__(argv)

    fake_pages = FakePages({1: {}})
    fake_format = OrderedFormat()

    def page_runner(argv):
        order.append("page")
        return fake_pages(argv)

    code = sc.collect(_args(tmp_path), page_runner=page_runner, format_runner=fake_format, now=lambda: FIXED_NOW,
                      warmup_runner=FakeWarmup(["warm_dog=1.00s"], order=order))
    assert code == 0
    assert order == ["page", "format", "warmup"]


@pytest.mark.parametrize("pages, format_code, expected_exit", [
    ({1: {}}, 0, 0),
    ({1: {"code": 1}}, 0, 1),
    ({1: {"code": 2, "stopped": True}}, 0, 2),
    ({1: {}}, 2, 2),
])
def test_warmup_failure_recorded_but_exit_unchanged(tmp_path, pages, format_code, expected_exit):
    code, _, fmt = _run(tmp_path, pages, format_code=format_code, warmup=FakeWarmup(error=RuntimeError("boom; x=y")))
    assert code == expected_exit and len(fmt.calls) == 1
    row = _history(tmp_path)[0]
    assert row["final_exit"] == str(expected_exit)
    assert row["note"].split(";")[-1] == "warm=error:RuntimeError"   # 오류 문장은 note에 넣지 않는다


def test_warmup_error_notes_do_not_change_exit(tmp_path):
    code, _, _ = _run(tmp_path, {1: {}}, warmup=FakeWarmup(["warm_dog=error:57014", "warm_cat=0.31s"]))
    assert code == 0
    row = _history(tmp_path)[0]
    assert row["final_exit"] == "0" and row["note"] == "warm_dog=error:57014;warm_cat=0.31s"


def test_warmup_runs_in_check_mode(tmp_path):
    warmup = FakeWarmup(["warm_dog=0.20s", "warm_cat=0.10s"])
    code, pages, _ = _run(tmp_path, {1: {}}, "--check", warmup=warmup)
    assert code == 0 and warmup.calls == 1 and all("--apply" not in call for call in pages.calls)
    assert "warm_dog=0.20s" in _history(tmp_path)[0]["note"]


class FakeAPIError(Exception):
    def __init__(self, code):
        super().__init__(f"canceling statement due to statement timeout ({code})")
        self.code = code


class FakeQuery:
    """client.table(...)·client.rpc(...) 빌더 흉내. 부른 메서드를 기록하고 execute()에서 정해 둔 응답을 낸다."""

    def __init__(self, client, kind, name, params=None):
        self.client, self.kind, self.name, self.params = client, kind, name, params
        self.ops: list[tuple] = []

    def __getattr__(self, attr):
        if attr == "not_":
            self.ops.append(("not_",))
            return self

        def method(*args, **kwargs):
            self.ops.append((attr, *args))
            return self

        return method

    def execute(self):
        self.client.executed.append(self)
        response = self.client.respond(self)
        if isinstance(response, Exception):
            raise response
        return type("Response", (), {"data": response})()


class FakeClient:
    def __init__(self, respond):
        self.respond = respond
        self.executed: list[FakeQuery] = []

    def table(self, name):
        return FakeQuery(self, "table", name)

    def rpc(self, name, params):
        return FakeQuery(self, "rpc", name, params)


def _has_type_filter(query):
    return any(op[0] == "eq" and op[1] == "upkindnm" for op in query.ops)


def test_warm_up_calls_public_search_rpc_per_type():
    dog_vec, cat_vec = [0.1] * 1152, [0.2] * 1152

    def respond(query):
        if query.kind == "table":
            animal = next(op[2] for op in query.ops if op[0] == "eq")
            return [{"image_embedding_siglip2": json.dumps(dog_vec if animal == "개" else cat_vec)}]   # DB는 글자로 준다
        return [{"desertionno": "1", "similarity": 0.9}]

    client = FakeClient(respond)
    ticks = iter([10.0, 10.42, 20.0, 20.31])
    notes = sc.warm_up(client, clock=lambda: next(ticks))
    assert notes == ["warm_dog=0.42s", "warm_cat=0.31s"]
    rpcs = [q for q in client.executed if q.kind == "rpc"]
    assert [q.name for q in rpcs] == ["match_api_animal_data_siglip2"] * 2
    assert rpcs[0].params == {"query_embedding": dog_vec, "match_threshold": 0.1, "match_count": 10000,
                              "p_org_name_prefix": None, "p_animal_type": "개"}
    assert rpcs[1].params["query_embedding"] == cat_vec and rpcs[1].params["p_animal_type"] == "고양이"
    for q in rpcs:
        assert ("select", "desertionno,similarity") in q.ops and ("range", 0, 9999) in q.ops
    tables = [q for q in client.executed if q.kind == "table"]
    assert all(q.name == "api_animal_data_siglip_b_16_384px" and _has_type_filter(q) for q in tables)
    assert all(("order", "db_created_at") in [op[:2] for op in q.ops] and ("limit", 1) in q.ops for q in tables)


def test_warm_up_one_type_failure_does_not_stop_the_other():
    def respond(query):
        if query.kind == "table":
            return [{"image_embedding_siglip2": [0.1] * 1152}]
        return FakeAPIError("57014") if query.params["p_animal_type"] == "개" else []

    notes = sc.warm_up(FakeClient(respond), clock=iter([1.0, 1.5, 2.0, 2.25]).__next__)
    assert notes[0] == "warm_dog=error:57014"
    assert notes[1].startswith("warm_cat=") and notes[1].endswith("s") and "error" not in notes[1]


def test_warm_up_falls_back_to_any_row_and_reports_missing_vector():
    def respond(query):
        if query.kind == "table":
            if _has_type_filter(query):
                return []                                   # 그 축종 행이 없음
            return [{"image_embedding_siglip2": "[0.5, 0.5]"}]
        return []

    client = FakeClient(respond)
    notes = sc.warm_up(client, clock=iter([0.0, 0.05, 1.0, 1.05]).__next__)
    assert notes == ["warm_dog=0.05s", "warm_cat=0.05s"]
    assert [q for q in client.executed if q.kind == "rpc"][0].params["query_embedding"] == [0.5, 0.5]

    empty = FakeClient(lambda query: [] if query.kind == "table" else [{"x": 1}])
    assert sc.warm_up(empty) == ["warm_dog=error:no_vector", "warm_cat=error:no_vector"]
    assert not [q for q in empty.executed if q.kind == "rpc"]   # 벡터가 없으면 RPC를 부르지 않는다


def test_note_error_code_and_format():
    assert sc.note_error_code(FakeAPIError("57014")) == "57014"
    assert sc.note_error_code(ValueError("secret=abc;x")) == "ValueError"
    assert sc.note_error_code(FakeAPIError("a;b=c d,e")) == "abcde"
    assert sc.note_error_code(FakeAPIError(None)) == "FakeAPIError"
    assert sc.warmup_note("dog", 0.4199) == "warm_dog=0.42s"
    assert sc.warmup_note("cat", error="57014") == "warm_cat=error:57014"
    assert sc.parse_vector("[1, 2.5]") == [1.0, 2.5]
    assert sc.parse_vector("not json") is None and sc.parse_vector(None) is None and sc.parse_vector([]) is None
