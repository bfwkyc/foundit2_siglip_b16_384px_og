import os
import requests
import tempfile
from PIL import Image
from io import BytesIO
import json
from dotenv import load_dotenv
from clip_service import clip_service
import random

# 환경 변수 로드
load_dotenv()

# 데이터셋 경로 상수
DATASET_DIR = "dataset-iiit-pet"
IMAGES_DIR = os.path.join(DATASET_DIR, "images")
ANNOTATIONS_DIR = os.path.join(DATASET_DIR, "annotations")
LIST_FILE = os.path.join(ANNOTATIONS_DIR, "list.txt")

# 품종명을 저장할 딕셔너리 (ID -> 품종명)
BREED_MAP = {}

def get_local_image_path(image_name):
    """로컬 이미지 파일 경로 반환"""
    return os.path.join(IMAGES_DIR, f"{image_name}.jpg")

def extract_breed_name(image_name):
    """이미지 파일명에서 품종명 추출"""
    # 이미지 파일명 형식: 품종명_숫자
    breed_parts = image_name.split('_')[:-1]  # 마지막 숫자 부분 제외
    breed_name = ' '.join(breed_parts)
    # 첫 글자가 대문자인 경우 고양이, 소문자인 경우 개
    pet_type = "Cat" if image_name[0].isupper() else "Dog"
    # 언더스코어를 공백으로 바꾸고 각 단어의 첫 글자를 대문자로 변환
    formatted_breed = ' '.join(word.capitalize() for word in breed_name.split('_'))
    return f"{formatted_breed} ({pet_type})"

def load_breed_mappings():
    """list.txt 파일에서 품종 매핑 정보 로드"""
    global BREED_MAP
    
    if not os.path.exists(LIST_FILE):
        print(f"오류: {LIST_FILE} 파일을 찾을 수 없습니다.")
        return False
    
    try:
        with open(LIST_FILE, 'r') as f:
            # 주석 라인 건너뛰기
            lines = [line.strip() for line in f if not line.startswith('#')]
            
            for line in lines:
                parts = line.split()
                if len(parts) >= 2:
                    image_name = parts[0]
                    class_id = int(parts[1])
                    species_id = int(parts[2])  # 1: 고양이, 2: 개
                    breed_id = int(parts[3])
                    
                    # 품종명 추출
                    breed_name = extract_breed_name(image_name)
                    
                    # 클래스 ID를 키로 품종명 저장
                    if class_id not in BREED_MAP:
                        BREED_MAP[class_id] = breed_name
        
        print(f"품종 매핑 {len(BREED_MAP)}개 로드 완료")
        return True
    except Exception as e:
        print(f"품종 매핑 로드 중 오류 발생: {e}")
        return False

def get_random_samples(count=10):
    """데이터셋에서 무작위 샘플 선택"""
    if not os.path.exists(LIST_FILE):
        print(f"오류: {LIST_FILE} 파일을 찾을 수 없습니다.")
        return []
    
    try:
        with open(LIST_FILE, 'r') as f:
            # 주석 라인 건너뛰기
            lines = [line.strip() for line in f if not line.startswith('#')]
            
            # 무작위 샘플 선택
            selected_samples = random.sample(lines, min(count, len(lines)))
            
            sample_data = []
            for sample in selected_samples:
                parts = sample.split()
                if len(parts) >= 2:
                    image_name = parts[0]
                    class_id = int(parts[1])
                    
                    # 품종명 가져오기 (또는 매핑에서 찾기)
                    breed_name = BREED_MAP.get(class_id, extract_breed_name(image_name))
                    
                    # 이미지 경로
                    image_path = get_local_image_path(image_name)
                    
                    # 특징 색상 등은 임의로 생성 (실제로는 개별 이미지 분석 필요)
                    if "Cat" in breed_name:
                        features = "동그란 눈, 날렵한 몸매"
                        colors = ["검은색", "흰색", "회색", "갈색", "주황색", "삼색"]
                    else:  # Dog
                        features = "충성스러운 눈빛, 튼튼한 다리"
                        colors = ["갈색", "검은색", "흰색", "황갈색", "회색", "얼룩"]
                    
                    color = random.choice(colors)
                    
                    if os.path.exists(image_path):
                        sample_data.append({
                            "image_name": image_name,
                            "image_path": image_path,
                            "breed": breed_name,
                            "color": color,
                            "features": features
                        })
            
            return sample_data
    except Exception as e:
        print(f"샘플 선택 중 오류 발생: {e}")
        return []

def load_sample_data(sample_count=10):
    """샘플 데이터 로드 및 Supabase에 임베딩 저장"""
    print("품종 매핑 로드 중...")
    if not load_breed_mappings():
        print("품종 매핑 로드 실패. 진행할 수 없습니다.")
        return 0
    
    print(f"랜덤 샘플 {sample_count}개 선택 중...")
    samples = get_random_samples(sample_count)
    
    if not samples:
        print("샘플 선택 실패. 진행할 수 없습니다.")
        return 0
    
    print(f"{len(samples)}개 샘플 로드 완료. 임베딩 생성 및 저장 시작...")
    
    success_count = 0
    
    for idx, sample in enumerate(samples):
        print(f"\n처리 중: {idx+1}/{len(samples)} - {sample['breed']}")
        
        try:
            # 이미지 임베딩 생성
            image_embedding = clip_service.generate_image_embedding(sample['image_path'])
            
            # 텍스트 설명 생성
            text_description = f"{sample['breed']}. {sample['color']}. {sample['features']}"
            text_embedding = clip_service.generate_text_embedding(text_description)
            
            # 임베딩 결합
            combined_embedding = clip_service.combine_embeddings(
                image_embedding, 
                text_embedding
            )
            
            # Supabase에 저장
            result = clip_service.store_embedding(
                image_path=sample['image_path'],
                breed=sample['breed'],
                color=sample['color'],
                features=sample['features'],
                embedding=combined_embedding
            )
            
            print(f"저장 성공: {sample['breed']}")
            success_count += 1
            
        except Exception as e:
            print(f"처리 실패: {e}")
    
    print(f"\n처리 완료: {success_count}/{len(samples)} 개 이미지 저장됨")
    return success_count

def test_search():
    """샘플 검색 테스트"""
    print("\n검색 테스트 시작...")
    
    # 품종 매핑 로드
    if not load_breed_mappings():
        print("품종 매핑 로드 실패. 진행할 수 없습니다.")
        return
    
    # 무작위 샘플 가져오기
    samples = get_random_samples(1)
    if not samples:
        print("테스트 샘플 선택 실패. 진행할 수 없습니다.")
        return
    
    test_sample = samples[0]
    test_image_path = test_sample['image_path']
    test_text = f"{test_sample['breed']} {test_sample['color']}"
    
    try:
        # 이미지와 텍스트로 검색
        results = clip_service.search_by_image_and_text(
            image_path=test_image_path,
            text_query=test_text,
            alpha=0.6,
            match_count=5
        )
        
        # 결과 출력
        print(f"\n검색 결과: {len(results)} 개 항목 발견")
        for idx, item in enumerate(results):
            print(f"\n결과 {idx+1}:")
            print(f"품종: {item['breed']}")
            print(f"색상: {item['color']}")
            print(f"특징: {item['features']}")
            print(f"유사도: {item['similarity']:.4f}")
    
    except Exception as e:
        print(f"검색 중 오류 발생: {e}")

if __name__ == "__main__":
    print("===== 샘플 데이터 로더 =====")
    
    # 샘플 데이터 로드
    success = load_sample_data(sample_count=10)
    
    if success > 0:
        # 검색 테스트
        test_search()
    else:
        print("샘플 데이터 로드 실패. 검색 테스트를 건너뜁니다.")

