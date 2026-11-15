// 공공 결과 카드 사진 왼쪽 위 발견일 표시 시험 (2026-11-15 승인 시안 "새 시안")
import { render } from "@testing-library/react";

// jsdom에는 TextEncoder가 없어 react-router가 불러올 때 멈춘다. 불러오기 전에 채워 넣는다.
const { TextEncoder, TextDecoder } = require("util");
global.TextEncoder = TextEncoder;
global.TextDecoder = TextDecoder;
const { MemoryRouter } = require("react-router-dom");
const ResultView = require("./ResultView").default;

// react-scripts 5의 jest는 패키지의 exports 규칙을 읽지 못해 react-router/dom을 못 찾는다. 실제 파일로 이어 준다.
jest.mock(
  "react-router/dom",
  () => require("react-router/dist/development/dom-export.js"),
  { virtual: true },
);

jest.mock("../api", () => ({ getResultDetails: jest.fn() }));

// 2026-11-15 12:00 한국 시각
const NOW_2026 = Date.UTC(2026, 10, 15, 3, 0, 0);

const baseRow = {
  desertionno: "448000202600001",
  kindnm: "말티즈",
  upkindnm: "개",
  age: "2024(년생)",
  sexcd: "F",
  weight: "3(Kg)",
  similarity: 0.913,
  imageUrl: "http://example.invalid/a.jpg",
  public_status: "protecting",
  processstate: "보호중",
};

const renderCards = (rows, searchType = "public") =>
  render(
    <MemoryRouter>
      <ResultView results={rows} searchType={searchType} />
    </MemoryRouter>,
  );

beforeEach(() => {
  jest.spyOn(console, "log").mockImplementation(() => {});
  jest.spyOn(Date, "now").mockReturnValue(NOW_2026);
});

afterEach(() => {
  jest.restoreAllMocks();
});

test("올해 발견이면 사진 왼쪽 위에 'MM.DD 발견', 오른쪽 위에 닮은 정도", () => {
  const { container } = renderCards([{ ...baseRow, happendt: "20261108" }]);

  const badges = container.querySelector(
    ".public-result-item .result-image-container .result-image-badges",
  );
  expect(badges).not.toBeNull();
  // 순서: 발견일(왼쪽) → 닮은 정도(오른쪽)
  expect(Array.from(badges.children).map((el) => el.className)).toEqual([
    "found-date-badge",
    "similarity-badge",
  ]);

  const badge = badges.querySelector(".found-date-badge");
  expect(badge).toHaveAttribute("data-found-date", "2026-11-08");
  // 눈에 보이는 글자는 화면 읽기 프로그램이 읽지 않고, 대신 숨긴 글자로 날짜 전체를 읽는다.
  const visible = badge.querySelector('[aria-hidden="true"]');
  expect(visible).toHaveTextContent(/^11\.08 발견$/);
  expect(badge.querySelector(".visually-hidden")).toHaveTextContent(
    /^발견일 2026년 11월 8일$/,
  );
  expect(badges.querySelector(".similarity-badge")).toHaveTextContent("91.3%");
});

test("다른 해 발견이면 'YYYY.MM.DD 발견'", () => {
  const { container } = renderCards([{ ...baseRow, happendt: "20251230" }]);
  const badge = container.querySelector(".found-date-badge");
  expect(badge.querySelector('[aria-hidden="true"]')).toHaveTextContent(
    /^2025\.12\.30 발견$/,
  );
  expect(badge.querySelector(".visually-hidden")).toHaveTextContent(
    "발견일 2025년 12월 30일",
  );
});

test.each([
  ["없음", undefined],
  ["빈 글자", ""],
  ["잘못된 값", "2026-13-40"],
])("발견일이 %s이면 발견일 표시가 없고 닮은 정도는 그대로", (_name, happendt) => {
  const { container } = renderCards([{ ...baseRow, happendt }]);
  expect(container.querySelector(".found-date-badge")).toBeNull();
  expect(
    container.querySelector(".result-image-badges .similarity-badge"),
  ).toHaveTextContent("91.3%");
});

test("로컬(공공 아님) 결과에는 발견일을 그리지 않는다", () => {
  const { container } = renderCards(
    [
      {
        id: 7,
        breed: "푸들",
        similarity: 0.5,
        happendt: "20261108",
        imageUrl: "http://example.invalid/b.jpg",
      },
    ],
    "local",
  );
  expect(container.querySelector(".found-date-badge")).toBeNull();
  expect(container.querySelector(".result-image-badges")).toBeNull();
});
