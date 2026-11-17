// 공공 검색 결과의 발견일(happendt, 공공 API 원문 'YYYYMMDD')을 다루는 순수 모듈.
// - 카드 사진 왼쪽 위 발견일 표시 글자
// - "최근 발견 순" 정렬
// 올해인지는 한국 날짜로 판단한다. 한국 시간은 일광 절약 시간이 없어 UTC+9로 고정 계산한다
// (사용자 PC 시간대와 무관. publicStatus.js의 formatKstDate와 같은 방식).
// (2026-11-15 사용자 승인 시안 "새 시안": 발견일 표시 + 정렬 [닮은 순 | 최근 발견 순]. 첫 버튼은 같은 날 "추천 순"으로 바뀜)

const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

const pad2 = (n) => String(n).padStart(2, "0");

/**
 * happendt 값을 {year, month, day}로 읽는다. 읽을 수 없거나 없는 날짜(예: 2월 30일)면 null.
 * 'YYYYMMDD'를 받고, 혹시 'YYYY-MM-DD'·'YYYY.MM.DD'로 와도 읽는다.
 * @param {string|null|undefined} value
 * @returns {{year: number, month: number, day: number} | null}
 */
export const parseHappenDt = (value) => {
  if (typeof value !== "string") return null;
  const match = /^(\d{4})[-.]?(\d{2})[-.]?(\d{2})$/.exec(value.trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 1900 || month < 1 || month > 12 || day < 1) return null;
  // 그 달의 마지막 날보다 크면 없는 날짜다(윤년 포함).
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  if (day > lastDay) return null;
  return { year, month, day };
};

/**
 * 정렬용 숫자 YYYYMMDD. 읽을 수 없으면 null.
 * @param {string|null|undefined} value
 * @returns {number|null}
 */
export const happenDtSortKey = (value) => {
  const parsed = parseHappenDt(value);
  return parsed ? parsed.year * 10000 + parsed.month * 100 + parsed.day : null;
};

/**
 * 지금 시각의 한국 연도.
 * @param {Date|number} [now] - 시험용. 없으면 지금.
 * @returns {number}
 */
export const kstYear = (now = Date.now()) => {
  const ms = now instanceof Date ? now.getTime() : now;
  return new Date(ms + KST_OFFSET_MS).getUTCFullYear();
};

/**
 * 카드 사진 위 발견일 표시.
 * - 올해(한국 날짜 기준)면 "MM.DD 발견", 다른 해면 "YYYY.MM.DD 발견".
 * - 화면 읽기 프로그램용 글자는 "발견일 2026년 11월 8일".
 * - happendt가 없거나 읽을 수 없으면 null(표시하지 않는다).
 * @param {string|null|undefined} happendt
 * @param {Date|number} [now] - 시험용. 없으면 지금.
 * @returns {{text: string, label: string, isoDate: string} | null}
 */
export const formatFoundDateBadge = (happendt, now = Date.now()) => {
  const parsed = parseHappenDt(happendt);
  if (!parsed) return null;
  const { year, month, day } = parsed;
  const monthDay = `${pad2(month)}.${pad2(day)}`;
  const text =
    year === kstYear(now) ? `${monthDay} 발견` : `${year}.${monthDay} 발견`;
  return {
    text,
    label: `발견일 ${year}년 ${month}월 ${day}일`,
    isoDate: `${year}-${pad2(month)}-${pad2(day)}`,
  };
};

// 공공 검색 결과 정렬 방식
export const PUBLIC_SORT_SIMILARITY = "similarity"; // 추천 순(옛 이름 "닮은 순", 값 이름은 그대로) = 서버가 보낸 순서 그대로
export const PUBLIC_SORT_FOUND_DATE = "found_date"; // 최근 발견 순

/**
 * 받은 목록을 발견일이 최근인 순서로 새 배열에 담아 돌려준다(받은 배열은 바꾸지 않는다).
 * 발견일이 같으면 받은 순서(서버가 보낸 추천 순)를 지킨다. 발견일이 없거나 읽을 수 없는 행은 맨 뒤에 받은 순서대로 둔다.
 * @param {Array<Object>} rows
 * @returns {Array<Object>}
 */
export const sortByFoundDateDesc = (rows) => {
  if (!Array.isArray(rows)) return [];
  return rows
    .map((row, index) => ({
      row,
      index,
      key: happenDtSortKey(row ? row.happendt : null),
    }))
    .sort((a, b) => {
      if (a.key === null && b.key === null) return a.index - b.index;
      if (a.key === null) return 1;
      if (b.key === null) return -1;
      if (a.key !== b.key) return b.key - a.key;
      return a.index - b.index;
    })
    .map(({ row }) => row);
};

/**
 * 고른 정렬 방식대로 공공 검색 결과를 돌려준다.
 * 추천 순(기본)은 서버가 보낸 순서(고른 품종 우선 포함)를 그대로 쓰므로 받은 배열을 그대로 돌려준다.
 * @param {Array<Object>|null} rows
 * @param {string} sortOrder - PUBLIC_SORT_SIMILARITY 또는 PUBLIC_SORT_FOUND_DATE
 * @returns {Array<Object>|null}
 */
export const orderPublicResults = (rows, sortOrder) => {
  if (!Array.isArray(rows)) return rows;
  return sortOrder === PUBLIC_SORT_FOUND_DATE ? sortByFoundDateDesc(rows) : rows;
};
