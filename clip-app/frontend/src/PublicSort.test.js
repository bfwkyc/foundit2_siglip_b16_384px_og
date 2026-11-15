// 공공 검색 결과 정렬 고르기 시험: 정렬 [추천 순 | 최근 발견 순] (2026-11-15 승인 시안 "새 시안", 같은 날 "닮은 순"→"추천 순")
// 서버 호출(./api)은 가짜로 바꾸고, 화면 동작만 본다.
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";

// jsdom에는 TextEncoder가 없어 react-router가 불러올 때 멈춘다. 불러오기 전에 채워 넣는다.
const { TextEncoder, TextDecoder } = require("util");
global.TextEncoder = TextEncoder;
global.TextDecoder = TextDecoder;
const { MemoryRouter } = require("react-router-dom");
const App = require("./App").default;
const api = require("./api");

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
  getModels: jest.fn(),
  searchPublicAnimals: jest.fn(),
  uploadUserImage: jest.fn(),
  classifyBreed: jest.fn(),
  getBreeds: jest.fn(),
}));

// 사진 고르기 칸은 가짜로 바꾼다(실제 칸은 jsdom이 못 여는 이미지 검사를 한다).
jest.mock("./components/ImageUpload", () => ({
  __esModule: true,
  default: function MockImageUpload({ onPrimarySelected }) {
    return (
      <button
        type="button"
        onClick={() =>
          onPrimarySelected(new File(["x"], "pet.jpg", { type: "image/jpeg" }), null)
        }
      >
        사진 고르기
      </button>
    );
  },
}));

const EMBEDDING = Array.from({ length: 1152 }, (_, i) => i / 1152);

const renderApp = () =>
  render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>,
  );

const typeChip = (label) => screen.getByRole("button", { name: new RegExp(`^${label}`) });
const searchButton = () => screen.getByRole("button", { name: "공공 DB에서 유기동물 찾기" });
const similarButton = () => screen.getByRole("button", { name: "추천 순" });
const recentButton = () => screen.getByRole("button", { name: "최근 발견 순" });
// 지금 화면에 보이는 카드의 이름(품종 칸에 행 이름을 넣어 둔다)
const cardNames = () =>
  Array.from(document.querySelectorAll(".public-results-grid .result-header h3")).map(
    (el) => el.textContent,
  );
const activePage = () => document.querySelector(".pagination-button.page-number.active");

const row = (name, happendt, similarity) => ({
  desertionno: `d-${name}`,
  kindnm: name,
  popfile1: "",
  similarity,
  sexcd: "M",
  age: "2020(년생)",
  weight: "3(Kg)",
  happendt,
});

// 서버 순서(추천 순, 품종 우선이 이미 반영된 순서라고 본다). 발견일은 일부러 뒤섞었다.
const serverRows = [
  row("가", "20261101", 0.95),
  row("나", "20261110", 0.9),
  row("다", undefined, 0.85), // 발견일 없음 → 최근 발견 순에서 맨 뒤
  row("라", "20261110", 0.8), // 나와 같은 날 → 나 다음
  row("마", "20250105", 0.75),
];

// 기타 축종은 품종 확인 없이 바로 검색할 수 있다.
const search = async () => {
  fireEvent.click(searchButton());
  await waitFor(() => expect(document.querySelector(".public-results-grid")).not.toBeNull());
};
const pickPhotoAndOther = async () => {
  renderApp();
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" }));
  await waitFor(() => expect(typeChip("기타")).not.toHaveAttribute("aria-disabled", "true"));
  fireEvent.click(typeChip("기타"));
  await waitFor(() => expect(searchButton()).not.toBeDisabled());
};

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
  URL.createObjectURL = jest.fn(() => "blob:test-preview");
  URL.revokeObjectURL = jest.fn();
  // 페이지를 바꾸면 결과 칸으로 스크롤한다. jsdom에는 scrollIntoView가 없다.
  Element.prototype.scrollIntoView = jest.fn();
  global.fetch = jest.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve({}) }));
  jest.spyOn(console, "log").mockImplementation(() => {});
  // 2026-11-15 한국 시각
  jest.spyOn(Date, "now").mockReturnValue(Date.UTC(2026, 10, 15, 3, 0, 0));
  api.getModels.mockResolvedValue({ models: ["siglip2"], default: "siglip2" });
  api.uploadUserImage.mockResolvedValue({
    user_image_id: "11111111-1111-4111-8111-111111111111",
    embedding: EMBEDDING,
    is_duplicate: false,
    ai_predicted_animal_type: "dog",
    animal_type_candidates: ["dog", "cat", "other"],
  });
  api.searchPublicAnimals.mockResolvedValue({ results: serverRows });
  api.classifyBreed.mockResolvedValue({ breed_recommendations: [] });
  api.getBreeds.mockResolvedValue({ breeds: [] });
});

afterEach(() => {
  jest.restoreAllMocks();
});

test("정렬 고르기는 제목과 카드 사이에 있고, 처음엔 추천 순(서버 순서 그대로)", async () => {
  await pickPhotoAndOther();
  await search();

  const group = screen.getByRole("group", { name: "정렬" });
  const heading = screen.getByRole("heading", { name: "검색 결과 (5개)" });
  const grid = document.querySelector(".public-results-grid");
  // 문서 순서: 제목 → 정렬 → 카드
  expect(heading.compareDocumentPosition(group) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(group.compareDocumentPosition(grid) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual([
    "추천 순",
    "최근 발견 순",
  ]);
  expect(screen.queryByRole("button", { name: "닮은 순" })).not.toBeInTheDocument();
  expect(similarButton()).toHaveAttribute("aria-pressed", "true");
  expect(recentButton()).toHaveAttribute("aria-pressed", "false");
  expect(cardNames()).toEqual(["가", "나", "다", "라", "마"]);
});

// "추천 순" 설명(title): 품종 우선이 적용됐는지(query_info.breed_priority_applied)에 따라 다르다.
test("추천 순 설명: query_info가 없거나 품종 우선이 없으면 닮은 순서", async () => {
  await pickPhotoAndOther();
  await search();
  expect(similarButton()).toHaveAttribute("title", "닮은 순서");
  expect(similarButton()).toHaveAccessibleDescription("닮은 순서");
  expect(recentButton()).not.toHaveAttribute("title");
});

test("추천 순 설명: breed_priority_applied가 false면 닮은 순서", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: serverRows,
    query_info: { results_count: 5, returned_count: 5, results_truncated: false, breed_priority_applied: false },
  });
  await pickPhotoAndOther();
  await search();
  expect(similarButton()).toHaveAttribute("title", "닮은 순서");
});

test("추천 순 설명: 품종 우선이 적용되면 고른 품종 먼저·최근 발견을 앞에", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: serverRows,
    query_info: { results_count: 5, returned_count: 5, results_truncated: false, breed_priority_applied: true },
  });
  await pickPhotoAndOther();
  await search();
  expect(similarButton()).toHaveAttribute(
    "title",
    "고른 품종을 먼저, 품종마다 닮은 동물 중 최근 발견을 앞에",
  );
  // 버튼 이름은 그대로 "추천 순"(설명은 이름이 아니라 설명으로 읽힌다)
  expect(similarButton()).toHaveAccessibleDescription(
    "고른 품종을 먼저, 품종마다 닮은 동물 중 최근 발견을 앞에",
  );
  expect(recentButton()).not.toHaveAttribute("title");
});

test("recommendedSortTitle", () => {
  const { recommendedSortTitle } = require("./App");
  expect(recommendedSortTitle(true)).toBe("고른 품종을 먼저, 품종마다 닮은 동물 중 최근 발견을 앞에");
  expect(recommendedSortTitle(false)).toBe("닮은 순서");
  expect(recommendedSortTitle(undefined)).toBe("닮은 순서");
});

test("최근 발견 순을 누르면 받은 목록을 발견일 순서로 늘어놓고, 서버는 다시 부르지 않는다", async () => {
  await pickPhotoAndOther();
  await search();
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1);

  fireEvent.click(recentButton());
  expect(recentButton()).toHaveAttribute("aria-pressed", "true");
  expect(similarButton()).toHaveAttribute("aria-pressed", "false");
  // 같은 날(나·라)은 서버 순서, 발견일 없는 다는 맨 뒤
  expect(cardNames()).toEqual(["나", "라", "가", "마", "다"]);
  // 카드의 발견일 표시도 함께 바뀐다(올해는 월.일, 다른 해는 연도까지)
  const firstCard = document.querySelector(".public-results-grid .public-result-item");
  expect(within(firstCard).getByText("11.10 발견")).toBeInTheDocument();
  expect(screen.getByText("2025.01.05 발견")).toBeInTheDocument();
  // 제목은 그대로
  expect(screen.getByRole("heading", { name: "검색 결과 (5개)" })).toBeInTheDocument();

  fireEvent.click(similarButton());
  expect(cardNames()).toEqual(["가", "나", "다", "라", "마"]);
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1);
});

test("정렬을 바꾸면 1페이지로 돌아간다", async () => {
  // 25개 → 2페이지. 뒤쪽 행일수록 발견일이 최근이다.
  const many = Array.from({ length: 25 }, (_, i) =>
    row(`r${i}`, `202610${String(i + 1).padStart(2, "0")}`, 0.9 - i / 100),
  );
  api.searchPublicAnimals.mockResolvedValue({ results: many });
  await pickPhotoAndOther();
  await search();

  fireEvent.click(screen.getByRole("button", { name: "2" }));
  expect(activePage()).toHaveTextContent("2");
  expect(cardNames()).toEqual(["r20", "r21", "r22", "r23", "r24"]);

  fireEvent.click(recentButton());
  expect(activePage()).toHaveTextContent("1");
  expect(cardNames()).toHaveLength(20);
  expect(cardNames().slice(0, 3)).toEqual(["r24", "r23", "r22"]);

  // 이미 고른 쪽을 다시 누르면 아무것도 바뀌지 않는다(페이지도 그대로).
  fireEvent.click(screen.getByRole("button", { name: "2" }));
  fireEvent.click(recentButton());
  expect(activePage()).toHaveTextContent("2");
  expect(cardNames()).toEqual(["r4", "r3", "r2", "r1", "r0"]);
});

test("새로 검색하면 추천 순으로 돌아간다", async () => {
  await pickPhotoAndOther();
  await search();
  fireEvent.click(recentButton());
  expect(cardNames()[0]).toBe("나");

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(2));
  await waitFor(() => expect(similarButton()).toHaveAttribute("aria-pressed", "true"));
  expect(recentButton()).toHaveAttribute("aria-pressed", "false");
  expect(cardNames()).toEqual(["가", "나", "다", "라", "마"]);
});

test("결과가 지워졌다가(축종 변경) 다시 검색해도 추천 순부터", async () => {
  await pickPhotoAndOther();
  await search();
  fireEvent.click(recentButton());

  // 축종을 바꾸면 이전 결과가 지워진다.
  fireEvent.click(typeChip("고양이"));
  await waitFor(() => expect(document.querySelector(".public-results-grid")).toBeNull());
  expect(screen.queryByRole("group", { name: "정렬" })).not.toBeInTheDocument();

  fireEvent.click(typeChip("기타"));
  await waitFor(() => expect(searchButton()).not.toBeDisabled());
  await search();
  expect(similarButton()).toHaveAttribute("aria-pressed", "true");
  expect(cardNames()).toEqual(["가", "나", "다", "라", "마"]);
});
