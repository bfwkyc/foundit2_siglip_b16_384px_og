// 공공 결과 카드·상세 화면의 상태 글자 시험 (기획 261115 4.3·4.4, 시안 B)
import { render, screen, within } from "@testing-library/react";
import PublicApiResultDetails from "./PublicApiResultDetails";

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

const baseRow = {
  desertionno: "448000202600001",
  kindnm: "말티즈",
  upkindnm: "개",
  age: "2024(년생)",
  sexcd: "F",
  weight: "3(Kg)",
  similarity: 0.91,
  imageUrl: "http://example.invalid/a.jpg",
};

const renderCards = (rows) =>
  render(
    <MemoryRouter>
      <ResultView results={rows} searchType="public" />
    </MemoryRouter>,
  );

beforeEach(() => {
  jest.spyOn(console, "log").mockImplementation(() => {});
  // 상세 화면은 처음 그릴 때 맨 위로 올린다. jsdom에는 scrollTo가 없다.
  window.scrollTo = jest.fn();
});

afterEach(() => {
  console.log.mockRestore();
});

test("공공 결과 카드: 상태 글자가 품종 이름 아래, 요약 위에 있다", () => {
  const { container } = renderCards([
    { ...baseRow, processstate: "종료(입양)", public_status: "adopted" },
  ]);

  const info = container.querySelector(".public-result-item .result-info");
  const children = Array.from(info.children).map((el) => el.className);
  expect(children).toEqual([
    "result-header",
    "public-status-row",
    "result-summary",
    "result-actions",
  ]);
  expect(within(info.querySelector(".result-header")).getByRole("heading")).toHaveTextContent(
    "말티즈",
  );

  const badge = info.querySelector(".public-status-row .public-status");
  expect(badge).toHaveClass("public-status--gray");
  expect(badge).toHaveAttribute("data-status", "adopted");
  // 화면 읽기 프로그램은 "상태: 입양됨"으로 읽는다. 눈에는 "입양됨"만 보인다.
  expect(badge).toHaveTextContent("상태: 입양됨");
  expect(badge.querySelector(".visually-hidden")).toHaveTextContent("상태:");
  // 사진 위에는 상태를 더하지 않는다.
  expect(
    container.querySelector(".result-image-container .public-status"),
  ).toBeNull();
});

test("공공 결과 카드: 공고 끝난 보호중은 노란 띠", () => {
  renderCards([
    {
      ...baseRow,
      processstate: "보호중",
      noticeedt: "20260901",
      public_status: "protecting_notice_ended",
    },
  ]);
  const badge = screen.getByText("보호중 · 공고 끝남");
  expect(badge).toHaveClass("public-status", "public-status--yellow");
});

test("공공 결과 카드: public_status가 없으면(옛 백엔드) 상태 줄 없이 그린다", () => {
  const { container } = renderCards([{ ...baseRow, processstate: "보호중" }]);
  expect(container.querySelector(".public-result-item")).not.toBeNull();
  expect(screen.getByRole("heading", { name: "말티즈" })).toBeInTheDocument();
  expect(container.querySelector(".public-status-row")).toBeNull();
  expect(container.querySelector(".public-status")).toBeNull();
  expect(screen.queryByText(/상태:/)).toBeNull();
});

test("카드 순서는 받은 순서 그대로다", () => {
  const { container } = renderCards([
    { ...baseRow, desertionno: "1", kindnm: "가", public_status: "died", processstate: "종료(자연사)" },
    { ...baseRow, desertionno: "2", kindnm: "나", public_status: "protecting", processstate: "보호중" },
  ]);
  const names = Array.from(container.querySelectorAll(".result-header h3")).map(
    (h) => h.textContent,
  );
  expect(names).toEqual(["가", "나"]);
});

describe("상세 화면 상태 칸", () => {
  test("같은 글자 + 원문 괄호", () => {
    render(
      <PublicApiResultDetails
        itemData={{ ...baseRow, processstate: "종료(입양)", public_status: "adopted" }}
        onBackToList={() => {}}
      />,
    );
    const cell = screen.getByTestId("public-status-detail");
    expect(cell).toHaveTextContent("입양됨 (종료(입양))");
    expect(cell.querySelector(".public-status")).toHaveClass("public-status--gray");
    expect(screen.queryByText("마지막 확인:")).toBeNull();
  });

  test("stale이면 마지막 확인 날짜(한국 날짜)를 보인다", () => {
    render(
      <PublicApiResultDetails
        itemData={{
          ...baseRow,
          processstate: "보호중",
          public_status: "stale",
          api_data_retrieved_at: "2026-09-25T16:00:00+00:00",
        }}
        onBackToList={() => {}}
      />,
    );
    expect(screen.getByTestId("public-status-detail")).toHaveTextContent(
      "상태 확인 필요 (보호중)",
    );
    const row = screen.getByText("마지막 확인:").closest("tr");
    expect(row).toHaveTextContent("마지막 확인:2026-09-26");
  });

  test("public_status가 없으면 원문만 보인다 (지금까지와 같음)", () => {
    render(
      <PublicApiResultDetails
        itemData={{ ...baseRow, processstate: "종료(입양)" }}
        onBackToList={() => {}}
      />,
    );
    const cell = screen.getByTestId("public-status-detail");
    expect(cell).toHaveTextContent(/^종료\(입양\)$/);
    expect(cell.querySelector(".public-status")).toBeNull();
  });
});
