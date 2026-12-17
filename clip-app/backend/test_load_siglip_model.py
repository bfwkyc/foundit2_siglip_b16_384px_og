import traceback
import os # os 모듈 임포트 추가
import numpy as np # numpy 모듈 임포트 추가
import torch # torch 모듈 임포트 추가

try:
    from clip_service import CLIPService  # CLIPService 임포트
    print("CLIPService를 성공적으로 가져왔습니다.")

    print("CLIPService 객체 생성을 시도합니다...")
    clip_service = CLIPService() # CLIPService 객체 생성
    print(f"CLIPService 객체 생성 성공. 로드된 모델: {clip_service.model.__class__.__name__}, 사용 디바이스: {clip_service.device}")

    # --- 임베딩 생성 및 유사도 계산 테스트 추가 ---
    test_image_path = os.path.join(os.environ.get("LOCAL_IMAGE_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "Local images"), "api 1.jpg")  # 테스트 이미지 경로(LOCAL_IMAGE_DIR로 지정)
    test_text = "A photo of a dog" # 테스트 텍스트

    if not os.path.exists(test_image_path):
        print(f"오류: 테스트 이미지 파일 '{test_image_path}'을 찾을 수 없습니다.")
        print("CLIPService를 테스트하려면 해당 경로에 이미지 파일을 넣어주세요.")
    else:
        print(f"\n테스트 이미지: {test_image_path}")
        print(f"테스트 텍스트: '{test_text}'")

        # 이미지 임베딩 생성
        print("이미지 임베딩 생성을 시도합니다...")
        image_embedding = clip_service.generate_image_embedding(test_image_path)
        if image_embedding is not None:
            print(f"이미지 임베딩 생성 성공. 차원: {image_embedding.shape}")
            # print(f"이미지 임베딩 (처음 5개 요소): {image_embedding[:5]}") # 디버깅용
        else:
            print("이미지 임베딩 생성 실패.")

        # 텍스트 임베딩 생성
        print("텍스트 임베딩 생성을 시도합니다...")
        text_embedding = clip_service.generate_text_embedding(test_text)
        if text_embedding is not None:
            print(f"텍스트 임베딩 생성 성공. 차원: {text_embedding.shape}")
            # print(f"텍스트 임베딩 (처음 5개 요소): {text_embedding[:5]}") # 디버깅용
        else:
            print("텍스트 임베딩 생성 실패.")

        # 임베딩 유사도 계산 (두 임베딩이 모두 성공적으로 생성된 경우)
        if image_embedding is not None and text_embedding is not None:
            print("\n임베딩 유사도 계산을 시도합니다...")
            # 코사인 유사도 계산 (NumPy 사용)
            # 임베딩은 이미 generate_*_embedding 함수 내에서 L2 정규화되었습니다.
            # 따라서 내적(dot product)이 코사인 유사도와 같습니다.
            similarity = np.dot(image_embedding, text_embedding)
            print(f"이미지-텍스트 임베딩 유사도: {similarity:.4f}")
        else:
            print("임베딩 생성 실패로 유사도 계산을 건너뜁니다.")

    print("\n기본 테스트 완료.")
    # --- 테스트 추가 종료 ---

except ImportError as e:
    print("오류: 'clip_service' 또는 그 의존성 중 하나를 가져오는 데 실패했습니다.")
    print(f"세부 정보: {e}")
    print("자세한 오류:")
    traceback.print_exc()
    print("\n환경에 라이브러리가 설치되어 있는지, 또는 경로 문제가 없는지 확인하십시오.")
except Exception as e:
    print(f"CLIPService 객체 생성 중 예상치 못한 오류 발생: {e}")
    print("자세한 오류:")
    traceback.print_exc()
    print("네트워크 문제, 잘못된 모델 이름 또는 모델을 찾을 수 없는 등 다양한 원인이 있을 수 있습니다.") 