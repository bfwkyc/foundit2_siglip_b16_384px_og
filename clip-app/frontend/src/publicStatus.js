// 공공 검색 결과의 상태 코드(public_status)를 화면 글자·색 이름으로 바꾸는 순수 모듈.
// 상태 판정(공고 끝남·오래된 행 등)은 백엔드 public_filters.public_status가 한국 날짜로 한다.
// 여기서는 판정하지 않고, 받은 코드를 글자로만 바꾼다.
// (기획: 참고 문서/261115_검색범위_상태표시_속도_기획.md 4.1~4.5, 시안 B)

// 코드 → 카드 글자와 색 이름(tone). tone은 CSS 클래스 public-status--<tone>으로 쓴다.
// other의 글자는 processstate 원문이라 표에 두지 않는다.
const STATUS_TABLE = {
  protecting: { label: "보호중", tone: "green" },
  protecting_notice_ended: { label: "보호중 · 공고 끝남", tone: "yellow" },
  stale: { label: "상태 확인 필요", tone: "gray" },
  adopted: { label: "입양됨", tone: "gray" },
  donated: { label: "기증됨", tone: "gray" },
  released: { label: "방사됨", tone: "gray" },
  returned: { label: "반환됨", tone: "gray" },
  died: { label: "자연사", tone: "muted" },
  euthanized: { label: "안락사", tone: "muted" },
  other: { label: null, tone: "gray" },
  unknown: { label: "상태 정보 없음", tone: "gray" },
};

export const PUBLIC_STATUS_CODES = Object.keys(STATUS_TABLE);

const UNKNOWN_LABEL = STATUS_TABLE.unknown.label;

const trimmedText = (value) =>
  typeof value === "string" ? value.trim() : "";

/**
 * 결과 행 하나의 상태 표시 정보를 돌려준다.
 * - public_status가 없거나(옛 백엔드) 모르는 코드면 null을 돌려준다. 이때 화면은 상태 글자를 보이지 않는다.
 * @param {Object} row - 검색 결과 행 (public_status, processstate를 읽는다)
 * @returns {{code: string, label: string, tone: string, className: string} | null}
 */
export const getPublicStatusDisplay = (row) => {
  if (!row || typeof row.public_status !== "string") return null;
  const code = row.public_status.trim();
  if (!Object.prototype.hasOwnProperty.call(STATUS_TABLE, code)) return null;

  const { tone } = STATUS_TABLE[code];
  let { label } = STATUS_TABLE[code];
  if (code === "other") {
    // 원문 그대로. 백엔드는 빈 값을 unknown으로 보내지만, 혹시 비어 오면 "상태 정보 없음"으로 보인다.
    label = trimmedText(row.processstate) || UNKNOWN_LABEL;
  }

  return {
    code,
    label,
    tone,
    className: `public-status public-status--${tone}`,
  };
};

/**
 * ISO 시각 글자를 한국 날짜 "YYYY-MM-DD"로 바꾼다. 읽을 수 없으면 null.
 * 한국 시간은 일광 절약 시간이 없어 UTC+9로 고정 계산한다(사용자 PC 시간대와 무관).
 * 시간대 표시가 없는 값은 UTC로 본다(DB의 timestamptz는 늘 +00:00을 붙여 온다).
 * @param {string|null|undefined} isoText
 * @returns {string|null}
 */
export const formatKstDate = (isoText) => {
  if (typeof isoText !== "string" || isoText.trim() === "") return null;
  let text = isoText.trim();
  // "2026-09-26 03:12:45" 처럼 공백으로 나뉜 값도 받는다.
  text = text.replace(/^(\d{4}-\d{2}-\d{2}) (\d)/, "$1T$2");
  // 소수 초는 3자리까지만 둔다(마이크로초 6자리는 브라우저마다 읽는 방식이 다를 수 있다).
  text = text.replace(/(\.\d{3})\d+/, "$1");
  if (/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(text)) text += "Z";
  const ms = Date.parse(text);
  if (Number.isNaN(ms)) return null;
  const kst = new Date(ms + 9 * 60 * 60 * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${kst.getUTCFullYear()}-${pad(kst.getUTCMonth() + 1)}-${pad(
    kst.getUTCDate(),
  )}`;
};

/**
 * 상세 화면 "상태:" 칸에 쓸 값.
 * - 상태 코드가 있으면 카드와 같은 글자를 쓰고, 원문(processstate)이 글자와 다르면 괄호로 붙인다.
 *   예: 입양됨 (종료(입양))
 * - stale이면 마지막 확인 날짜(api_data_retrieved_at의 한국 날짜)도 돌려준다.
 * - 상태 코드가 없으면(옛 백엔드) display는 null이고 원문만 보인다(지금까지와 같음).
 * @param {Object} row
 * @returns {{display: Object|null, rawText: string, lastCheckedDate: string|null}}
 */
export const getPublicStatusDetail = (row) => {
  const display = getPublicStatusDisplay(row);
  const raw = trimmedText(row && row.processstate);
  const rawText = display && raw && raw !== display.label ? raw : "";
  const lastCheckedDate =
    display && display.code === "stale"
      ? formatKstDate(row.api_data_retrieved_at)
      : null;
  return {
    display,
    rawText: display ? rawText : (row && row.processstate) || "",
    lastCheckedDate,
  };
};
