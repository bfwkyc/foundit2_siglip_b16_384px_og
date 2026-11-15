// 발견일 표시 글자·최근 발견 순 정렬 시험 (2026-11-15 승인 시안 "새 시안")
import {
  PUBLIC_SORT_FOUND_DATE,
  PUBLIC_SORT_SIMILARITY,
  formatFoundDateBadge,
  happenDtSortKey,
  kstYear,
  orderPublicResults,
  parseHappenDt,
  sortByFoundDateDesc,
} from "./foundDate";

// 2026-11-15 12:00 한국 시각 (= 03:00 UTC)
const NOW_2026 = Date.UTC(2026, 10, 15, 3, 0, 0);

describe("parseHappenDt", () => {
  test("YYYYMMDD를 읽는다", () => {
    expect(parseHappenDt("20261108")).toEqual({ year: 2026, month: 11, day: 8 });
    expect(parseHappenDt(" 20250101 ")).toEqual({ year: 2025, month: 1, day: 1 });
  });

  test("YYYY-MM-DD, YYYY.MM.DD도 읽는다", () => {
    expect(parseHappenDt("2026-11-08")).toEqual({ year: 2026, month: 11, day: 8 });
    expect(parseHappenDt("2026.11.08")).toEqual({ year: 2026, month: 11, day: 8 });
  });

  test("윤년 2월 29일은 있는 날짜다", () => {
    expect(parseHappenDt("20240229")).toEqual({ year: 2024, month: 2, day: 29 });
  });

  test.each([
    [undefined],
    [null],
    [""],
    ["   "],
    [20261108],
    ["2026118"],
    ["202611080"],
    ["2026ab08"],
    ["20261301"],
    ["20261100"],
    ["20260230"],
    ["20250229"],
    ["00001108"],
  ])("읽을 수 없는 값 %p → null", (value) => {
    expect(parseHappenDt(value)).toBeNull();
  });
});

describe("kstYear", () => {
  test("한국 날짜로 해가 바뀌는 순간을 따른다(PC 시간대와 무관)", () => {
    // 2025-12-31 14:59:59 UTC = 2025-12-31 23:59:59 한국
    expect(kstYear(Date.UTC(2025, 11, 31, 14, 59, 59))).toBe(2025);
    // 2025-12-31 15:00:00 UTC = 2026-01-01 00:00:00 한국
    expect(kstYear(Date.UTC(2025, 11, 31, 15, 0, 0))).toBe(2026);
    expect(kstYear(new Date(Date.UTC(2025, 11, 31, 15, 0, 0)))).toBe(2026);
  });
});

describe("formatFoundDateBadge", () => {
  test("올해면 MM.DD 발견", () => {
    expect(formatFoundDateBadge("20261108", NOW_2026)).toEqual({
      text: "11.08 발견",
      label: "발견일 2026년 11월 8일",
      isoDate: "2026-11-08",
    });
    expect(formatFoundDateBadge("20260105", NOW_2026).text).toBe("01.05 발견");
  });

  test("다른 해면 YYYY.MM.DD 발견", () => {
    expect(formatFoundDateBadge("20251231", NOW_2026)).toEqual({
      text: "2025.12.31 발견",
      label: "발견일 2025년 12월 31일",
      isoDate: "2025-12-31",
    });
    // 미래 해도 연도를 붙인다(원문 오류일 수 있어 그대로 보인다).
    expect(formatFoundDateBadge("20270101", NOW_2026).text).toBe("2027.01.01 발견");
  });

  test("없거나 읽을 수 없으면 null", () => {
    expect(formatFoundDateBadge(undefined, NOW_2026)).toBeNull();
    expect(formatFoundDateBadge(null, NOW_2026)).toBeNull();
    expect(formatFoundDateBadge("", NOW_2026)).toBeNull();
    expect(formatFoundDateBadge("정보 없음", NOW_2026)).toBeNull();
    expect(formatFoundDateBadge("20260230", NOW_2026)).toBeNull();
  });

  test("올해 판단은 한국 날짜 기준이다(UTC로는 아직 작년인 새해 첫날 아침)", () => {
    // 2026-01-01 08:00 한국 = 2025-12-31 23:00 UTC
    const newYearMorningKst = Date.UTC(2025, 11, 31, 23, 0, 0);
    expect(formatFoundDateBadge("20260101", newYearMorningKst).text).toBe("01.01 발견");
    expect(formatFoundDateBadge("20251231", newYearMorningKst).text).toBe("2025.12.31 발견");
    // 2025-12-31 23:59 한국 = 2025-12-31 14:59 UTC: 아직 2025년
    const newYearEveKst = Date.UTC(2025, 11, 31, 14, 59, 0);
    expect(formatFoundDateBadge("20251231", newYearEveKst).text).toBe("12.31 발견");
    expect(formatFoundDateBadge("20260101", newYearEveKst).text).toBe("2026.01.01 발견");
  });

  test("now를 주지 않으면 지금 시각을 쓴다", () => {
    const spy = jest.spyOn(Date, "now").mockReturnValue(NOW_2026);
    try {
      expect(formatFoundDateBadge("20261108").text).toBe("11.08 발견");
    } finally {
      spy.mockRestore();
    }
  });
});

describe("happenDtSortKey", () => {
  test("숫자 YYYYMMDD, 읽을 수 없으면 null", () => {
    expect(happenDtSortKey("20261108")).toBe(20261108);
    expect(happenDtSortKey("2026-01-02")).toBe(20260102);
    expect(happenDtSortKey("x")).toBeNull();
    expect(happenDtSortKey(undefined)).toBeNull();
  });
});

describe("sortByFoundDateDesc", () => {
  const rows = [
    { id: "a", happendt: "20261101" },
    { id: "b", happendt: "20261110" },
    { id: "c" }, // 발견일 없음
    { id: "d", happendt: "20261101" },
    { id: "e", happendt: "잘못된 값" },
    { id: "f", happendt: "20251225" },
    { id: "g", happendt: "20261110" },
  ];

  test("발견일이 최근인 순서, 같은 날은 받은 순서, 발견일 없는 행은 맨 뒤(받은 순서)", () => {
    expect(sortByFoundDateDesc(rows).map((r) => r.id)).toEqual([
      "b",
      "g",
      "a",
      "d",
      "f",
      "c",
      "e",
    ]);
  });

  test("받은 배열은 바꾸지 않고 새 배열을 돌려준다", () => {
    const before = rows.map((r) => r.id);
    const sorted = sortByFoundDateDesc(rows);
    expect(sorted).not.toBe(rows);
    expect(rows.map((r) => r.id)).toEqual(before);
    // 행 자체는 그대로(복사하지 않는다)
    expect(sorted[0]).toBe(rows[1]);
  });

  test("같은 발견일이 많아도 받은 순서를 지킨다(1,000개)", () => {
    const many = Array.from({ length: 1000 }, (_, i) => ({
      i,
      happendt: i % 2 === 0 ? "20261101" : "20261102",
    }));
    const sorted = sortByFoundDateDesc(many);
    const odd = sorted.slice(0, 500).map((r) => r.i);
    const even = sorted.slice(500).map((r) => r.i);
    expect(odd).toEqual(many.filter((r) => r.i % 2 === 1).map((r) => r.i));
    expect(even).toEqual(many.filter((r) => r.i % 2 === 0).map((r) => r.i));
  });

  test("배열이 아니면 빈 배열, 빈 행(null)도 맨 뒤로 보낸다", () => {
    expect(sortByFoundDateDesc(null)).toEqual([]);
    const withNull = [null, { id: "x", happendt: "20260101" }];
    expect(sortByFoundDateDesc(withNull)).toEqual([withNull[1], null]);
  });
});

describe("orderPublicResults", () => {
  const rows = [
    { id: "old", happendt: "20250101" },
    { id: "new", happendt: "20261101" },
  ];

  test("추천 순(PUBLIC_SORT_SIMILARITY)은 받은 배열 그대로(서버 순서)", () => {
    expect(orderPublicResults(rows, PUBLIC_SORT_SIMILARITY)).toBe(rows);
  });

  test("최근 발견 순은 발견일 내림차순", () => {
    expect(orderPublicResults(rows, PUBLIC_SORT_FOUND_DATE).map((r) => r.id)).toEqual([
      "new",
      "old",
    ]);
  });

  test("결과가 없으면(null) 그대로", () => {
    expect(orderPublicResults(null, PUBLIC_SORT_FOUND_DATE)).toBeNull();
  });
});
