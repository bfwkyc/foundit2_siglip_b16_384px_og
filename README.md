# FoundIt2 – 사진으로 유기동물 찾기

사진을 한 장 올리면, 공공 유기동물 공고 가운데 닮은 동물을 찾아 주는 웹앱입니다.

## 구성

| 영역 | 사용한 것 |
|---|---|
| 백엔드 | Python, Flask (`clip-app/backend/app.py`) |
| 프론트엔드 | React 19, Create React App(react-scripts), MUI, React Router (`clip-app/frontend`) |
| 이미지 임베딩 | SigLIP 2 `google/siglip2-so400m-patch16-384`(라이선스 Apache-2.0, [모델 카드](https://huggingface.co/google/siglip2-so400m-patch16-384)), 벡터 차원 1152 |
| 데이터와 검색 | Supabase(PostgreSQL + pgvector), 검색 함수 `match_api_animal_data_siglip2` |
| 데이터 출처 | 농림축산식품부 유기동물 조회 공공 API |

> 저장소 이름의 `b16_384px`는 처음 쓴 모델(SigLIP 1, B/16 384px, 768차원)에서 온 이름입니다. 지금 서비스는 SigLIP 2를 씁니다. 이전 모델 경로는 `ENABLE_LEGACY_SIGLIP1=1`일 때만 동작합니다.

## 주요 기능

- **사진 올리기**: 사진을 고르면 AI가 동물 종류(개, 고양이, 기타)를 추천하고, 사용자가 확인하면 검색합니다.
- **품종 후보**: 개와 고양이는 사진과 비슷한 품종 후보를 보여 줍니다. 같은 품종이지만 크기나 털이 다른 것은 한 묶음으로 봅니다.
- **닮은 동물 찾기**: 공고 사진과 벡터 유사도를 계산해 닮은 순서로 보여 줍니다. 품종을 고르면 그 품종과 AI가 고른 비슷한 품종을 앞에 둡니다.
- **옆으로 누운 사진 세우기**: 사진에 적힌 회전 정보대로 먼저 세운 뒤 벡터를 만듭니다.
- **상태 표시**: 종료된 공고도 검색에 보이며, 카드에 보호 상태를 글자로 붙입니다.
- **검색 속도와 안정성**: 끝난 공고는 데이터베이스에서 먼저 거르고, 검색이 제한 시간에 걸리면 한 번 더 시도합니다. 다음 결과 요청은 방금 찾은 결과를 짧게 기억해 둔 것에서 꺼냅니다.

## 백엔드 API

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/health` | 상태 확인 |
| GET | `/api/models` | 사용 가능한 모델 정보 |
| POST | `/api/search_public_animals` | 공공 공고에서 닮은 동물 검색 |
| GET | `/api/image-proxy` | 공공 사진 프록시(허용된 주소만) |
| POST | `/api/upload_user_image` | 사용자 사진 업로드 |
| POST | `/api/save_animal_metadata` | 사용자 사진 정보 저장 |
| GET | `/api/breeds` | 품종 목록 |
| POST | `/api/classify_breed` | 품종 후보 분류 |
| GET | `/api/animal_types` | 동물 종류 목록 |
| GET | `/api/sigungu` | 시군구 목록 |

SigLIP 1 시절의 `/api/embed`, `/api/search`, `/api/store`, `/api/process_dataset`는 `ENABLE_LEGACY_SIGLIP1=1`일 때만 동작하고, 아니면 410을 돌려줍니다.

## 실행

### 백엔드

```bash
cd clip-app/backend
pip install -r requirements.txt
python app.py
```

- 포트는 환경 변수 `PORT`로 정하며, 기본값은 7000입니다.
- 공공 API 수집과 벡터 저장은 `api_to_db.py`, 매일 정해진 시각에 돌리는 작업은 `scheduled_collect.py`가 맡습니다.

### 프론트엔드

```bash
cd clip-app/frontend
npm install
npm start
```

- 백엔드 주소는 환경 변수 `REACT_APP_BACKEND_URL`로 정합니다.

### 환경 변수 이름

값은 이 README에 적지 않습니다. 각자 `.env` 파일에 넣습니다.

- 백엔드: `SUPABASE_URL`, `SUPABASE_KEY`, `MODEL_NAME`, `SIGLIP2_MODEL_NAME`, `SIGLIP2_MATCH_THRESHOLD`, `PUBLIC_API_SERVICE_KEY`, `PUBLIC_API_NUM_ROWS`, `SUPABASE_API_MAX_ROWS`, `PUBLIC_SEARCH_HIDDEN_STATES`, `ENABLE_LEGACY_SIGLIP1`, `PORT`
- 데이터 수집용 DB 접속: `SUPABASE_DB_PASSWORD`
- 프론트엔드: `REACT_APP_BACKEND_URL`

## 테스트

- 백엔드: `clip-app/backend/test_*.py` (20개 파일)
- 프론트엔드: `clip-app/frontend/src`의 `*.test.js` (9개 파일)
- 도구: `tools/` 아래 테스트 (3개 파일)

## 문서

설계 기록, 성과 보고서, 조사 노트는 이 저장소에 없고, 별도의 비공개 문서 저장소에서 관리합니다.
