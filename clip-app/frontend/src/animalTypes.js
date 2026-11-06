// 축종 선택지. key는 서버의 animal_type(dog/cat/other),
// upkindnm·upkindcd는 공공 데이터와 저장 API가 쓰는 값이다(공공 검색 필터는 upkindnm으로 거른다).
export const ANIMAL_TYPE_OPTIONS = [
  { key: "dog", label: "개", upkindnm: "개", upkindcd: "417000" },
  { key: "cat", label: "고양이", upkindnm: "고양이", upkindcd: "422400" },
  { key: "other", label: "기타", upkindnm: "기타", upkindcd: "429900" },
];

export const findAnimalTypeOption = (key) =>
  ANIMAL_TYPE_OPTIONS.find((option) => option.key === key) || null;
