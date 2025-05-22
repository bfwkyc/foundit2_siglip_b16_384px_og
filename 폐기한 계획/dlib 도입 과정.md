# dlib 도입 과정



## 1. 초기 계획 및 목표
- **목표**: `face_recognition` 라이브러리를 사용해 dlib 기반 랜드마크를 통해 128차원 임베딩 벡터를 추출하고, CLIP 유사도 검색 후보 이미지와 비교하여 정확도 향상.
- **사용 모델**:
  - `dogHeadDetector.dat` (강아지 머리 검출기)
  - `landmarkDetector.dat` (랜드마크 예측기)

## 2. 시행착오 기록

### 2.1. 버전 불일치 에러
- `dlib==19.24.2`, `face_recognition==1.3.0` 설치 후 실행
- 에러: `Unsupported version found when deserializing a scan_fhog_pyramid object`
  - 원인: 모델 파일(`.dat`)이 dlib v19.4 기반으로 학습됨

### 2.2. 의존성 충돌
- dlib을 `19.4`로 다운그레이드 시도
- `face_recognition` v1.3.0: `dlib>=19.7` 요구로 충돌
- 이전 `face_recognition` 버전(1.2.0, 1.1.0, 1.0.0)도 모두 `dlib>=19.5` 이상 요구

## 3. 대체 방안 및 코드 수정

### 3.1. face_recognition 제거
- `requirements.txt`에서 `face_recognition` 삭제
- `dog_feature_comparison.py` 수정
  - dlib의 랜드마크 좌표를 직접 추출 및 정규화
  - SciPy를 사용해 유클리디안 거리 계산
- `app.py`와 테스트(`test_dog_features.py`) 로직 업데이트

## 4. 추가 빌드 문제

### 4.1. Windows 환경에서 dlib 빌드 실패
- 시도: `dlib==19.4` 직접 빌드
- 에러: `AttributeError: 'Thread' object has no attribute 'isAlive'`
- 대응: setuptools 버전 제한(<58, <45) 시도했으나 해결되지 않음
- 결과: dlib 설치 실패, `ModuleNotFoundError: No module named 'dlib'`

## 5. 현황 및 향후 계획
- **현황**: Windows PowerShell에서 dlib 빌드 제한으로 모듈 설치 불가 상태
- **차기 단계 제안**:
  1. **미리 컴파일된 dlib 바이너리**(.whl) 활용
  2. Windows 빌드 도구(Visual Studio Build Tools) 설치 및 환경 재구성
  3. Azure DevOps 등 CI 환경에서 사전 빌드된 패키지 사용

---
*작성일: 2025-05-12* 