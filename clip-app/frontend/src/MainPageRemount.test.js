// 회귀 시험: App 상태가 바뀌어도 등록 카드에 입력한 값이 사라지지 않아야 한다.
// 예전에는 MainPage를 App 안에서 만들어서, App 상태가 바뀔 때마다 화면 조각이 새로 만들어졌다.
import { render, screen, fireEvent } from "@testing-library/react";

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

test("App 상태가 바뀌어도 등록 카드의 입력값이 남는다", async () => {
  render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>,
  );

  // 등록 카드의 동물 이름 칸에 값을 입력한다.
  const nameInput = await screen.findByPlaceholderText("예: 보리");
  fireEvent.change(nameInput, { target: { value: "초코" } });
  expect(screen.getByPlaceholderText("예: 보리").value).toBe("초코");

  // App이 가진 상태(시/도 선택)를 바꾼다. 예전에는 이때 화면 조각이 새로 만들어졌다.
  const sido = await screen.findByLabelText("시/도 선택:");
  const secondOption = sido.querySelectorAll("option")[1];
  fireEvent.change(sido, { target: { value: secondOption.value } });
  expect(sido.value).toBe(secondOption.value);

  // 입력값이 남아 있어야 한다.
  expect(screen.getByPlaceholderText("예: 보리").value).toBe("초코");
});
