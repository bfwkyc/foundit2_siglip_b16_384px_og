// 공공 검색 결과 정렬 고르기 시험: 정렬 [추천 순 | 최근 발견 순] (2026-11-15 승인 시안 "새 시안", 같은 날 "닮은 순"→"추천 순")
// 서버 호출(./api)은 가짜로 바꾸고, 화면 동작만 본다.
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";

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

test("추천 순 설명: 품종 우선이 적용되면 고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: serverRows,
    query_info: { results_count: 5, returned_count: 5, results_truncated: false, breed_priority_applied: true },
  });
  await pickPhotoAndOther();
  await search();
  expect(similarButton()).toHaveAttribute(
    "title",
    "고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서",
  );
  // 버튼 이름은 그대로 "추천 순"(설명은 이름이 아니라 설명으로 읽힌다)
  expect(similarButton()).toHaveAccessibleDescription(
    "고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서",
  );
  expect(recentButton()).not.toHaveAttribute("title");
});

test("recommendedSortTitle", () => {
  const { recommendedSortTitle } = require("./App");
  expect(recommendedSortTitle(true)).toBe("고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서");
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

// ---- 마지막 쪽에서 더 불러오기(2026-11-17, 기획 8.2) ----
// 첫 묶음 40행(2쪽), 서버 전체 60행. 마지막 쪽(2쪽)으로 가면 offset 40으로 나머지를 부른다.
// 뒤 행일수록 발견일이 최근이다(최근 발견 순이 더 받은 행까지 포함하는지 보려고).
const chunkRows = (from, to) =>
  Array.from({ length: to - from }, (_, i) => {
    const n = from + i;
    const month = String(1 + Math.floor(n / 28)).padStart(2, "0");
    const day = String(1 + (n % 28)).padStart(2, "0");
    return row(`r${n}`, `2026${month}${day}`, 0.9 - n / 1000);
  });
const names = (rows) => rows.map((r) => r.kindnm);
const firstChunk = {
  results: chunkRows(0, 40),
  query_info: {
    results_count: 60,
    returned_count: 40,
    offset: 0,
    next_offset: 40,
    results_truncated: true,
    breed_priority_applied: false,
  },
};
const secondChunk = (rows = chunkRows(40, 60)) => ({
  results: rows,
  query_info: {
    results_count: 60,
    returned_count: rows.length,
    offset: 40,
    next_offset: null,
    results_truncated: false,
    breed_priority_applied: false,
  },
});
const deferred = () => {
  let resolve;
  const promise = new Promise((res) => {
    resolve = res;
  });
  return { promise, resolve };
};
const pageButton = (n) => screen.getByRole("button", { name: String(n) });
const LOADING_TEXT = "다음 결과를 불러오는 중…";
const LOAD_MORE_ERROR = "다음 결과를 불러오지 못했어요.";
const FIRST_HEADING =
  "검색 결과 60개 (닮은 순서로 앞 40개를 보여 드려요. 마지막 쪽에서 더 불러와요)";

test("마지막 쪽으로 가면 같은 검색 조건과 next_offset으로 다음 묶음을 불러와 뒤에 붙인다", async () => {
  const more = deferred();
  api.searchPublicAnimals.mockImplementation((...args) =>
    args[5] === 40 ? more.promise : Promise.resolve(firstChunk),
  );
  await pickPhotoAndOther();
  await search();
  expect(screen.getByRole("heading", { name: FIRST_HEADING })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "3" })).not.toBeInTheDocument();
  // 첫 요청은 offset 없이 인자 5개(예전 요청 모양 그대로)
  expect(api.searchPublicAnimals.mock.calls[0]).toEqual([EMBEDDING, "", 0.1, "기타", []]);

  // "다음"으로 2쪽(마지막 쪽)에 가면 쪽은 바로 옮기고 뒤에서 부른다.
  fireEvent.click(screen.getByRole("button", { name: "다음" }));
  expect(activePage()).toHaveTextContent("2");
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(2);
  expect(api.searchPublicAnimals.mock.calls[1]).toEqual([EMBEDDING, "", 0.1, "기타", [], 40, undefined]);
  expect(screen.getByRole("status")).toHaveTextContent(LOADING_TEXT);

  // 불러오는 동안 마지막 쪽을 다시 눌러도 또 보내지 않는다.
  fireEvent.click(pageButton(2));
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(2);

  await act(async () => {
    more.resolve(secondChunk());
  });
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();
  // 보던 쪽은 그대로, 쪽 수만 는다. 남은 행이 없으니 제목은 예전 글자.
  expect(activePage()).toHaveTextContent("2");
  expect(cardNames()).toEqual(names(chunkRows(20, 40)));
  expect(screen.getByRole("heading", { name: "검색 결과 (60개)" })).toBeInTheDocument();
  fireEvent.click(pageButton(3));
  expect(cardNames()).toEqual(names(chunkRows(40, 60)));
  // next_offset이 null이 되었으니 새 마지막 쪽에 와도 더 부르지 않는다.
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(2);
});

test("마지막 버튼으로 가도 불러오고, 최근 발견 순은 더 받은 행까지 다시 늘어놓는다", async () => {
  api.searchPublicAnimals.mockImplementation((...args) =>
    Promise.resolve(args[5] === 40 ? secondChunk() : firstChunk),
  );
  await pickPhotoAndOther();
  await search();
  fireEvent.click(screen.getByRole("button", { name: "마지막" }));
  await waitFor(() => expect(pageButton(3)).toBeInTheDocument());
  expect(api.searchPublicAnimals.mock.calls[1][5]).toBe(40);

  fireEvent.click(recentButton());
  expect(activePage()).toHaveTextContent("1");
  // 가장 최근 발견은 더 받은 묶음의 마지막 행(r59)
  expect(cardNames()[0]).toBe("r59");
  expect(cardNames()).toHaveLength(20);
});

test("next_offset이 null이면 마지막 쪽으로 가도 더 부르지 않는다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: chunkRows(0, 40),
    query_info: {
      results_count: 40,
      returned_count: 40,
      offset: 0,
      next_offset: null,
      results_truncated: false,
      breed_priority_applied: false,
    },
  });
  await pickPhotoAndOther();
  await search();
  expect(screen.getByRole("heading", { name: "검색 결과 (40개)" })).toBeInTheDocument();
  fireEvent.click(pageButton(2));
  fireEvent.click(screen.getByRole("button", { name: "처음" }));
  fireEvent.click(screen.getByRole("button", { name: "마지막" }));
  expect(activePage()).toHaveTextContent("2");
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();
});

test("마지막 쪽이 아닌 쪽으로 가면 더 부르지 않는다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: chunkRows(0, 60),
    query_info: {
      results_count: 100,
      returned_count: 60,
      offset: 0,
      next_offset: 60,
      results_truncated: true,
      breed_priority_applied: false,
    },
  });
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1);
  fireEvent.click(pageButton(3));
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(2);
  expect(api.searchPublicAnimals.mock.calls[1][5]).toBe(60);
  await waitFor(() => expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument());
});

test("이미 받은 공고번호는 버리고 붙인다", async () => {
  // 두 요청 사이에 순서가 밀려 r38·r39가 다시 왔다고 본다.
  api.searchPublicAnimals.mockImplementation((...args) =>
    Promise.resolve(args[5] === 40 ? secondChunk(chunkRows(38, 58)) : firstChunk),
  );
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));
  expect(await screen.findByRole("heading", { name: "검색 결과 (58개)" })).toBeInTheDocument();
  expect(cardNames()).toEqual(names(chunkRows(20, 40)));
  fireEvent.click(pageButton(3));
  expect(cardNames()).toEqual(names(chunkRows(40, 58)));
  expect(screen.queryByRole("button", { name: "4" })).not.toBeInTheDocument();
});

test("appendNewPublicRows: 이미 있는 공고번호와 같은 묶음 안의 중복을 버린다", () => {
  const { appendNewPublicRows } = require("./App");
  const a = { desertionno: "1" };
  const b = { desertionno: "2" };
  const noId = { kindnm: "번호 없음" };
  const current = [a, b];
  expect(
    appendNewPublicRows(current, [
      { desertionno: "2" },
      { desertionno: "3" },
      { desertionno: "3" },
      noId,
    ]),
  ).toEqual([a, b, { desertionno: "3" }, noId]);
  // 새로 붙일 행이 없으면 같은 배열을 돌려준다.
  expect(appendNewPublicRows(current, [{ desertionno: "1" }])).toBe(current);
  expect(appendNewPublicRows(null, [a])).toEqual([a]);
});

test("더 불러오는 중에 새로 검색하면 늦게 온 응답은 버린다", async () => {
  const more = deferred();
  api.searchPublicAnimals.mockImplementation((...args) =>
    args[5] === 40 ? more.promise : Promise.resolve(firstChunk),
  );
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));
  expect(screen.getByText(LOADING_TEXT)).toBeInTheDocument();

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(3));
  await waitFor(() => expect(activePage()).toHaveTextContent("1"));
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();

  await act(async () => {
    more.resolve(secondChunk());
  });
  // 새 검색 결과(40행, 2쪽)만 있다.
  expect(screen.getByRole("heading", { name: FIRST_HEADING })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "3" })).not.toBeInTheDocument();
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();

  // 새 검색에서도 마지막 쪽에 가면 다시 부른다(버린 요청이 길을 막지 않는다).
  api.searchPublicAnimals.mockImplementation((...args) =>
    Promise.resolve(args[5] === 40 ? secondChunk() : firstChunk),
  );
  fireEvent.click(pageButton(2));
  await waitFor(() => expect(pageButton(3)).toBeInTheDocument());
  expect(api.searchPublicAnimals).toHaveBeenCalledTimes(4);
});

test("더 불러오는 중에 결과가 지워지면(축종 변경) 늦게 온 응답은 버린다", async () => {
  const more = deferred();
  api.searchPublicAnimals.mockImplementation((...args) =>
    args[5] === 40 ? more.promise : Promise.resolve(firstChunk),
  );
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));

  fireEvent.click(typeChip("고양이"));
  await waitFor(() => expect(document.querySelector(".public-results-grid")).toBeNull());
  await act(async () => {
    more.resolve(secondChunk());
  });
  expect(document.querySelector(".public-results-grid")).toBeNull();
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();
});

test("더 불러오기에 실패하면 받은 결과는 두고 오류와 다시 시도를 보이며, 다시 시도는 같은 offset으로 부른다", async () => {
  let moreCalls = 0;
  api.searchPublicAnimals.mockImplementation((...args) => {
    if (args[5] !== 40) return Promise.resolve(firstChunk);
    moreCalls += 1;
    return moreCalls === 1
      ? Promise.reject(new Error("timeout"))
      : Promise.resolve(secondChunk());
  });
  jest.spyOn(console, "error").mockImplementation(() => {});
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));

  expect(await screen.findByText(LOAD_MORE_ERROR)).toBeInTheDocument();
  expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument();
  expect(activePage()).toHaveTextContent("2");
  expect(cardNames()).toEqual(names(chunkRows(20, 40)));
  expect(screen.getByRole("heading", { name: FIRST_HEADING })).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
  await waitFor(() => expect(pageButton(3)).toBeInTheDocument());
  expect(api.searchPublicAnimals.mock.calls[2]).toEqual([EMBEDDING, "", 0.1, "기타", [], 40, undefined]);
  expect(screen.queryByText(LOAD_MORE_ERROR)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "다시 시도" })).not.toBeInTheDocument();
});

test("새로 검색하면 더 불러오기 오류가 지워진다", async () => {
  api.searchPublicAnimals.mockImplementation((...args) =>
    args[5] === 40
      ? Promise.reject(new Error("timeout"))
      : Promise.resolve(firstChunk),
  );
  jest.spyOn(console, "error").mockImplementation(() => {});
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));
  expect(await screen.findByText(LOAD_MORE_ERROR)).toBeInTheDocument();

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(3));
  await waitFor(() => expect(activePage()).toHaveTextContent("1"));
  expect(screen.queryByText(LOAD_MORE_ERROR)).not.toBeInTheDocument();
});

// 2026-11-17 독립 검토 뒤 더함: 마지막 쪽에 남은 행이 있으면 "다음 결과 더 불러오기" 버튼을 보인다.
const LOAD_MORE_BUTTON = "다음 결과 더 불러오기";

test("받은 묶음이 모두 중복이라 쪽이 늘지 않아도 마지막 쪽의 버튼으로 다음 묶음을 부른다", async () => {
  api.searchPublicAnimals.mockImplementation((...args) => {
    if (args[5] === 40) {
      // 모두 이미 받은 행이고, 서버에는 아직 남은 행이 있다.
      return Promise.resolve({
        results: chunkRows(20, 40),
        query_info: { ...firstChunk.query_info, offset: 40, next_offset: 60, returned_count: 20 },
      });
    }
    if (args[5] === 60) return Promise.resolve(secondChunk(chunkRows(40, 60)));
    return Promise.resolve(firstChunk);
  });
  await pickPhotoAndOther();
  await search();
  expect(screen.queryByRole("button", { name: LOAD_MORE_BUTTON })).not.toBeInTheDocument();
  fireEvent.click(pageButton(2));
  const button = await screen.findByRole("button", { name: LOAD_MORE_BUTTON });
  expect(screen.queryByRole("button", { name: "3" })).not.toBeInTheDocument();
  fireEvent.click(button);
  expect(api.searchPublicAnimals.mock.calls[2][5]).toBe(60);
  expect(await screen.findByRole("button", { name: "3" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: LOAD_MORE_BUTTON })).not.toBeInTheDocument();
});

test("쪽 번호가 하나뿐이라 숨겨져도 남은 행이 있으면 버튼으로 더 부른다", async () => {
  api.searchPublicAnimals.mockImplementation((...args) =>
    Promise.resolve(
      args[5] === 10
        ? secondChunk(chunkRows(10, 30))
        : {
            results: chunkRows(0, 10),
            query_info: { ...firstChunk.query_info, results_count: 30, returned_count: 10, next_offset: 10 },
          },
    ),
  );
  await pickPhotoAndOther();
  await search();
  expect(screen.queryByRole("button", { name: "다음" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: LOAD_MORE_BUTTON }));
  expect(api.searchPublicAnimals.mock.calls[1][5]).toBe(10);
  expect(await screen.findByRole("button", { name: "2" })).toBeInTheDocument();
});

test("마지막 쪽이 아니거나 남은 행이 없으면 더 불러오기 버튼이 없다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: chunkRows(0, 40),
    query_info: { ...firstChunk.query_info, results_count: 40, next_offset: null, results_truncated: false },
  });
  await pickPhotoAndOther();
  await search();
  expect(screen.queryByRole("button", { name: LOAD_MORE_BUTTON })).not.toBeInTheDocument();
  fireEvent.click(pageButton(2));
  expect(screen.queryByRole("button", { name: LOAD_MORE_BUTTON })).not.toBeInTheDocument();
  // 상태 칸은 늘 있고 글만 비어 있다(화면 읽기 프로그램용).
  expect(screen.getByRole("status")).toHaveTextContent("");
});

// 결과 기억(2026-11-18): 더 불러오기와 "다시 시도"는 직전 응답의 page_token을 함께 보낸다.
test("더 불러오기는 직전 응답의 page_token을 보내고, 다시 시도도 같은 page_token을 쓴다", async () => {
  const withToken = { ...firstChunk, query_info: { ...firstChunk.query_info, page_token: "tok_first" } };
  let fail = true;
  api.searchPublicAnimals.mockImplementation((...args) => {
    if (args[5] === 40) {
      if (fail) {
        fail = false;
        return Promise.reject(new Error("timeout"));
      }
      return Promise.resolve(secondChunk());
    }
    return Promise.resolve(withToken);
  });
  await pickPhotoAndOther();
  await search();
  fireEvent.click(pageButton(2));
  expect(api.searchPublicAnimals.mock.calls[1][5]).toBe(40);
  expect(api.searchPublicAnimals.mock.calls[1][6]).toBe("tok_first");
  fireEvent.click(await screen.findByRole("button", { name: "다시 시도" }));
  expect(api.searchPublicAnimals.mock.calls[2][5]).toBe(40);
  expect(api.searchPublicAnimals.mock.calls[2][6]).toBe("tok_first");
  expect(await screen.findByRole("button", { name: "3" })).toBeInTheDocument();
});
