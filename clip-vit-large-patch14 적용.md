# CLIP 모델과 Supabase pgvector 연동 개발 내용 정리 (250416 업데이트)

## 1. 개발 완료 내용

### 1.1 CLIP 모델 구현
- **CLIP 서비스 개발**: `clip_service.py`에 CLIP 모델 로드 및 처리 로직 구현
  - **모델 변경 적용**: 정확도 향상을 위해 기본 모델을 `openai/clip-vit-base-patch32`에서 **`openai/clip-vit-large-patch14`** 로 변경 **완료 (코드 직접 수정 방식 적용)**.
- **임베딩 생성 기능**: 이미지/텍스트 임베딩 생성 및 결합 함수 구현
- **벡터 정규화**: L2 정규화를 통한 코사인 유사도 검색 최적화

### 1.2 Supabase pgvector 연동
- **Supabase 프로젝트 설정**: 프로젝트 생성 및 pgvector 확장 활성화 (Project ID: eldvsfqtouxxzmykmwzq)
- **벡터 저장 테이블 생성 및 수정**:
  - `pet_embeddings` 테이블 구현.
  - `clip-vit-large-patch14` 모델 변경에 따라 임베딩 차원이 512 -> 768로 변경됨.
  - 기존 테이블 삭제 후 **`embedding` 컬럼을 `vector(768)` 타입으로 재생성 완료**.
  - **768 차원에 맞는 HNSW 인덱스 재생성 완료** (코사인 유사도 기준).
- **벡터 검색 함수**: 코사인 유사도 기반 검색 함수 생성 (`match_pet_embeddings`).

### 1.3 API 개발
- **Flask 서버 구현**: `app.py`에 RESTful API 엔드포인트 개발
- **이미지 업로드/검색 기능**: 멀티파트 폼 데이터 처리 및 이미지-텍스트 검색
- **임베딩 저장 API**: 강아지 이미지 및 메타데이터 저장 기능 (현재는 `enhanced_data_loader.py`에서 직접 DB 저장)

### 1.4 이미지 향상 처리 구현 (Oxford 데이터셋)
- **세그먼테이션 마스크 활용**: `annotations/trimaps/` 데이터로 배경 제거 로직 구현
- **바운딩 박스 적용**: `annotations/xmls/` 파일을 활용한 얼굴 영역 추출 기능 구현
- **향상된 데이터 로더**:
  - 마스크 및 바운딩 박스를 활용한 고품질 임베딩 생성 로직 구현.
  - **품종 정보는 파일명/메타데이터 기반 원본 유지**.
  - **색상 및 특징(크기/털 길이) 정보는 CLIP으로 분석하여 저장**.

### 1.5 Local Images 기능 구현 (CLIP 분석 기반)
- **개인 사진 처리 로직**: Local images 폴더의 반려동물 사진 처리 기능 추가
- **CLIP 기반 메타데이터 추출 (개선됨)**: 파일명 대신 **CLIP 모델의 계층적 분류 및 객관적 특징 분석**을 활용하여 이미지 내용 직접 분석.
    - **1단계:** 개/고양이/기타 동물 분류 (영어 프롬프트)
    - **2단계:** 해당 동물 종류 내에서 품종 분류 (Oxford 품종 + 주요 품종 + 믹스 포함, 영어 프롬프트)
    - **3단계:** 색상 분석 (영어 프롬프트)
    - **4단계:** 객관적 특징(크기/털 길이) 분석 (영어 프롬프트)
    - 최종 결과는 한국어로 매핑하여 저장.
- **통합 검색 시스템**: Oxford 데이터셋과 Local images를 함께 검색하는 기능 구현 (검색 로직은 동일)

### 1.6 프론트엔드 구현
- **React 기반 UI**: 이미지 업로드, 텍스트 검색, 결과 표시 기능 구현
- **검색 결과 시각화**: 유사도 점수, 소스(oxford/local), 마스크/바운딩 박스 적용 여부 표시
- **방어적 코딩 적용**: 백엔드 응답 구조 변경에 유연하게 대응 (metadata 객체 제거 및 직접 필드 접근)

## 2. 발생한 문제점과 해결 과정

### 2.1 CLIPService 초기화 오류
- **문제**: `clip_service = CLIPService(model_name='openai/clip-vit-base-patch32')` 호출 실패
- **원인**: `CLIPService.__init__()` 메서드가 매개변수를 받지 않도록 구현됨
- **해결**: `app.py`에서 model_name 인자 제거하여 `clip_service = CLIPService()` 형태로 수정

### 2.2 User-Agent 헤더 인코딩 오류
- **문제**: 한글이 포함된 User-Agent 헤더로 인한 인코딩 오류
- **원인**: HTTP 헤더는 latin-1 인코딩을 사용하여 한글과 같은 유니코드 문자 지원 불가
- **해결**: User-Agent 헤더를 영문으로 변경 (`'FoundIt2/1.0 (Pet Search Project)'`)

### 2.3 이미지 URL 404 오류
- **문제**: 대부분의 위키미디어 이미지 URL에서 404 Not Found 오류 발생
- **원인**: 시간이 지남에 따라 위키미디어의 이미지 URL 구조 변경 또는 이미지 삭제
- **해결**: Oxford-IIIT Pet Dataset으로 전환하여 로컬 이미지 사용 방식 채택

### 2.4 프론트엔드 데이터 구조 불일치
- **문제**: `Cannot read properties of undefined (reading 'breed')` 오류 발생
- **원인**: 백엔드 응답 구조(`result.breed`)와 프론트엔드 기대 구조(`result.metadata.breed`) 불일치
- **해결**: `ResultItem` 컴포넌트를 수정하여 백엔드 응답 구조에 맞게 `result.breed` 등 직접 필드 접근 방식으로 변경

### 2.5 백엔드 서버 연결 오류
- **문제**: 프론트엔드에서 백엔드 서버(포트 5002)로 연결 실패 (`ERR_CONNECTION_REFUSED`)
- **원인**: `CLIPService` 객체에 `device` 속성이 없어 서버 비정상 종료
- **해결**: `CLIPService` 클래스 `__init__`에 `self.device = "cpu"` 속성 추가

### 2.6 임베딩 차원 불일치 오류 (모델 변경 후)
- **문제**: `clip-vit-large-patch14` 모델 적용 후 임베딩 저장 시 `expected 512 dimensions, not 768` 오류 발생.
- **원인**: Large 모델은 768차원 벡터를 생성하나, Supabase `pet_embeddings` 테이블은 512차원으로 설정되어 있었음.
- **해결**: `mcp_supabase_apply_migration` 도구를 사용하여 기존 테이블 삭제 후, `embedding vector(768)` 타입으로 테이블 및 HNSW 인덱스 재생성.

### 2.7 Local Image CLIP 분석 정확도 문제 및 개선 과정
- **문제**: Large 모델 및 초기 프롬프트 튜닝(템플릿, 임계값 조정) 시 특정 이미지(`개 2.png`) 분석 부정확 (알 수 없음, 고양이 오분류 등).
- **과정**:
    - 템플릿 다양화 -> 효과 미미.
    - 임계값 하향 조정(0.2 -> 0.18) -> 오히려 '고양이'로 오분류.
    - 영어 프롬프트 사용 -> 개선 가능성 확인.
    - **객관적 특징(크기/털 길이) 카테고리 도입** -> 동물 종류 분류 정확도 향상.
    - **확장된 품종 카테고리(Oxford+주요+믹스) 도입** -> 특정 품종('Bombay') 오분류 발생 ('믹스묘'로 인식).
    - **계층적 분류 방식 도입 (최종 해결책)**: 1단계(개/고양이/기타) 분류 후, 2단계(해당 종류 내 품종) 분류 방식으로 변경하여 품종 인식 정확도 크게 향상.
- **결론**: 계층적 분류와 객관적 특징 분석이 Local 이미지 분석 정확도 개선에 효과적이었음.

### 2.8 데이터 로더 함수 호출 오류
- **문제 1**: `clip_service.store_embedding()` 호출 시 `TypeError: got an unexpected keyword argument 'source'`.
- **원인 1**: `clip_service.py` 파일 수정 후 변경 사항이 실행 환경에 즉시 반영되지 않음 (캐시 문제 추정).
- **해결 1**: 터미널 재시작 및 가상환경 재활성화로 문제 해결.
- **문제 2**: `clip_service.store_embedding()` 호출 시 `TypeError: 'list' object has no attribute 'tolist'`.
- **원인 2**: `enhanced_data_loader.py`에서 `embedding` 인자로 NumPy 배열 대신 리스트를 잘못 전달.
- **해결 2**: `store_embedding` 호출 시 `embedding=combined_embedding` (NumPy 배열)으로 수정하고, `source`, `has_mask`, `has_bbox` 인자도 올바르게 전달하도록 수정.

## 3. 현재 시스템 상태

### 3.1 작동 중인 기능
- CLIP 모델 로드 및 임베딩 생성 (적용 완료: **`openai/clip-vit-large-patch14`**, 코드 직접 수정 방식)
- Supabase pgvector 연결 및 데이터베이스 구조 (768차원 벡터 지원)
- Flask API 엔드포인트 구현 (검색, 상태 확인 등)
- Oxford-IIIT Pet Dataset 기반 임베딩 생성 및 저장 기능
  - 세그먼테이션 마스크 및 바운딩 박스 기반 이미지 향상 처리
  - **품종 정보는 원본 유지, 색상/특징(크기, 털길이)은 CLIP 분석 적용**
- Local images 처리 및 저장 기능
  - **CLIP 계층적 분류(종류->품종) 및 객관적 특징 분석(크기, 털길이)을 통한 자동 메타데이터 추출** (파일명 무관, 영어 프롬프트 기반, 한국어 결과 매핑)
- 멀티모달(이미지-텍스트) 검색 테스트 기능 (유사도 임계값 0.5 적용)
- React 기반 프론트엔드 UI (오류 수정 및 데이터 구조 일치 완료)

### 3.2 해결 필요 사항
- ~~유효한 이미지 URL로 샘플 데이터 업데이트~~ → Oxford-IIIT Pet Dataset 도입으로 해결
- ~~대규모 데이터셋 처리를 위한 기본 로직 구현~~ → 기본 구현 완료, 최적화 필요
- ~~세그먼테이션 마스크 및 바운딩 박스 활용한 이미지 처리 로직 강화~~ → 구현 완료
- ~~"Local images" 폴더를 통한 개인 반려동물 사진 처리 기능 추가~~ → **CLIP 계층적 분석 기반으로 구현 완료**
- ~~모델 변경 적용: 제안된 `openai/clip-vit-large-patch14` 모델 적용 및 성능 검증~~ → **적용 및 기본 검증 완료**
- **CLIP 분석 정확도 추가 개선 (필요시)**: 특히 Local 이미지에 대해 더 많은 품종 카테고리 추가 또는 임계값 미세 조정 검토. 현재 계층적 분류로 상당 부분 개선됨.
- 벡터 검색 매개변수 최적화 (임계값, 가중치 등 추가 테스트 필요)
- **성능 모니터링 및 최적화**: Large 모델 적용 후 임베딩/검색 속도 및 RAM 사용량 확인, 필요시 최적화 (GPU 활용, 배치 처리 등 검토)

## 4. Oxford-IIIT Pet Dataset 도입

### 4.1 데이터셋 선택 이유
- **안정성**: 로컬 파일 기반으로 URL 의존성 제거
- **품질**: 37개 품종, 약 7,349장의 고품질 이미지 제공
- **메타데이터**: 품종, 바운딩 박스, 세그멘테이션 마스크 등 풍부한 어노테이션 포함
- **학술적 신뢰성**: 신뢰할 수 있는 Oxford Visual Geometry Group 제작

### 4.2 선택한 데이터셋 버전
- **GitHub 수정 버전**: https://github.com/ml4py/dataset-iiit-pet
- **장점**: 7개 손상된 이미지가 수정되어 있음, 즉시 사용 가능한 폴더 구조
- **구성**: 총 37개 품종의 약 7,349장 이미지와 모든 어노테이션 포함

### 4.3 구현 완료 사항
1. GitHub 저장소 클론 및 데이터셋 설치 (약 800MB)
2. `enhanced_data_loader.py` 파일 구현 및 개선:
   - URL 기반 다운로드 방식에서 로컬 파일 경로 사용 방식으로 변경
   - **Oxford 데이터셋**: 이미지 파일명/어노테이션에서 **품종 정보 추출**, 마스크/바운딩 박스 적용, **CLIP으로 색상/특징(크기, 털길이) 분석**.
   - **Local images**: **CLIP 계층적 분류 및 객관적 특징 분석으로 메타데이터 자동 추출**.
   - 품종별 메타데이터 매핑 및 랜덤 샘플링 기능 구현.
   - 임베딩 생성 및 Supabase 저장 기능 연동 (768차원 지원).
3. 랜덤 샘플링을 통한 다양한 품종 테스트:
   - Oxford 및 Local 이미지 샘플에 대한 임베딩 생성 및 저장 완료.
   - 저장된 임베딩 기반 검색 테스트 성공.

### 4.4 구현 성과 및 결과
- **품종 인식**: Oxford 데이터셋 37개 품종 정보 유지, Local 이미지 CLIP 분석 정확도 향상 (계층적 분류 적용).
- **임베딩 효율성**: 평균 임베딩 생성 시간 확인 필요 (Large 모델 적용 후 측정).
- **검색 정확도**: 유사 품종 및 특성 기반 검색 성공 (유사도 0.5 이상 조정).
- **실시간 성능**: 전체 프로세스(이미지 로딩→임베딩→검색) 시간 확인 필요 (Large 모델 적용 후 측정).

## 5. 기술적 구현 세부사항

### 5.1 데이터셋 처리 로직 (Oxford)
- **품종 매핑 방식**: 클래스 ID와 품종명 매핑을 위한 `BREED_MAP` 딕셔너리 구현 (`load_breed_mappings` 함수).
- **파일명 파싱**: 이미지 파일명에서 품종 및 ID 추출 (`extract_breed_name` 함수).
- **동물 구분**: 첫 글자 대소문자 기준 동물 유형 구분 (대문자:고양이, 소문자:개).

### 5.2 임베딩 생성 및 저장 흐름
*(기존 이미지/텍스트/결합 임베딩 및 Supabase 저장 코드 예시는 유지하되, `clip_service.py`의 `store_embedding` 함수는 `source`, `has_mask`, `has_bbox` 인자를 추가로 받도록 수정됨)*

### 5.3 세그먼테이션 마스크 및 바운딩 박스 처리 (Oxford)
*(기존 마스크 및 바운딩 박스 적용 코드 예시는 유지, `enhance_oxford_image` 함수 내)*

### 5.4 Local Images 처리 로직 (CLIP 분석 기반 - 현재 버전)
- **계층적 분류**: `analyze_local_image_with_clip` 함수 내에서 구현됨.
    - 1단계: `zero_shot_classify`로 "dog", "cat", "other animal" 판별.
    - 2단계: 1단계 결과에 따라 해당 동물의 품종 리스트로 `zero_shot_classify` 재실행 (예: `dog_breed_categories`).
    - 3단계: `zero_shot_classify`로 색상 판별.
    - 4단계: `zero_shot_classify_multiple`로 객관적 특징(크기/털 길이) 판별.
- **프롬프트**: 영어 카테고리 및 템플릿 사용.
- **결과 매핑**: 최종 분석 결과(품종, 색상, 특징)는 한국어로 매핑하여 반환.
- **(주의)**: 노트의 코드 예시는 초기 구현이며, 현재 로직은 크게 변경됨. 최신 코드는 `enhanced_data_loader.py` 파일 참고.

### 5.5 Oxford Images 처리 로직 (CLIP 분석 일부 적용)
- `process_and_save_image` 함수 내 `source == "oxford"` 블록에서 구현됨.
- **품종**: `sample['breed']` (원본 정보) 사용.
- **색상**: `zero_shot_classify` (영어 프롬프트) 결과 사용.
- **특징**: `zero_shot_classify_multiple` (영어 프롬프트, 객관적 기준) 결과 사용.
- 최종 결과는 한국어로 매핑하여 저장.

### 5.6 검색 구현 세부사항
- **검색 함수**: `search_by_image_and_text()` 구현으로 멀티모달 검색 지원
- **RPC 호출**: Supabase `match_pet_embeddings` 함수 호출로 벡터 유사도 검색 (768차원 인덱스 활용)
- **결과 정렬**: 코사인 유사도 기준 내림차순 정렬 및 상위 결과 반환
- **메타데이터 포함**: 검색 결과에 품종, 색상, 특징, 유사도 점수, 소스 등 포함

## 6. 프론트엔드 구현

### 6.1 주요 컴포넌트
- **ImageUpload**: 이미지 업로드 및 미리보기 기능
- **TextInput**: 검색어 입력 및 옵션 설정
- **ResultView**: 검색 결과 표시 및 세부 정보 보기
- **ResultItem**: 개별 검색 결과 항목 표시 (백엔드 구조 변경에 맞게 수정됨)

### 6.2 데이터 흐름
1. 사용자가 이미지 업로드 및 텍스트 입력
2. `searchWithImageAndText` API 호출
3. 백엔드에서 임베딩 생성 및 벡터 검색 수행 (Large 모델 사용)
4. 검색 결과를 프론트엔드로 반환 (직접 필드 포함 구조)
5. `ResultView` 컴포넌트에서 결과 렌더링

### 6.3 방어적 코딩 예시 (수정 완료)
*(기존 ResultItem 컴포넌트 코드 예시는 유지)*

## 7. 코드 테스트 방법

### 7.1 환경 설정
```bash
# 백엔드 환경 설정
            cd clip-app/backend
python -m venv .venv
            .\.venv\Scripts\activate
pip install -r requirements.txt

# 프론트엔드 환경 설정
cd clip-app/frontend
npm install
```

### 7.2 Oxford 데이터셋 테스트
```bash
# Oxford 데이터셋 다운로드 (GitHub 저장소 클론)
            cd clip-app/backend
git clone https://github.com/ml4py/dataset-iiit-pet.git

# Oxford 이미지 10개 무작위 처리 및 저장 (CLIP으로 색상/특징 분석 적용됨)
            python enhanced_data_loader.py --source oxford --count 10

# 세그먼테이션 마스크 및 바운딩 박스 처리 확인 + 검색 테스트
python enhanced_data_loader.py --source oxford --count 5 --test
```

### 7.3 Local Images 테스트 (CLIP 계층적 분석 기반)
```bash
# Local images 폴더 확인
cd clip-app/backend
mkdir "Local images" # 폴더가 없는 경우

# 개인 반려동물 사진 추가 (파일명 형식 무관)
# 예: "Local images" 폴더에 "my_dog.png", "cute_cat.jpg" 등의 파일 추가

# Local images 처리 및 저장 (CLIP 계층적 분석 적용)
python enhanced_data_loader.py --source local

# Local images 처리 및 검색 테스트
python enhanced_data_loader.py --source local --test
```

### 7.4 통합 테스트 (백엔드 + 프론트엔드)
```bash
# 백엔드 서버 실행 (포트 5002, Large 모델 내장)
            cd clip-app/backend
            .\.venv\Scripts\activate
python app.py

# 프론트엔드 실행 (포트 5003)
cd clip-app/frontend
$env:PORT=5003
npm start
```

### 7.5 테스트 시나리오
1. **Oxford 데이터셋 검색**:
   - 웹 브라우저에서 http://localhost:5003 접속
   - Oxford 데이터셋의 이미지 업로드
   - 검색어 입력 (예: "갈색 강아지")
   - 검색 버튼 클릭 및 결과 확인 (소스: oxford, CLIP 분석된 색상/특징, 마스크/바운딩 박스 적용 여부 확인)

2. **Local Images 검색**:
   - "Local images" 폴더의 이미지 업로드
   - 검색어 입력 (예: "검은색 고양이 봄베이")
   - 결과 확인 (소스: local, CLIP이 분석한 품종/색상/특징 확인)

## 8. 다음 단계 계획

### 8.1 단기 개선 사항 (1-2주)
- **CLIP 모델 변경 적용**: `openai/clip-vit-large-patch14` **적용 완료**.
- **CLIP 분석 튜닝**: Local 이미지 분석 시 더 많은 품종 카테고리 추가 또는 임계값 미세 조정 (필요시).
- **임베딩 가중치 최적화**: 이미지-텍스트 결합 비율(α) 추가 테스트.
- **대용량 처리 최적화**: 배치 처리 및 병렬화로 성능 향상 검토 (특히 GPU 환경 고려).
- **성능 측정 및 모니터링**: Large 모델 적용 후 실제 임베딩/검색 속도 및 RAM 사용량 측정.

### 8.2 중장기 개발 계획 (3-4주)
- **프론트엔드 기능 확장**: 결과 필터링(소스, 품종 등), 정렬 기능 추가.
- **사용자 피드백 시스템**: CLIP 분석 결과에 대한 사용자 수정 기능 및 피드백 수집.
- **고급 필터링**: 품종, 색상, 특징별 복합 필터링 기능 개발.
- **벡터 인덱스 최적화**: Supabase pgvector HNSW 인덱스 파라미터 최적화 (ef_search 등).

### 8.3 향후 확장 방향
- **GPU 활용**: 호환성 문제 해결 및 ROCm/CUDA 환경 설정으로 성능 대폭 향상.
- **실시간 이미지 분석**: 업로드된 이미지의 실시간 분석 및 특징 추출 (UI 연동).
- **멀티모달 고도화**: 이미지, 텍스트, 메타데이터 통합 검색 시스템 완성.
- **검색 추천 시스템**: 유사 이미지 및 관련 품종 추천 기능.
- **분산 처리 시스템**: 대규모 이미지 처리를 위한 분산 시스템 도입.

## 9. 결론 및 현재까지의 성과

**`openai/clip-vit-large-patch14` 모델을 성공적으로 적용**하여 시스템의 기반 정확도를 향상시켰습니다. 이 과정에서 발생한 Supabase 임베딩 차원 불일치 문제를 해결하기 위해 **테이블 스키마를 768차원으로 업데이트하고 관련 인덱스를 재생성**했습니다.

**Local Images 처리 방식은 CLIP 모델 기반 자동 분석으로 크게 개선**되었습니다. 초기 분석 정확도 문제를 해결하기 위해 영어 프롬프트, 객관적 특징 카테고리 도입을 거쳐 최종적으로 **계층적 분류(동물 종류 > 품종) 방식을 구현**함으로써 품종 인식 정확도를 크게 높였습니다.

**Oxford 데이터셋 처리 방식도 업데이트**하여, 신뢰도 높은 원본 품종 정보는 유지하면서 **CLIP 분석을 통해 색상 및 객관적 특징(크기/털 길이) 정보를 일관되게 추출**하도록 개선했습니다. 이 과정에서 발생한 여러 기술적 오류(TypeError 등)도 해결했습니다.

현재 시스템은 **Large 모델 기반**으로, Oxford 데이터셋과 **CLIP으로 자동 분석된 Local 이미지**를 함께 검색할 수 있는 **고도화된 통합 검색 시스템**으로 발전했습니다. 프론트엔드 UI는 백엔드 변경 사항에 맞춰 안정적으로 작동합니다.

다음 단계로는 성능 측정, 추가적인 분석 정확도 튜닝(필요시), 그리고 장기적으로 GPU 활용을 통한 성능 최적화가 필요합니다. 구현된 시스템은 이미지와 텍스트, 그리고 분석된 메타데이터를 함께 활용하는 강력한 멀티모달 검색 기반을 마련했으며, 향후 기능 확장의 좋은 발판이 될 것입니다.
