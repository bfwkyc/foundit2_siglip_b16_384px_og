// 4단계 화면 시험: 사진 → 축종 확인 → 품종 고르기 → 검색·저장.
// 서버 호출(./api)은 가짜로 바꾸고, 화면 동작만 본다.
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";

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
  default: function MockImageUpload({ onPrimarySelected, onPrimaryDelete }) {
    return (
      <div>
        <button
          type="button"
          onClick={() =>
            onPrimarySelected(
              new File(["x"], "pet.jpg", { type: "image/jpeg" }),
              null,
            )
          }
        >
          사진 고르기
        </button>
        <button type="button" onClick={onPrimaryDelete}>
          사진 지우기
        </button>
      </div>
    );
  },
}));

const EMBEDDING = Array.from({ length: 1152 }, (_, i) => i / 1152);

const dogCandidates = {
  user_image_id: "11111111-1111-4111-8111-111111111111",
  animal_type: "dog",
  status: "predicted",
  breed_recommendations: [
    { rank: 1, breed_code: "DOG_MIXED", breed_group_code: "DOG_MIXED", name_ko: "믹스견", status: "predicted" },
    { rank: 2, breed_code: "DOG_JINDO", breed_group_code: "DOG_JINDO", name_ko: "진도견", status: "predicted" },
    { rank: 3, breed_code: "DOG_SHIBA", breed_group_code: "DOG_SHIBA", name_ko: "시바", status: "predicted" },
  ],
};
const catCandidates = {
  user_image_id: "11111111-1111-4111-8111-111111111111",
  animal_type: "cat",
  status: "predicted",
  breed_recommendations: [
    { rank: 1, breed_code: "CAT_KOREAN_DSH", breed_group_code: "CAT_KOREAN_DSH", name_ko: "한국 고양이", status: "predicted" },
    { rank: 2, breed_code: "CAT_MIXED", breed_group_code: "CAT_MIXED", name_ko: "믹스묘", status: "predicted" },
    { rank: 3, breed_code: "CAT_RUSSIAN_BLUE", breed_group_code: "CAT_RUSSIAN_BLUE", name_ko: "러시안 블루", status: "predicted" },
  ],
};
const dogBreeds = {
  animal_type: "dog",
  breeds: [
    { breed_code: "DOG_JINDO", name_ko: "진도견", breed_group_code: "DOG_JINDO" },
    { breed_code: "DOG_MALTESE", name_ko: "말티즈", breed_group_code: "DOG_MALTESE" },
    { breed_code: "DOG_MIXED", name_ko: "믹스견", breed_group_code: "DOG_MIXED" },
    { breed_code: "DOG_SHIBA", name_ko: "시바", breed_group_code: "DOG_SHIBA" },
  ],
};
const catBreeds = {
  animal_type: "cat",
  breeds: [
    { breed_code: "CAT_KOREAN_DSH", name_ko: "한국 고양이", breed_group_code: "CAT_KOREAN_DSH" },
    { breed_code: "CAT_MIXED", name_ko: "믹스묘", breed_group_code: "CAT_MIXED" },
  ],
};

const uploadResponse = (overrides = {}) => ({
  user_image_id: "11111111-1111-4111-8111-111111111111",
  embedding: EMBEDDING,
  is_duplicate: false,
  ai_predicted_animal_type: "dog",
  animal_type_candidates: ["dog", "cat", "other"],
  ...overrides,
});

const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
};

const renderApp = () =>
  render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>,
  );

const typeChip = (label) => screen.getByRole("button", { name: new RegExp(`^${label}`) });
const pickPhoto = async () => {
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" }));
  // 분석이 끝나면 축종 칩이 눌리게 된다.
  await waitFor(() => expect(typeChip("개")).not.toHaveAttribute("aria-disabled", "true"));
};
// 등록 카드에 보이는 "축종·품종" 줄
const cardSummary = () => document.querySelector(".animal-type-breed-summary");
const searchButton = () => screen.getByRole("button", { name: "공공 DB에서 유기동물 찾기" });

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
  // jsdom에는 미리보기 주소를 만드는 함수가 없다.
  URL.createObjectURL = jest.fn(() => "blob:test-preview");
  URL.revokeObjectURL = jest.fn();
  global.fetch = jest.fn(() =>
    Promise.resolve({ ok: true, json: () => Promise.resolve({}) }),
  );
  api.getModels.mockResolvedValue({ models: ["siglip2"], default: "siglip2" });
  api.uploadUserImage.mockResolvedValue(uploadResponse());
  api.searchPublicAnimals.mockResolvedValue({ results: [] });
  api.classifyBreed.mockImplementation((_id, animalType) =>
    Promise.resolve(animalType === "cat" ? catCandidates : dogCandidates),
  );
  api.getBreeds.mockImplementation((animalType) =>
    Promise.resolve(animalType === "cat" ? catBreeds : dogBreeds),
  );
});

test("사진을 올리기 전에는 축종 칩과 검색 버튼이 막혀 있다", async () => {
  renderApp();
  expect(await screen.findByText("먼저 위 등록 카드에서 사진을 올려 주세요.")).toBeInTheDocument();
  expect(typeChip("개")).toHaveAttribute("aria-disabled", "true");
  expect(searchButton()).toBeDisabled();
  expect(api.uploadUserImage).not.toHaveBeenCalled();
});

test("사진을 고르면 바로 올리고, AI 추천 축종을 표시하되 확인 전에는 검색을 막는다", async () => {
  renderApp();
  await pickPhoto();

  expect(api.uploadUserImage).toHaveBeenCalledTimes(1);
  expect(screen.getByText("AI 추천")).toBeInTheDocument();
  expect(screen.getByText(/AI가 보기엔 '개'일 가능성이 높아요/)).toBeInTheDocument();
  expect(screen.getByText("축종을 먼저 확인해 주세요.")).toBeInTheDocument();
  expect(searchButton()).toBeDisabled();
  expect(api.classifyBreed).not.toHaveBeenCalled();
});

test("축종을 확인하면 품종 후보 3개와 전체 목록을 받아 온다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));

  expect(await screen.findByRole("button", { name: /믹스견/ })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /진도견/ })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /시바/ })).toBeInTheDocument();
  expect(api.classifyBreed).toHaveBeenCalledWith("11111111-1111-4111-8111-111111111111", "dog");
  expect(api.getBreeds).toHaveBeenCalledWith("dog");
  await waitFor(() => expect(screen.getByLabelText("다른 품종을 직접 고르기")).not.toBeDisabled());
  expect(searchButton()).not.toBeDisabled();
});

test("후보를 누르면 선택되고, 직접 고르면 후보 선택이 풀린다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  const mixed = await screen.findByRole("button", { name: /믹스견/ });

  fireEvent.click(mixed);
  expect(mixed).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText("개 · 믹스견")).toBeInTheDocument(); // 등록 카드 표시

  const manual = screen.getByLabelText("다른 품종을 직접 고르기");
  await waitFor(() => expect(manual).not.toBeDisabled());
  fireEvent.change(manual, { target: { value: "DOG_MALTESE" } });
  expect(mixed).toHaveAttribute("aria-pressed", "false");
  expect(manual.value).toBe("DOG_MALTESE");
  expect(screen.getByText("개 · 말티즈")).toBeInTheDocument();

  // 후보를 다시 누르면 직접 고른 값은 후보로 바뀐다.
  fireEvent.click(mixed);
  expect(mixed).toHaveAttribute("aria-pressed", "true");
  expect(manual.value).toBe("");

  // 같은 후보를 한 번 더 누르면 해제된다.
  fireEvent.click(mixed);
  expect(mixed).toHaveAttribute("aria-pressed", "false");
  expect(cardSummary()).toHaveTextContent(/^개$/);
});

test("축종을 바꾸면 이전 품종은 지워지고 새 후보를 받는다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(await screen.findByRole("button", { name: /믹스견/ }));

  fireEvent.click(typeChip("고양이"));
  expect(await screen.findByRole("button", { name: /한국 고양이/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /믹스견/ })).not.toBeInTheDocument();
  expect(api.classifyBreed).toHaveBeenLastCalledWith("11111111-1111-4111-8111-111111111111", "cat");
  expect(screen.getByRole("button", { name: /한국 고양이/ })).toHaveAttribute("aria-pressed", "false");
  expect(cardSummary()).toHaveTextContent(/^고양이$/);
  expect(screen.getByText(/AI 추천\(개\)과 다르게 선택하셨어요/)).toBeInTheDocument();
});

test("기타 축종은 품종 호출 없이 검색할 수 있다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("기타"));

  expect(screen.getByText("기타 축종은 품종 없이, 사진이 비슷한 순서로 찾아요.")).toBeInTheDocument();
  expect(api.classifyBreed).not.toHaveBeenCalled();
  expect(api.getBreeds).not.toHaveBeenCalled();
  expect(searchButton()).not.toBeDisabled();
});

test("축종을 다시 누르면 확인이 풀리고 검색이 다시 막힌다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });
  expect(searchButton()).not.toBeDisabled();

  fireEvent.click(typeChip("개"));
  expect(screen.getByText("축종을 먼저 확인해 주세요.")).toBeInTheDocument();
  expect(searchButton()).toBeDisabled();
  expect(screen.queryByRole("button", { name: /믹스견/ })).not.toBeInTheDocument();
});

test("검색은 확인한 축종의 이름(upkindnm)으로 한다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("고양이"));
  await screen.findByRole("button", { name: /한국 고양이/ });

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals).toHaveBeenCalledWith(EMBEDDING, "", 0.1, "고양이", []);
});

test("품종 추천이 실패해도 검색할 수 있고, 다시 시도로 후보를 받는다", async () => {
  api.classifyBreed.mockRejectedValueOnce(new Error("503"));
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));

  expect(await screen.findByText(/품종 추천을 불러오지 못했어요/)).toBeInTheDocument();
  expect(searchButton()).not.toBeDisabled();

  fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
  expect(await screen.findByRole("button", { name: /믹스견/ })).toBeInTheDocument();
  expect(api.classifyBreed).toHaveBeenCalledTimes(2);
});

test("늦게 도착한 이전 축종의 후보는 버린다", async () => {
  const slowDog = deferred();
  api.classifyBreed.mockImplementation((_id, animalType) =>
    animalType === "dog" ? slowDog.promise : Promise.resolve(catCandidates),
  );
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(typeChip("고양이"));
  expect(await screen.findByRole("button", { name: /한국 고양이/ })).toBeInTheDocument();

  await act(async () => {
    slowDog.resolve(dogCandidates);
  });
  expect(screen.queryByRole("button", { name: /믹스견/ })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /한국 고양이/ })).toBeInTheDocument();
});

test("사진을 지우면 확인한 축종·품종도 지워진다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(await screen.findByRole("button", { name: /믹스견/ }));

  fireEvent.click(screen.getByRole("button", { name: "사진 지우기" }));
  await waitFor(() => expect(typeChip("개")).toHaveAttribute("aria-disabled", "true"));
  expect(screen.queryByRole("button", { name: /믹스견/ })).not.toBeInTheDocument();
  expect(screen.getByText("먼저 위 등록 카드에서 사진을 올려 주세요.")).toBeInTheDocument();
  expect(searchButton()).toBeDisabled();
});

test("사진을 분석하지 못하면 안내와 다시 시도가 나온다", async () => {
  api.uploadUserImage.mockRejectedValueOnce(new Error("network"));
  renderApp();
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" }));

  expect(await screen.findByText(/사진을 분석하지 못했어요/)).toBeInTheDocument();
  expect(typeChip("개")).toHaveAttribute("aria-disabled", "true");

  fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
  await waitFor(() => expect(typeChip("개")).not.toHaveAttribute("aria-disabled", "true"));
  expect(api.uploadUserImage).toHaveBeenCalledTimes(2);
});

test("AI가 축종을 추천하지 못해도 직접 확인할 수 있다", async () => {
  api.uploadUserImage.mockResolvedValue(
    uploadResponse({ ai_predicted_animal_type: null, animal_type_candidates: [] }),
  );
  renderApp();
  await pickPhoto();

  expect(screen.queryByText("AI 추천")).not.toBeInTheDocument();
  expect(screen.getByText(/AI가 축종을 추천하지 못했어요/)).toBeInTheDocument();
  fireEvent.click(typeChip("개"));
  expect(await screen.findByRole("button", { name: /믹스견/ })).toBeInTheDocument();
});

test("저장하면 확인한 축종·품종이 함께 가고, 사진은 다시 올리지 않는다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(await screen.findByRole("button", { name: /믹스견/ }));

  fireEvent.click(screen.getByRole("button", { name: "저장" }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalled());

  const saveCall = global.fetch.mock.calls.find(([url]) => String(url).includes("/api/save_animal_metadata"));
  expect(saveCall).toBeDefined();
  const payload = JSON.parse(saveCall[1].body);
  expect(payload).toMatchObject({
    user_image_id: "11111111-1111-4111-8111-111111111111",
    upkindnm: "개",
    upkindcd: "417000",
    kindnm: "믹스견",
    user_confirmed_breed_code: "DOG_MIXED",
  });
  expect(api.uploadUserImage).toHaveBeenCalledTimes(1);
});

test("축종·품종을 확인하지 않고 저장하면 빈 값으로 간다", async () => {
  renderApp();
  await pickPhoto();

  fireEvent.click(screen.getByRole("button", { name: "저장" }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalled());

  const saveCall = global.fetch.mock.calls.find(([url]) => String(url).includes("/api/save_animal_metadata"));
  const payload = JSON.parse(saveCall[1].body);
  expect(payload.upkindnm).toBe("");
  expect(payload.upkindcd).toBe("");
  expect(payload.kindnm).toBe("");
  expect(payload.user_confirmed_breed_code).toBeNull();
});

test("사진 분석 중에 저장하면 기다려 달라고 안내하고 보내지 않는다", async () => {
  const slowUpload = deferred();
  api.uploadUserImage.mockReturnValue(slowUpload.promise);
  renderApp();
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" }));

  fireEvent.click(screen.getByRole("button", { name: "저장" }));
  expect(await screen.findByText(/사진을 분석하는 중입니다. 잠시 후 다시 저장해 주세요/)).toBeInTheDocument();
  expect(global.fetch.mock.calls.some(([url]) => String(url).includes("/api/save_animal_metadata"))).toBe(false);

  await act(async () => {
    slowUpload.resolve(uploadResponse());
  });
});

// ---- 독립 검토(2026-11-07) 지적을 고정하는 시험 ----

test("이미 등록된 사진을 고르면 기존 정보를 쓴다는 안내가 보인다", async () => {
  api.uploadUserImage.mockResolvedValue(uploadResponse({ is_duplicate: true }));
  renderApp();
  await pickPhoto();

  expect(
    await screen.findByText("이미지가 이미 등록되어 있습니다. 기존 이미지 정보를 사용합니다."),
  ).toBeInTheDocument();
});

test("축종을 바꾸면 이전 검색 결과와 안내가 지워진다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });

  fireEvent.click(searchButton());
  expect(await screen.findByText("검색 결과가 없습니다.")).toBeInTheDocument();

  fireEvent.click(typeChip("고양이"));
  await waitFor(() => expect(screen.queryByText("검색 결과가 없습니다.")).not.toBeInTheDocument());
});

test("사진을 바꾸면 이전 검색 결과가 지워진다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });
  fireEvent.click(searchButton());
  expect(await screen.findByText("검색 결과가 없습니다.")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "사진 지우기" }));
  await waitFor(() => expect(screen.queryByText("검색 결과가 없습니다.")).not.toBeInTheDocument());
});

test("분석이 끝나면 '분석하는 중' 저장 안내가 사라진다", async () => {
  const slowUpload = deferred();
  api.uploadUserImage.mockReturnValue(slowUpload.promise);
  renderApp();
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" }));
  fireEvent.click(screen.getByRole("button", { name: "저장" }));
  expect(await screen.findByText(/사진을 분석하는 중입니다. 잠시 후 다시 저장해 주세요/)).toBeInTheDocument();

  await act(async () => {
    slowUpload.resolve(uploadResponse());
  });
  await waitFor(() =>
    expect(screen.queryByText(/사진을 분석하는 중입니다. 잠시 후 다시 저장해 주세요/)).not.toBeInTheDocument(),
  );
});

test("분석 중에 사진을 바꾸면 먼저 보낸 사진의 응답은 버리고 나중 사진의 것을 쓴다", async () => {
  const first = deferred();
  const second = deferred();
  api.uploadUserImage.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
  renderApp();

  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" })); // 첫 사진(응답 대기)
  fireEvent.click(screen.getByRole("button", { name: "사진 고르기" })); // 사진을 바꿈(응답 대기)

  // 나중 사진의 응답이 먼저 온다. 고양이로 추천.
  await act(async () => {
    second.resolve(uploadResponse({ user_image_id: "22222222-2222-4222-8222-222222222222", ai_predicted_animal_type: "cat" }));
  });
  await waitFor(() => expect(typeChip("고양이")).not.toHaveAttribute("aria-disabled", "true"));
  expect(screen.getByText(/AI가 보기엔 '고양이'일 가능성이 높아요/)).toBeInTheDocument();

  // 먼저 보낸 사진의 응답이 뒤늦게 와도 화면은 그대로여야 한다.
  await act(async () => {
    first.resolve(uploadResponse({ user_image_id: "11111111-1111-4111-8111-111111111111", ai_predicted_animal_type: "dog" }));
  });
  expect(screen.getByText(/AI가 보기엔 '고양이'일 가능성이 높아요/)).toBeInTheDocument();
  fireEvent.click(typeChip("고양이"));
  await waitFor(() =>
    expect(api.classifyBreed).toHaveBeenCalledWith("22222222-2222-4222-8222-222222222222", "cat"),
  );
});

// ---- 5단계: 공공 검색 품종 우선순위 ----

test("품종을 고르면 검색에 [고른 품종, 나머지 AI 후보(순위순)]를 보낸다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(await screen.findByRole("button", { name: /시바/ })); // 후보 3번을 고른다

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals).toHaveBeenCalledWith(EMBEDDING, "", 0.1, "개", [
    "DOG_SHIBA",
    "DOG_MIXED",
    "DOG_JINDO",
  ]);
});

test("후보에 없는 품종을 직접 고르면 그 품종이 맨 앞이고 AI 후보가 뒤따른다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });
  const manual = screen.getByLabelText("다른 품종을 직접 고르기");
  await waitFor(() => expect(manual).not.toBeDisabled());
  fireEvent.change(manual, { target: { value: "DOG_MALTESE" } });

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals.mock.calls[0][4]).toEqual([
    "DOG_MALTESE",
    "DOG_MIXED",
    "DOG_JINDO",
    "DOG_SHIBA",
  ]);
});

test("품종을 고르지 않으면 빈 목록을 넘긴다(축종 전체를 사진 유사도순으로)", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals.mock.calls[0][4]).toEqual([]);
});

test("기타 축종은 품종 우선순위 없이 검색한다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("기타"));

  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals).toHaveBeenCalledWith(EMBEDDING, "", 0.1, "기타", []);
});

test("고른 품종은 검색 조건 줄에 보이고, 품종이 바뀌면 이전 검색 결과가 지워진다", async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  expect(await screen.findByText(/검색 조건 — 축종: 개 · 시\/도: 전체/)).toBeInTheDocument(); // 고르기 전

  fireEvent.click(await screen.findByRole("button", { name: /믹스견/ }));
  expect(screen.getByText(/검색 조건 — 축종: 개 · 품종: 믹스견 · 시\/도: 전체/)).toBeInTheDocument();

  fireEvent.click(searchButton());
  expect(await screen.findByText("검색 결과가 없습니다.")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /진도견/ })); // 다른 후보를 고름 → 순서가 달라지므로 이전 결과를 지움
  await waitFor(() => expect(screen.queryByText("검색 결과가 없습니다.")).not.toBeInTheDocument());
  expect(screen.getByText(/품종: 진도견/)).toBeInTheDocument();
});

// ---- 5단계 독립 검토(2026-11-07) 지적을 고정하는 시험 ----

test("품종 후보를 찾는 동안에는 검색이 막히고, 후보가 오면 열린다", async () => {
  const slowCandidates = deferred();
  api.classifyBreed.mockReturnValue(slowCandidates.promise);
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));

  expect(await screen.findByText("품종 후보를 찾는 중입니다…")).toBeInTheDocument();
  expect(searchButton()).toBeDisabled();

  await act(async () => {
    slowCandidates.resolve(dogCandidates);
  });
  await screen.findByRole("button", { name: /믹스견/ });
  expect(searchButton()).not.toBeDisabled();
  expect(screen.queryByText("품종 후보를 찾는 중입니다…")).not.toBeInTheDocument();
});

test("품종 추천이 실패하면 검색은 열리고, 고른 품종만 우선순위로 간다", async () => {
  api.classifyBreed.mockRejectedValue(new Error("boom"));
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByText(/품종 추천을 불러오지 못했어요/);
  const manual = screen.getByLabelText("다른 품종을 직접 고르기");
  await waitFor(() => expect(manual).not.toBeDisabled());
  fireEvent.change(manual, { target: { value: "DOG_MALTESE" } });

  expect(searchButton()).not.toBeDisabled();
  fireEvent.click(searchButton());
  await waitFor(() => expect(api.searchPublicAnimals).toHaveBeenCalledTimes(1));
  expect(api.searchPublicAnimals.mock.calls[0][4]).toEqual(["DOG_MALTESE"]);
});

test("검색 결과가 있을 때 품종을 바꾸면 그 결과가 지워진다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: [{ desertionno: "1001", kindnm: "[개] 믹스견", popfile1: "", similarity: 0.9, sexcd: "M", age: "2020(년생)", weight: "3(Kg)" }],
  });
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  fireEvent.click(await screen.findByRole("button", { name: /믹스견/ }));

  fireEvent.click(searchButton());
  expect(await screen.findByText(/검색 결과 \(1개\)/)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /진도견/ }));
  await waitFor(() => expect(screen.queryByText(/검색 결과 \(1개\)/)).not.toBeInTheDocument());
});

// 서버가 앞 1,000개만 보낼 때의 제목(2026-11-15, 기획 5절 (c)). 2026-11-17 문구 바꿈(기획 8.2: 묶음 전체 최근 발견 순, 마지막 쪽에서 더 불러오기)
const fakeRows = (count) =>
  Array.from({ length: count }, (_, i) => ({
    desertionno: `r${i}`,
    kindnm: "[개] 믹스견",
    popfile1: "",
    similarity: 0.9 - i / 10000,
    sexcd: "M",
    age: "2020(년생)",
    weight: "3(Kg)",
  }));

const searchAsDog = async () => {
  renderApp();
  await pickPhoto();
  fireEvent.click(typeChip("개"));
  await screen.findByRole("button", { name: /믹스견/ });
  await waitFor(() => expect(searchButton()).not.toBeDisabled());
  fireEvent.click(searchButton());
};

test("서버가 결과를 잘라 보내면 제목에 전체 개수, 받은 1,000개, 마지막 쪽에서 더 불러온다는 말이 나온다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: fakeRows(1000),
    query_info: { results_count: 4602, returned_count: 1000, results_truncated: true, breed_priority_applied: false },
  });
  await searchAsDog();
  expect(
    await screen.findByRole("heading", { name: "검색 결과 4,602개 (닮은 순서로 앞 1,000개를 보여 드려요. 마지막 쪽에서 더 불러와요)" }),
  ).toBeInTheDocument();
  expect(screen.queryByText(/검색 결과 \(1000개\)/)).not.toBeInTheDocument();
});

test("품종 우선이 적용되어 잘리면 제목에 추천 순(고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서) 설명이 나온다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: fakeRows(1000),
    query_info: { results_count: 4602, returned_count: 1000, results_truncated: true, breed_priority_applied: true },
  });
  await searchAsDog();
  expect(
    await screen.findByRole("heading", {
      name: "검색 결과 4,602개 (고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서로 앞 1,000개를 보여 드려요. 마지막 쪽에서 더 불러와요)",
    }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "추천 순" })).toHaveAttribute(
    "title",
    "고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서",
  );
});

test("잘리지 않았으면 제목은 예전 그대로다", async () => {
  api.searchPublicAnimals.mockResolvedValue({
    results: fakeRows(3),
    query_info: { results_count: 3, returned_count: 3, results_truncated: false, breed_priority_applied: false },
  });
  await searchAsDog();
  expect(await screen.findByRole("heading", { name: "검색 결과 (3개)" })).toBeInTheDocument();
  expect(screen.queryByText(/보여 드려요/)).not.toBeInTheDocument();
});

test("publicResultsHeading: 잘림·품종 우선순위·예전 응답", () => {
  const { publicResultsHeading } = require("./App");
  expect(publicResultsHeading(1000, { results_count: 4602, results_truncated: true })).toBe(
    "검색 결과 4,602개 (닮은 순서로 앞 1,000개를 보여 드려요. 마지막 쪽에서 더 불러와요)",
  );
  expect(
    publicResultsHeading(1000, { results_count: 1234567, results_truncated: true, breed_priority_applied: true }),
  ).toBe(
    "검색 결과 1,234,567개 (고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서로 앞 1,000개를 보여 드려요. 마지막 쪽에서 더 불러와요)",
  );
  // 품종 우선이 있어도 잘리지 않았으면 예전 글자
  expect(publicResultsHeading(20, { results_count: 20, results_truncated: false, breed_priority_applied: true })).toBe(
    "검색 결과 (20개)",
  );
  expect(publicResultsHeading(20, { results_count: 20, results_truncated: false })).toBe("검색 결과 (20개)");
  // query_info가 없거나(예전 서버) 값이 이상하면 받은 개수로 예전 글자
  expect(publicResultsHeading(5, null)).toBe("검색 결과 (5개)");
  expect(publicResultsHeading(5, { results_truncated: true })).toBe("검색 결과 (5개)");
  expect(publicResultsHeading(5, { results_count: "9", results_truncated: true })).toBe("검색 결과 (5개)");
  expect(publicResultsHeading(5, { results_count: 5, results_truncated: true })).toBe("검색 결과 (5개)");
});
