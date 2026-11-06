// 기본 화면 시험: 앱이 처음 열렸을 때 화면이 그려지고, 사진을 올리기 전에는 검색이 막혀 있어야 한다.
// (CRA가 만들어 준 "learn react" 시험은 이 앱에 없는 글귀를 찾고 react-router도 못 불러와 실행되지 않았다. 2026-11-07 바꿈)
import { render, screen } from "@testing-library/react";

// jsdom에는 TextEncoder가 없어 react-router가 불러올 때 멈춘다. 불러오기 전에 채워 넣는다.
const { TextEncoder, TextDecoder } = require("util");
global.TextEncoder = TextEncoder;
global.TextDecoder = TextDecoder;
const { MemoryRouter } = require("react-router-dom");
const App = require("./App").default;

// react-scripts 5의 jest는 패키지의 exports 규칙을 읽지 못해 react-router/dom을 못 찾는다. 실제 파일로 이어 준다.
jest.mock(
  "react-router/dom",
  () => require("react-router/dist/development/dom-export.js"),
  { virtual: true },
);

// date-fns 4는 jest(react-scripts 5)가 읽지 못하는 ESM이다. 이 시험은 날짜 선택칸과 관계없으므로 가짜로 바꾼다.
jest.mock("@mui/x-date-pickers/AdapterDateFns", () => ({
  AdapterDateFns: function AdapterDateFns() {},
}));
jest.mock("@mui/x-date-pickers/LocalizationProvider", () => ({
  LocalizationProvider: ({ children }) => children,
}));
jest.mock("@mui/x-date-pickers/DatePicker", () => ({
  DatePicker: () => null,
}));
jest.mock("date-fns/locale/ko", () => ({ __esModule: true, default: {} }));

jest.mock("./api", () => ({
  getModels: jest.fn(() =>
    Promise.resolve({ models: ["siglip2"], default: "siglip2" }),
  ),
  searchPublicAnimals: jest.fn(() => Promise.resolve({ results: [] })),
  uploadUserImage: jest.fn(() => Promise.resolve({})),
  classifyBreed: jest.fn(() => Promise.resolve({})),
  getBreeds: jest.fn(() => Promise.resolve({ breeds: [] })),
}));

beforeEach(() => {
  window.matchMedia =
    window.matchMedia ||
    (() => ({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
    }));
  global.fetch = jest.fn(() =>
    Promise.resolve({ ok: true, json: () => Promise.resolve([]) }),
  );
});

test("처음 열면 등록 카드가 보이고, 사진을 올리기 전에는 검색과 축종 선택이 막혀 있다", async () => {
  render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>,
  );

  // 등록 카드와 안내 문구
  expect(await screen.findByPlaceholderText("예: 보리")).toBeInTheDocument();
  expect(
    screen.getByText("사진을 올리면 AI가 축종 후보를 먼저 알려 줍니다."),
  ).toBeInTheDocument();

  // 사진이 없으면 검색 버튼과 축종 칩이 막혀 있다.
  expect(
    screen.getByRole("button", { name: "공공 DB에서 유기동물 찾기" }),
  ).toBeDisabled();
  ["개", "고양이", "기타"].forEach((label) => {
    expect(screen.getByRole("button", { name: label })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});
