# CLIP 모델 도입을 위한 완전 분리 방식 개발 계획 (v5)

## 1. 개발 접근법 선정 근거

### 1.1. CPU 버전 우선 적용 전략
- **최초 구현**: CPU 버전으로 먼저 구현
- **개발 안정성**: AMD Radeon 6650 XT GPU는 NVIDIA CUDA와 호환성 문제 존재
- **점진적 발전**: 기능 검증 후 필요시 ROCm(AMD GPU) 버전 검토
- **복잡성 감소**: GPU 설정 관련 이슈로 개발 지연 방지

### 1.2. 완전 분리 방식 선정 이유
- 시스템 간 장애 격리를 통한 안정성 확보
- 각 시스템에 최적화된 기술 스택 활용 (Node.js vs Python)
- 독립적 확장성 및 리소스 할당 가능
- Windows 환경에서 이종 언어/프레임워크 간 통합 복잡성 회피

## 2. 시스템 아키텍처

### 2.1. 포트 구성
- **OpenCV 시스템**: 백엔드(5000), 프론트엔드(5001)
- **CLIP 시스템**: 백엔드(5002), 프론트엔드(5003)

### 2.2. 시스템 실행 흐름 도식화
```
클라이언트 ───> 포트 5001 ───> 기존 이미지 비교 시스템 (OpenCV.js 기반)
    │
    └────> 포트 5003 ───> 새로운 CLIP 시스템 (Python CLIP 서비스 연동)
```

### 2.3. 시스템 간 연결점
- 각 UI에 상호 시스템 링크 제공
- MongoDB를 통한 데이터 공유 (컬렉션 분리)
- 독립적인 운영 체계 유지

## 3. 시스템별 기술 스택

### 3.1. OpenCV 시스템 (기존)
- **프론트엔드**: React.js
- **백엔드**: Node.js
- **핵심 라이브러리**: OpenCV.js 4.7.0
- **이미지 처리 알고리즘**: 히스토그램, ORB, HOG

### 3.2. CLIP 시스템 (신규)
- **프론트엔드**: React.js
- **백엔드**: Python (Flask/FastAPI)
- **핵심 라이브러리**: PyTorch (CPU 버전), transformers, CLIP
- **모델**: CLIP VIT-Large (기본), 

### 3.3. 기술 스택 비교 분석

1. **현재 구조**
   ```python
   # 현재 구현 방식
   - 이미지 임베딩: CLIP 이미지 인코더
   - 텍스트 임베딩: 별도 처리
   - 특징 융합: 단순 평균
   - 매칭: 코사인 유사도
   ```

2. **제안 구조**
   ```python
   # 제안된 구현 방식
   - 이미지 임베딩: CLIP 이미지 인코더
   - 텍스트 임베딩: CLIP 텍스트 인코더
   - 특징 융합: 가중 평균
   - 매칭: FAISS + 코사인 유사도
   ```

### 3.4. 차이점 분석

1. **텍스트 처리 방식**
   - 현재: 일반 텍스트 임베딩
   - 제안: CLIP 텍스트 인코더 사용
   - 장점: 이미지-텍스트 간의 의미적 일치도 향상

2. **특징 융합 방식**
   - 현재: 단순 평균
   - 제안: 가중 평균
   - 장점: 중요도에 따른 특징 가중치 부여 가능

3. **매칭 엔진**
   - 현재: 기본 코사인 유사도
   - 제안: FAISS + 코사인 유사도
   - 장점: 대규모 데이터셋에서의 효율적 검색

### 3.5. 성능 최적화 전략

1. **성능 지표**
   - 정확도: 85.10% AUC (PetFace 데이터셋 기준)
   - 처리 속도: FAISS를 통한 효율적 검색
   - 확장성: 대규모 데이터셋 처리 가능

2. **기능적 강점**
   - 통합된 임베딩 공간
   - 의미적 유사도 향상
   - 다국어 지원 용이

3. **최적화 방안**
   - CLIP 이미지 인코더 최적화
   - 전처리 파이프라인 개선
   - FAISS 기반 검색 엔진 구축

## 4. 파일 시스템 구조

```
/
├── opencv-app/                 # OpenCV 시스템 (기존)
│   ├── frontend/               # React 앱 (포트 5001)
│   │   ├── public/
│   │   ├── src/
│   │   │   ├── components/
│   │   │   ├── services/
│   │   │   └── App.js
│   │   └── package.json
│   └── backend/                # Node.js 서버 (포트 5000)
│       ├── src/
│       │   ├── controllers/
│       │   ├── services/
│       │   └── server.js
│       └── package.json
│
└── clip-app/                   # CLIP 시스템 (신규)
    ├── frontend/               # React 앱 (포트 5003)
    │   ├── public/
    │   ├── src/
    │   │   ├── components/
    │   │   ├── services/
    │   │   └── App.js
    │   └── package.json
    └── backend/                # Python 서버 (포트 5002)
        ├── app.py              # 메인 Flask/FastAPI 앱
        ├── clip_service.py     # CLIP 모델 처리 로직
        ├── models/             # 데이터 모델
        └── requirements.txt    # Python 의존성
```

## 5. UI 설계

### 5.1. OpenCV 시스템 UI (포트 5001)
- 기존 이미지 비교 인터페이스 유지
- CLIP 시스템으로 이동 링크 추가
- 히스토그램, ORB, HOG 분석 결과 시각화

### 5.2. CLIP 시스템 UI (포트 5003)
```
+---------------------------------------------------------------+
|  CLIP 이미지-텍스트 매칭 시스템 [http://localhost:5003]         |
+---------------------------------------------------------------+
|                                                               |
|  CLIP 모델 로드됨 ✓ (VIT-Large)                                |
|                                                               |
+---------------------------------------------------------------+
|                                                               |
|  +-------------------+      +---------------------------+     |
|  |                   |      | 검색 옵션                   |     |
|  |                   |      +---------------------------+     |
|  |   이미지 업로드     |      | 모델 버전:                 |     |
|  |                   |      | (●) VIT-Large (고정확도)   |     |
|  |                   |      | ( ) VIT-Base (고성능)      |     |
|  |   여기에 끌어다     |      +---------------------------+     |
|  |   놓거나 클릭       |                                        |
|  |                   |      | 텍스트 특징 설명:            |     |
|  |                   |      | [                        ] |     |
|  +-------------------+      | 예: 흰색, 플러피한 꼬리      |     |
|                             +---------------------------+     |
|                                                               |
|  [검색 시작]  [리셋]          [실행 모드: CPU ▼]                |
|                                                               |
|  다른 시스템: [OpenCV 이미지 비교로 이동 (포트 5001)]            |
|                                                               |
+---------------------------------------------------------------+
```

## 6. API 설계

### 6.1. OpenCV API (포트 5000)
- `POST /api/compare` - 이미지 비교 수행
- `POST /api/detect` - 객체 감지 수행
- `GET /api/history` - 이미지 비교 기록 조회

### 6.2. CLIP API (포트 5002)
- `POST /api/search` - 이미지-텍스트 검색 수행
- `POST /api/embed` - 이미지/텍스트 임베딩 생성
- `GET /api/results` - 검색 결과 조회
- `GET /api/models` - 사용 가능한 모델 목록 조회

## 7. 데이터 흐름

### 7.1. OpenCV 시스템 데이터 흐름
1. 사용자가 두 이미지 업로드
2. React 앱이 이미지를 Node.js 백엔드로 전송
3. Node.js가 OpenCV.js로 이미지 처리
4. 결과를 JSON 형태로 프론트엔드에 반환
5. React 앱이 결과 시각화

### 7.2. CLIP 시스템 데이터 흐름
1. 사용자가 이미지 업로드 및 텍스트 입력
2. React 앱이 이미지와 텍스트를 Python 백엔드로 전송
3. Flask/FastAPI가 CPU 기반 CLIP 모델로 처리
4. 결과를 JSON 형태로 프론트엔드에 반환
5. React 앱이 결과 시각화

## 8. 시스템 개발 및 실행 프로세스

### 8.1. 개발 환경 사전 요구사항
- Node.js 18+ (OpenCV 앱용)
- Python 3.9+ (CLIP 앱용)
- Windows 10/11 (PowerShell 환경)
- Git
- MongoDB (데이터 저장용)

### 8.2. 프로젝트 설정 단계
```bash
# 1. OpenCV 앱 설정 (기존 코드 유지)
cd opencv-app/frontend
npm install

# 2. CLIP 프론트엔드 설정
npx create-react-app clip-app/frontend
cd clip-app/frontend
npm install axios react-router-dom

# 3. CLIP 백엔드 설정
cd clip-app/backend
# CPU 버전 PyTorch 설치
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install transformers flask flask-cors pillow pymongo
```

### 8.3. 실행 명령어 (Windows 환경)
```bash
# OpenCV 시스템 실행
cd opencv-app/backend
node server.js  # 포트 5000에서 실행

cd opencv-app/frontend
set PORT=5001 && npm start  # 반드시 set 명령어 사용

# CLIP 시스템 실행
cd clip-app/backend
python app.py  # 포트 5002에서 실행 

cd clip-app/frontend
set PORT=5003 && npm start  # 반드시 set 명령어 사용
```

## 9. 구현 단계

### 9.1. 기초 설정 단계
1. 프로젝트 구조 생성 및 기본 환경 설정
2. 각 앱별 독립적 Git 저장소 설정 (선택사항)
3. 의존성 설치 및 기본 설정 파일 구성

### 9.2. 백엔드 개발 단계
1. CLIP 서비스용 Python 백엔드 구현
2. CPU 버전 PyTorch 및 CLIP 모델 통합
3. REST API 엔드포인트 구현
4. 데이터베이스 연동 설정

### 9.3. 프론트엔드 개발 단계
1. React 앱 기본 구조 설정
2. 컴포넌트 구현 (이미지 업로드, 텍스트 입력, 결과 표시)
3. 백엔드 API 연동
4. UI/UX 최적화

### 9.4. 통합 및 테스트 단계
1. 시스템 간 내비게이션 테스트
2. 데이터 흐름 및 처리 검증
3. 성능 및 안정성 테스트

### 9.5. 성능 최적화 단계
1. CLIP 텍스트 인코더 통합
2. 특징 융합 로직 개선
3. FAISS 검색 엔진 도입
4. 캐싱 시스템 구축

## 10. 배포 및 유지보수 전략

### 10.1. 독립적 배포
- 각 시스템 별도 배포 및 업데이트 가능
- 시스템 간 의존성 최소화로 위험 감소

### 10.2. 모니터링 및 로깅
- OpenCV 시스템: Node.js 기반 로깅 (Winston, Morgan)
- CLIP 시스템: Python 기반 로깅 (Logging 모듈)
- 각 시스템 독립적 상태 모니터링

### 10.3. 확장 계획
- 초기: CPU 기반 CLIP 모델 안정화
- 중기: 사용자 경험 개선 및 성능 최적화
- 장기: AMD GPU 지원을 위한 PyTorch ROCm 버전 적용 검토

### 10.4. 장애 대응 전략
- 시스템별 독립적 실행으로 부분 장애 시 전체 서비스 영향 최소화
- 자동 재시작 메커니즘 구현
- 정기적 백업 및 복구 계획 수립

### 10.5. 구현 우선순위
1. CLIP 텍스트 인코더 통합
2. 특징 융합 로직 개선
3. FAISS 검색 엔진 도입
4. 캐싱 시스템 구축

### 10.6. 도입 시 고려사항
- 시스템 리소스 모니터링
- 단계적 구현 계획 수립
- 성능 테스트 계획 수립
- 리소스 요구량 관리
- 구현 복잡도 관리
- 학습 데이터 확보 