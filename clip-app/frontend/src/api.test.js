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
