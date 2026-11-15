// 상태 코드 → 글자·색 이름 바꾸기 시험 (기획 261115 4.2, 시안 B)
import {
  PUBLIC_STATUS_CODES,
  formatKstDate,
  getPublicStatusDetail,
  getPublicStatusDisplay,
} from "./publicStatus";

describe("getPublicStatusDisplay", () => {
  const cases = [
    ["protecting", "보호중", "보호중", "green"],
    ["protecting_notice_ended", "보호중", "보호중 · 공고 끝남", "yellow"],
    ["stale", "보호중", "상태 확인 필요", "gray"],
    ["adopted", "종료(입양)", "입양됨", "gray"],
    ["donated", "종료(기증)", "기증됨", "gray"],
    ["released", "종료(방사)", "방사됨", "gray"],
    ["returned", "종료(반환)", "반환됨", "gray"],
    ["died", "종료(자연사)", "자연사", "muted"],
    ["euthanized", "종료(안락사)", "안락사", "muted"],
    ["other", "종료(기타)", "종료(기타)", "gray"],
    ["unknown", null, "상태 정보 없음", "gray"],
  ];

  test("계약의 11개 코드를 모두 다룬다", () => {
    expect(cases.map(([code]) => code).sort()).toEqual(
      [...PUBLIC_STATUS_CODES].sort(),
    );
  });

  test.each(cases)("%s → 글자와 색", (code, processstate, label, tone) => {
    const display = getPublicStatusDisplay({ public_status: code, processstate });
    expect(display).toEqual({
      code,
      label,
      tone,
      className: `public-status public-status--${tone}`,
    });
  });

  test("other는 원문 앞뒤 공백을 지우고, 원문이 비면 상태 정보 없음", () => {
    expect(
      getPublicStatusDisplay({ public_status: "other", processstate: "  공고중 " })
        .label,
    ).toBe("공고중");
    expect(
      getPublicStatusDisplay({ public_status: "other", processstate: "" }).label,
    ).toBe("상태 정보 없음");
    expect(
      getPublicStatusDisplay({ public_status: "other", processstate: null }).label,
    ).toBe("상태 정보 없음");
  });

  test("public_status가 없으면(옛 백엔드) 아무것도 만들지 않는다", () => {
    expect(getPublicStatusDisplay({ processstate: "보호중" })).toBeNull();
    expect(getPublicStatusDisplay({ public_status: null })).toBeNull();
    expect(getPublicStatusDisplay({ public_status: 3 })).toBeNull();
    expect(getPublicStatusDisplay(null)).toBeNull();
    expect(getPublicStatusDisplay(undefined)).toBeNull();
  });

  test("모르는 코드는 글자를 보이지 않는다", () => {
    expect(getPublicStatusDisplay({ public_status: "something_new" })).toBeNull();
    expect(getPublicStatusDisplay({ public_status: "" })).toBeNull();
  });

  test("processstate만으로 판정하지 않는다(코드가 기준)", () => {
    expect(
      getPublicStatusDisplay({ public_status: "protecting", processstate: "종료(입양)" })
        .label,
    ).toBe("보호중");
  });
});

describe("formatKstDate", () => {
  test("UTC 시각을 한국 날짜로 바꾼다 (날짜가 넘어가는 경우 포함)", () => {
    expect(formatKstDate("2026-09-26T03:00:00+00:00")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-25T15:00:00+00:00")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-25T14:59:59+00:00")).toBe("2026-09-25");
  });

  test("마이크로초·Z·+09:00·공백 구분·시간대 없는 값", () => {
    expect(formatKstDate("2026-09-25T15:30:01.123456+00:00")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-25T15:30:01Z")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-26T00:10:00+09:00")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-25 15:30:01+00:00")).toBe("2026-09-26");
    expect(formatKstDate("2026-09-25T15:30:01")).toBe("2026-09-26");
  });

  test("읽을 수 없는 값은 null", () => {
    expect(formatKstDate(null)).toBeNull();
    expect(formatKstDate(undefined)).toBeNull();
    expect(formatKstDate("")).toBeNull();
    expect(formatKstDate("어제")).toBeNull();
    expect(formatKstDate(12345)).toBeNull();
  });
});

describe("getPublicStatusDetail", () => {
  test("글자 + 원문 괄호", () => {
    const detail = getPublicStatusDetail({
      public_status: "adopted",
      processstate: "종료(입양)",
    });
    expect(detail.display.label).toBe("입양됨");
    expect(detail.rawText).toBe("종료(입양)");
    expect(detail.lastCheckedDate).toBeNull();
  });

  test("글자와 원문이 같으면 괄호를 붙이지 않는다", () => {
    expect(
      getPublicStatusDetail({ public_status: "protecting", processstate: "보호중" })
        .rawText,
    ).toBe("");
    expect(
      getPublicStatusDetail({ public_status: "other", processstate: "종료(기타)" })
        .rawText,
    ).toBe("");
  });

  test("stale이면 마지막 확인 한국 날짜를 준다", () => {
    const detail = getPublicStatusDetail({
      public_status: "stale",
      processstate: "보호중",
      api_data_retrieved_at: "2026-09-25T16:00:00+00:00",
    });
    expect(detail.display.label).toBe("상태 확인 필요");
    expect(detail.rawText).toBe("보호중");
    expect(detail.lastCheckedDate).toBe("2026-09-26");
  });

  test("stale이 아니면 마지막 확인 날짜를 주지 않는다", () => {
    expect(
      getPublicStatusDetail({
        public_status: "protecting",
        processstate: "보호중",
        api_data_retrieved_at: "2026-11-15T00:00:00+00:00",
      }).lastCheckedDate,
    ).toBeNull();
  });

  test("stale인데 확인 시각이 없으면 날짜 줄이 없다", () => {
    expect(
      getPublicStatusDetail({ public_status: "stale", processstate: "보호중" })
        .lastCheckedDate,
    ).toBeNull();
  });

  test("public_status가 없으면 원문만 (지금까지와 같음)", () => {
    expect(getPublicStatusDetail({ processstate: "종료(입양)" })).toEqual({
      display: null,
      rawText: "종료(입양)",
      lastCheckedDate: null,
    });
    expect(getPublicStatusDetail({})).toEqual({
      display: null,
      rawText: "",
      lastCheckedDate: null,
    });
  });
});
