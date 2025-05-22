# Pets-Face-Recognition 도입 최종 계획 (정교한 얼굴 식별 기능 통합)

## 1. 최종 목표

- 현재 운영 중인 CLIP 기반 반려동물 유사도 검색 시스템에 `Pets-Face-Recognition` 저장소의 **정교한 얼굴 식별 기능(머리 위치 및 랜드마크 탐지)**을 통합한다.
- 이 기능은 CLIP 검색 결과의 **보조 정보**로 활용되어, 사용자에게 이미지 내 반려동물의 얼굴 존재 및 주요 특징점 위치를 시각적으로 또는 데이터로 제공한다.
- 모든 기능은 현재 개발 환경인 **Python 3.12.9** 및 관련 최신 라이브러리 버전과 호환되도록 구현한다.

## 2. 핵심 전략

- **`download_models.py` 스크립트를 우선 실행**하여 `epoch=14.ckpt` 모델 체크포인트와 관련 설정 파일(`keypoints_config.py` 등)을 `configs/to_reproduce/keypoint/` 경로에 확보한다.
- `Pets-Face-Recognition` 저장소의 **Keypoint R-CNN 모델** (머리 및 랜드마크 탐지용, `configs/to_reproduce/keypoint/keypoints_config.py` 파일 및 `epoch=14.ckpt` 체크포인트 분석을 통해 최종 아키텍처 확정)의 핵심 로직을 분석하고 추출한다.
- 추출된 로직을 현재 Python 3.12.9 환경 및 최신 PyTorch (`torch==2.6.0`), torchvision (`torchvision==0.21.0`), `opencv-python` 등의 라이브러리 버전과 호환되도록 **대대적인 코드 수정(리팩토링)**을 진행한다.
- 리팩토링된 얼굴/랜드마크 탐지 모듈을 기존 CLIP 검색 시스템의 백엔드에 통합하여, CLIP 검색 결과 상위 이미지에 대해 부가적인 얼굴 식별 정보를 생성하도록 한다.

## 3. 필요한 라이브러리 (설치됨)

- 기존 환경 (`.cursor/foundit2 개발 환경.md` 참조)에 다음 라이브러리들이 최신 호환 버전으로 설치되어 있어야 한다.
  ```
  pytorch-lightning
  opencv-python
  pandas
  albumentations
  mlflow 
  fire
  einops
  imutils
  imgaug
  pipe
  ```
  *주: `mlflow`와 `pipe`는 원본 코드 분석 후 필수가 아니라면 제외 가능.*

- **설치 명령어 (PowerShell):**
  ```powershell
  pip install pytorch-lightning opencv-python pandas albumentations mlflow fire einops imutils imgaug pipe
  ```

## 4. 상세 실행 계획

### 단계 0: `download_models.py` 실행 및 환경 준비 (필수 선행)

1.  **모델 및 설정 다운로드**: `Pets-Face-Recognition-main` 폴더에서 다음 명령어를 실행하여 필요한 모델 체크포인트와 설정 파일을 다운로드한다.
    ```powershell
    python download_models.py
    ```
    *   이 스크립트는 `https://zenodo.org/record/6761880/files/to_reproduce.zip?download=1` 에서 파일을 받아 `Pets-Face-Recognition-main/configs/` 폴더에 압축을 해제한다.
    *   주요 파일들은 `Pets-Face-Recognition-main/configs/to_reproduce/keypoint/` 경로에 위치하게 된다 (예: `keypoints_config.py`, `epoch=14.ckpt`).

### 단계 1: `Pets-Face-Recognition` 코드 및 모델 분석 (1-2일)

1.  **대상 파일 식별 및 분석 (다운로드된 파일 기준):**
    *   **설정 파일 분석**: `Pets-Face-Recognition-main/configs/to_reproduce/keypoint/keypoints_config.py` 파일을 분석하여 다음을 확정한다:
        *   **실제 사용된 모델 아키텍처**: `model()` 함수가 반환하는 모델 (예: `torchvision.models.detection.keypointrcnn_resnet50_fpn` 또는 `models.detection.mobile_net_v3_large_keypoint_rcnn` 등). **이 확인이 매우 중요함.**
        *   모델 파라미터, 입력 이미지 크기 (`min_size`, `max_size`).
        *   추론 시 적용할 이미지 전처리 방법 (`val_augmentation` 참고).
    *   **사전 학습된 모델 체크포인트**: `Pets-Face-Recognition-main/configs/to_reproduce/keypoint/epoch=14.ckpt`.
    *   **모델 로딩, 추론, 후처리 관련 코드**:
        *   `Pets-Face-Recognition-main/engine/keypoints_controller.py` 내 `KeyPointsController` 클래스 (특히 `__init__`, `validation_step`/`test_step`에서의 모델 호출, 결과 처리 로직).
        *   `Pets-Face-Recognition-main/eval_landmark.py` (체크포인트 로딩 및 `Trainer`를 통한 테스트 실행 예시).
        *   `Pets-Face-Recognition-main/score_landmark.py` (모델 출력(TSV)을 읽어 랜드마크 좌표를 추출하고 평가하는 방식, 특히 `Left eye`, `Right eye`, `Nose` 순서 및 픽셀 좌표 사용 확인).
2.  **핵심 로직 도출:**
    *   최종 확인된 Keypoint R-CNN 모델의 클래스 정의 및 초기화 방법.
    *   입력 이미지에 대한 필수 전처리 단계 (주로 `configs/to_reproduce/keypoint/keypoints_config.py`의 `val_augmentation` 참고).
    *   모델 추론 후 출력 형식: 3개의 랜드마크(Left eye, Right eye, Nose 순서 예상)에 대한 **픽셀 좌표** (`[x,y]`) 및 관련 바운딩 박스 좌표, 신뢰도 점수. (`score_landmark.py` 분석 결과, 모델은 별도의 변환 없이 직접 픽셀 좌표를 출력할 가능성이 높음).

### 단계 2: 얼굴/랜드마크 탐지 모듈 리팩토링 및 독립 테스트 (3-5일)

1.  **코드 이전 및 수정 (순수 PyTorch 기반으로):**
    *   단계 1에서 분석된 핵심 로직을 현재 프로젝트 (`clip-app/backend/`) 내 새로운 모듈 파일 (예: `pet_face_detector.py`)로 가져온다.
    *   **리팩토링 대상**:
        *   최종 확인된 모델 아키텍처 정의 (필요시 `Pets-Face-Recognition-main/models/detection/rcnn.py` 등 참고).
        *   `configs/to_reproduce/keypoint/keypoints_config.py`의 `val_augmentation`에 정의된 이미지 전처리 로직.
        *   `engine/keypoints_controller.py`의 `model_loss` 또는 그 내부의 `self.model` 호출 부분에 해당하는 실제 추론 로직.
        *   `eval_landmark.py`를 참고한 `epoch=14.ckpt` 가중치 로딩 로직 (`torch.load()` 및 `model.load_state_dict()`).
        *   `score_landmark.py`를 참고하여, 모델 출력을 받아 `{'Left eye': [x,y], 'Right eye': [x,y], 'Nose': [x,y]}` 형태의 픽셀 좌표 및 바운딩 박스 정보를 반환하는 후처리 로직.
    *   가져온 코드를 Python 3.12.9 및 설치된 최신 라이브러리(PyTorch 2.6.0 등) API에 맞게 수정한다.
    *   **`pytorch-lightning` 의존성 제거**: `KeyPointsController`, `LightningModule`, `Trainer` 관련 코드를 사용하지 않고, 독립적으로 작동하는 함수/클래스로 구현한다.
2.  **모델 가중치 로드**: 사전 학습된 Keypoint R-CNN 모델 가중치 (`epoch=14.ckpt`)를 수정된 모델 아키텍처에 로드하는 기능을 구현한다.
3.  **독립 테스트 스크립트 작성:**
    *   간단한 테스트 스크립트를 작성하여, 로컬 이미지 파일을 입력으로 `pet_face_detector.py` 모듈이 정상적으로 머리 바운딩 박스와 랜드마크 좌표를 출력하는지 검증한다.
    *   다양한 강아지/고양이 이미지로 테스트하여 정확도 및 안정성을 확인한다.

### 단계 3: 백엔드 시스템 통합 (2-3일)

1.  **`clip_service.py` (또는 관련 서비스 모듈) 수정:**
    *   Supabase Storage에 저장된 이미지 URL을 사용하여 이미지를 로드하고 **리팩토링된 `pet_face_detector.py` 모듈의 전처리 규격에 맞게** 처리한다.
2.  **API 응답 수정 (`app.py`):**
    *   기존 `/api/search_similar_pets` (또는 관련 검색 API) 응답에 추출된 얼굴 바운딩 박스 및 랜드마크 좌표 정보를 포함시킨다. (예: 각 결과 아이템에 `face_bbox: [x,y,w,h]`, `landmarks: {'Left eye': [x,y], 'Right eye': [x,y], 'Nose': [x,y]}` 추가)

### 단계 4: 프론트엔드 연동 및 시각화 (2-3일)

1.  **API 데이터 처리:** 프론트엔드에서 백엔드로부터 받은 얼굴/랜드마크 정보를 파싱한다.
2.  **시각화 구현:**
    *   검색 결과 이미지 위에 바운딩 박스 및 랜드마크를 오버레이하여 표시한다. (HTML5 Canvas 또는 SVG 활용)
    *   사용자가 얼굴 식별 정보를 통해 결과를 더 명확히 인지할 수 있도록 UI/UX를 개선한다.

## 5. 주요 위험 및 고려사항

-   **리팩토링 난이도 및 시간**: `Pets-Face-Recognition` 코드가 오래된 라이브러리 버전에 의존하고 `pytorch-lightning`을 깊게 사용할 경우, 코드 분석 및 수정에 예상보다 많은 시간이 소요될 수 있다. **순수 PyTorch로의 전환 작업에 집중한다.**
-   **모델 성능 및 호환성**: 리팩토링 과정에서 원본 모델의 성능이 저하되지 않도록 주의해야 한다. 또한, 특정 이미지나 조건에서 모델이 기대만큼 잘 작동하지 않을 수 있다.
-   **전처리 일관성**: **`configs/to_reproduce/keypoint/keypoints_config.py`의 `val_augmentation`**을 기준으로 리팩토링된 모듈의 전처리 방식이 일치해야 정확한 결과를 얻을 수 있다.
-   **모델 아키텍처 확인의 중요성**: **`download_models.py` 실행 후 `configs/to_reproduce/keypoint/keypoints_config.py` 내 `model()` 함수를 통해 실제 `epoch=14.ckpt` 체크포인트와 쌍을 이루는 모델 아키텍처를 반드시 최종 확인해야 한다.** 불일치 시 모델 로드 실패 또는 성능 저하 문제가 발생할 수 있다. (`keypointrcnn_resnet50_fpn`인지, `mobile_net_v3_large_keypoint_rcnn`인지, 또는 다른 커스텀 모델인지 명확히 해야 함).
-   **`KeyPointsController` 클래스 분석**: 실제 모델 추론, 전/후처리 로직의 상당 부분이 `Pets-Face-Recognition-main/engine/keypoints_controller.py`의 `KeyPointsController` 클래스 내에 구현되어 있으나, 리팩토링 시에는 **`pytorch-lightning` 요소들을 제거하고 핵심 알고리즘만 추출**해야 한다.
-   **대안 준비**: 만약 Keypoint R-CNN 통합이 기술적으로 매우 어렵거나 시간이 과도하게 소요될 경우, 차선책으로 YOLO 기반 객체 탐지(머리 바운딩 박스 수준)로 목표를 하향 조정할 준비도 염두에 둔다.

## 6. 검증 및 테스트

-   단위 테스트: 각 모듈(얼굴 탐지, API 연동)별 기능 테스트.
-   통합 테스트: 프론트엔드-백엔드 전체 시스템 연동 테스트.
-   사용성 테스트: 실제 다양한 반려동물 이미지로 얼굴 식별 기능의 정확성 및 유용성 검증.


# 개발해야될것


네, 터미널 출력을 확인했습니다.

"Pets-Face-Recognition 도입 최종 계획.md"의 3단계에서 언급된 추가 라이브러리들 (`pytorch-lightning`, `opencv-python`, `pandas`, `albumentations`, `mlflow`, `fire`, `einops`, `imutils`, `imgaug`, `pipe` 등)이 **성공적으로 설치된 것을 확인했습니다.**

이제 필요한 라이브러리가 모두 준비되었으므로, 계획의 다음 단계인 **"단계 1: Pets-Face-Recognition 코드 및 모델 분석"** 또는 필요한 경우 **"단계 2: 얼굴/랜드마크 탐지 모듈 리팩토링 및 독립 테스트"** 로 넘어갈 수 있습니다.

혹시 `download_models.py` 스크립트를 실행하여 모델 체크포인트(`epoch=14.ckpt`)를 다운로드하는 것을 먼저 진행할까요? 아니면 `engine/keypoints.py`의 `KeyPointsController` 클래스 분석부터 시작할까요?


# 현황


네, 알겠습니다. `data_25` 데이터셋 다운로드가 계속 실패하여 이 부분은 우선 건너뛰도록 하겠습니다.

이전에 제가 `download_models.py` 실행 후 `Pets-Face-Recognition-main/configs/to_reproduce/keypoint/keypoints_config.py` 파일 내용을 알려달라고 요청드렸던 것을 기억하고 계시는군요. (이전 대화 내용을 제가 정확히 기억하지 못할 수도 있습니다. 양해 부탁드립니다!)

`download_models.py` 스크립트는 성공적으로 실행되었으므로, 해당 설정 파일이 이제 사용 가능할 것입니다. 사용자님께서 언급하신 "실제 사용할 모델 아키텍처를 확정하고, 더 구체적인 리팩토링 계획을 진행"하기 위해 해당 파일의 내용을 파악하는 것이 좋겠습니다.

먼저, `download_models.py` 스크립트가 파일을 어떤 경로에 저장했는지 확인해 보겠습니다. 사용자님께서 말씀해주신 경로에 `Pets-Face-Recognition-main`이라는 디렉터리가 생성되었는지, 아니면 `configs` 디렉터리가 프로젝트 루트에 바로 생성되었는지 확인하기 위해 현재 작업 디렉터리의 내용을 살펴보겠습니다.
I will now list the contents of the current working directory to locate the downloaded model configuration files.


Ran tool
디렉터리 목록을 확인했습니다. `download_models.py` 실행 결과, 프로젝트 루트 디렉터리 바로 아래에 `configs/` 디렉터리가 생성된 것을 볼 수 있습니다. 사용자님께서 언급하신 `Pets-Face-Recognition-main`이라는 중간 디렉터리는 보이지 않습니다.

따라서 `keypoints_config.py` 파일의 경로는 `configs/to_reproduce/keypoint/keypoints_config.py` 일 것으로 예상됩니다.

이 파일을 읽어서 모델 아키텍처를 파악하고 리팩토링 계획에 대해 논의할까요?
I will now read the specified configuration file to understand the model architecture.


Read file: configs/to_reproduce/keypoint/keypoints_config.py
`configs/to_reproduce/keypoint/keypoints_config.py` 파일의 내용을 성공적으로 읽었습니다.

이 설정 파일은 `pytorch-lightning`을 사용하여 고양이와 개의 얼굴 및 주요 특징점(landmarks)을 탐지하는 `Keypoint R-CNN` 모델의 학습 및 평가 과정을 정의하고 있습니다.

주요 내용을 요약하면 다음과 같습니다:

*   **모델 아키텍처**:
    *   `torchvision.models.detection.keypointrcnn_resnet50_fpn` 모델을 사용합니다.
    *   사전 학습된 `ResNet50` 백본을 사용합니다.
    *   클래스 수(`num_classes`)는 2개 (아마도 배경 포함 객체), 주요 특징점 수(`num_keypoints`)는 3개 (눈, 코 등)로 설정되어 있습니다.
    *   이미지당 객체 탐지 수(`box_detections_per_img`)는 1로 설정되어 있습니다.
*   **데이터셋 및 증강**:
    *   기본적으로 `CatLMDDataset` (아마도 고양이 얼굴 특징점 데이터셋)을 사용합니다.
    *   학습 데이터는 80%, 검증 데이터는 20%로 분할합니다.
    *   `dogs_additional_dataset`와 `dogs_additional_dataset2`라는 추가적인 개 데이터셋(`../pets_datasets/data_25` 경로의 `pickle` 파일들)을 학습에 사용합니다. (이 부분은 `data_25` 다운로드를 건너뛰었기 때문에, 실제로 학습을 진행한다면 문제가 될 수 있습니다.)
    *   학습 시에는 `ColorJitter`, `RandomAdjustSharpness`, `RandomAutocontrast` 등의 이미지 증강 기법을 적용합니다.
*   **학습 파라미터**:
    *   에포크 수(`n_epochs`): 25
    *   학습 배치 크기(`train_batch_size`): 2
    *   옵티마이저: `Adam` (백본과 나머지 부분에 다른 learning rate 적용)
    *   스케줄러: `MultiStepLR`
*   **데이터 로더**:
    *   학습 시 `WeightedRandomSampler`를 사용하여 추가된 개 데이터셋에 더 높은 가중치(5배)를 부여합니다.
*   **로깅 및 실험 관리**:
    *   `mlflow`를 사용하여 실험 결과를 로깅합니다 (`mlruns` 디렉터리).
    *   실험 이름은 'LMD', 실행 이름은 'ResNet50 + eyes + nose + aug_combo 2 + rotate90 + updated bbox + (mini dogs v1+2 x5) '로 설정되어 있습니다.
*   **손실 함수**: 모델에서 출력되는 여러 손실 값들(`loss_classifier`, `loss_box_reg` 등)을 합산하여 사용합니다.

**리팩토링 계획 관련:**

이제 이 설정 파일의 내용을 바탕으로 어떤 부분에 대한 "리팩토링 계획"을 논의하고 싶으신가요? 예를 들어 다음과 같은 부분을 고려해 볼 수 있습니다:

1.  **코드 구조 개선**: 설정 파일 내의 함수나 클래스 정의 방식을 더 모듈화하거나 가독성을 높이는 방안.
2.  **모델 아키텍처 변경 또는 실험**: 다른 백본 모델 사용, 주요 특징점 수 변경, 하이퍼파라미터 최적화 등.
3.  **데이터 처리 파이프라인 개선**: 데이터 증강 방법 변경, 새로운 데이터셋 추가, 데이터 로딩 효율성 증대 등. (단, `data_25` 다운로드 문제가 해결되어야 합니다.)
4.  **Python 3.12 호환성 추가 점검**: 현재 설치된 최신 버전의 라이브러리들과 이 설정 파일의 코드가 완벽하게 호환되는지, 혹은 수정이 필요한 부분이 있는지 검토. (예: `pytorch-lightning`의 API 변경 사항 등)
5.  **특정 기능에 대한 집중 개선**: 예를 들어, 특정 클래스(고양이/개)에 대한 탐지 성능 향상, 특정 환경에서의 강인성 증대 등.

어떤 목표를 가지고 리팩토링을 진행하고 싶으신지, 혹은 이 설정 파일에서 특별히 주목하고 계신 부분이 있다면 알려주시면 더 구체적인 논의를 이어갈 수 있습니다.
