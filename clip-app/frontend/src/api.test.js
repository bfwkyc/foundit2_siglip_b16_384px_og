// 서버 호출 설정 시험: 응답이 없을 때 끝없이 기다리지 않도록 시간 제한이 걸려 있어야 한다.
// (사진을 고르면 바로 올리고, 그 응답이 올 때까지 축종 선택과 저장이 막히기 때문이다.)
jest.mock("axios", () => ({
  get: jest.fn(),
  post: jest.fn(),
}));

const axios = require("axios");
const api = require("./api");

// react-scripts의 jest는 시험마다 가짜 함수의 내용을 비우므로(resetMocks), 매번 다시 채운다.
beforeEach(() => {
  axios.get.mockResolvedValue({ data: {} });
  axios.post.mockResolvedValue({ data: {} });
});

test("사진 올리기에는 시간 제한이 있다", async () => {
  await api.uploadUserImage(new File(["x"], "pet.jpg", { type: "image/jpeg" }));
  const config = axios.post.mock.calls[0][2];
  expect(config.timeout).toBe(api.UPLOAD_TIMEOUT_MS);
  expect(api.UPLOAD_TIMEOUT_MS).toBeGreaterThan(0);
});

test("품종 후보와 품종 목록에는 시간 제한이 있다", async () => {
  await api.classifyBreed("11111111-1111-4111-8111-111111111111", "dog");
  expect(axios.post.mock.calls[0][2].timeout).toBe(api.BREED_API_TIMEOUT_MS);

  await api.getBreeds("dog");
  expect(axios.get.mock.calls[0][1].timeout).toBe(api.BREED_API_TIMEOUT_MS);
  expect(api.BREED_API_TIMEOUT_MS).toBeGreaterThan(0);
});

test("품종 우선순위 코드는 있을 때만 검색 요청에 실린다", async () => {
  const embedding = new Array(1152).fill(0.01);

  await api.searchPublicAnimals(embedding, "", 0.1, "개", ["DOG_SHIBA", "DOG_MIXED"]);
  expect(axios.post.mock.calls[0][1].breed_codes).toEqual(["DOG_SHIBA", "DOG_MIXED"]);
  expect(axios.post.mock.calls[0][1].animal_type).toBe("개");

  axios.post.mockClear();
  await api.searchPublicAnimals(embedding, "", 0.1, "개", []);
  expect("breed_codes" in axios.post.mock.calls[0][1]).toBe(false);

  axios.post.mockClear();
  await api.searchPublicAnimals(embedding, "", 0.1, "개");
  expect("breed_codes" in axios.post.mock.calls[0][1]).toBe(false);
});

// 마지막 쪽에서 더 불러오기(2026-11-17, 기획 8.2): offset은 양의 정수일 때만 싣는다(첫 요청 모양은 예전 그대로).
test("검색 offset은 양의 정수일 때만 요청에 실린다", async () => {
  const embedding = new Array(1152).fill(0.01);

  await api.searchPublicAnimals(embedding, "", 0.1, "개", ["DOG_SHIBA"], 1000);
  expect(axios.post.mock.calls[0][1].offset).toBe(1000);
  expect(axios.post.mock.calls[0][1].breed_codes).toEqual(["DOG_SHIBA"]);

  for (const offset of [undefined, null, 0, -1000, 1.5, "1000", true, NaN]) {
    axios.post.mockClear();
    await api.searchPublicAnimals(embedding, "", 0.1, "개", [], offset);
    expect("offset" in axios.post.mock.calls[0][1]).toBe(false);
  }
});

// 결과 기억(2026-11-18): page_token은 비어 있지 않은 문자열일 때만 싣는다.
test("검색 page_token은 비어 있지 않은 문자열일 때만 요청에 실린다", async () => {
  const embedding = new Array(1152).fill(0.01);

  axios.post.mockClear();
  await api.searchPublicAnimals(embedding, "", 0.1, "개", [], 1000, "tok_abc");
  expect(axios.post.mock.calls[0][1].page_token).toBe("tok_abc");
  expect(axios.post.mock.calls[0][1].offset).toBe(1000);

  for (const token of [undefined, null, "", 123, ["tok"], true]) {
    axios.post.mockClear();
    await api.searchPublicAnimals(embedding, "", 0.1, "개", [], 1000, token);
    expect("page_token" in axios.post.mock.calls[0][1]).toBe(false);
  }
});
