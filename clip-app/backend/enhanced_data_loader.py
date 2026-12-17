import os
import random
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
import argparse
from dotenv import load_dotenv
from clip_service import clip_service

# 환경 변수 로드
load_dotenv()

# 데이터셋 경로 상수
DATASET_DIR = "dataset-iiit-pet"
IMAGES_DIR = os.path.join(DATASET_DIR, "images")
ANNOTATIONS_DIR = os.path.join(DATASET_DIR, "annotations")
LIST_FILE = os.path.join(ANNOTATIONS_DIR, "list.txt")
TRIMAP_DIR = os.path.join(ANNOTATIONS_DIR, "trimaps")
XML_DIR = os.path.join(ANNOTATIONS_DIR, "xmls")
LOCAL_IMAGES_DIR = os.environ.get("LOCAL_IMAGE_DIR") or "Local images"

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

def zero_shot_classify(image_embedding, categories, templates, threshold=0.18):
    """제로샷 분류 수행"""
    # 앙상블 프롬프트 기법 적용
    best_similarity = -1
    best_category = categories[0]  # 기본값
    
    for category in categories:
        category_similarities = []
        
        # 다양한 프롬프트 템플릿 사용
        for template in templates:
            prompt = template.format(category)
            text_embedding = clip_service.generate_text_embedding(prompt)
            
            # 코사인 유사도 계산
            similarity = np.dot(image_embedding, text_embedding) / (
                np.linalg.norm(image_embedding) * np.linalg.norm(text_embedding)
            )
            category_similarities.append(similarity)
        
        # 해당 카테고리의 평균 유사도
        avg_similarity = np.mean(category_similarities)
        
        if avg_similarity > best_similarity:
            best_similarity = avg_similarity
            best_category = category
    
    # 임계값 확인 - 낮은 신뢰도는 '알 수 없음'으로 처리
    if best_similarity < threshold:
        return "알 수 없음"
    
    return best_category

def zero_shot_classify_multiple(image_embedding, categories, templates, top_k=2, threshold=0.18):
    """다중 특성 제로샷 분류 수행"""
    similarities = []
    
    for category in categories:
        category_similarities = []
        
        for template in templates:
            prompt = template.format(category)
            text_embedding = clip_service.generate_text_embedding(prompt)
            
            similarity = np.dot(image_embedding, text_embedding) / (
                np.linalg.norm(image_embedding) * np.linalg.norm(text_embedding)
            )
            category_similarities.append(similarity)
        
        avg_similarity = np.mean(category_similarities)
        similarities.append((category, avg_similarity))
    
    # 유사도 기준 내림차순 정렬
    similarities.sort(key=lambda x: x[1], reverse=True)
    
    # 임계값 이상 & 상위 top_k개 특성만 선택
    selected_features = [feat for feat, sim in similarities[:top_k] if sim >= threshold]
    
    # 결과가 없으면 기본값 반환
    if not selected_features:
        return ["일반적인"]
    
    return selected_features

def analyze_local_image_with_clip(image_path):
    """CLIP을 사용하여 로컬 이미지 분석 (계층적 분류 적용)"""
    # 이미지 임베딩 생성
    image_embedding = clip_service.generate_image_embedding(image_path)

    # --- 1단계: 동물 종류 판별 (개/고양이) --- 수정: 이진 분류 적용 & 템플릿 확장
    animal_type_categories = ["dog", "cat"] # "other animal" 제거
    animal_type_templates = [
        "a photo of a {}", 
        "this is a {}", 
        "this animal is a {}"
    ]
    # animal_type_ko_map 정의 (1단계 결과 매핑용)
    animal_type_ko_map = {
        "dog": "강아지", "cat": "고양이", 
        # "other animal": "기타 동물", # 제거
        "알 수 없음": "알 수 없음" # 임계값 미달 시 사용
    }
    animal_type_en = zero_shot_classify(
        image_embedding,
        categories=animal_type_categories,
        templates=animal_type_templates,
        threshold=0.15  # 동물 종류 분류에만 0.15 임계값 적용
    )
    
    # 동물 종류 한국어 변환
    # 이제 'dog' 또는 'cat' 이외의 결과는 임계값 미달로 '알 수 없음'이 됨
    animal_type_ko = animal_type_ko_map.get(animal_type_en, "알 수 없음")

    # --- 1.5단계: 연령대 판별 (1단계 결과에 따라) ---
    age_group_en = "adult"  # 기본값은 성체
    # 1단계에서 'dog' 또는 'cat'으로 분류된 경우에만 연령대 판별 시도
    if animal_type_en == "dog":
        age_categories = ["puppy", "adult dog"]
        age_templates = [
            "a photo of a {}", "this is a {}", "this animal is a {}", 
            "a young {}", "a baby {}", "a very young {}"  # 개선된 프롬프트 추가
        ]
        age_result = zero_shot_classify(
            image_embedding,
            categories=age_categories,
            templates=age_templates
        )
        if age_result != "알 수 없음":
            age_group_en = "puppy" if age_result == "puppy" else "adult"
    elif animal_type_en == "cat":
        age_categories = ["kitten", "adult cat"]
        age_templates = [
            "a photo of a {}", "this is a {}", "this animal is a {}", 
            "a young {}", "a baby {}", "a very young {}"  # 개선된 프롬프트 추가
        ]
        age_result = zero_shot_classify(
            image_embedding,
            categories=age_categories,
            templates=age_templates
        )
        if age_result != "알 수 없음":
            # 고양이의 경우 kitten 판별 결과를 puppy로 통일하여 저장 (DB 컬럼 일관성)
            age_group_en = "puppy" if age_result == "kitten" else "adult"

    # --- 2단계: 품종 판별 (1단계 결과에 따라) ---
    breed_en = animal_type_en # 기본값은 1단계 결과
    # 1단계에서 'dog' 또는 'cat'으로 분류된 경우에만 품종 판별 시도
    if animal_type_en == "dog":
        # 강아지 품종 카테고리 (Oxford 전체 + 주요 + 믹스)
        dog_breed_categories = [
            "affenpinscher",
            "afghan hound",
            "airedale terrier",
            "akita inu",
            "alaskan malamute",
            "american akita",
            "american bulldog",
            "american bully",
            "american cocker spaniel",
            "american eskimo dog",
            "american pit bull terrier",
            "american staffordshire terrier",
            "anatolian shepherd dog",
            "australian cattle dog",
            "australian kelpie",
            "australian shepherd dog",
            "australian silky terrier",
            "azawakh",
            "basenji",
            "basset hound",
            "beagle",
            "bearded collie",
            "bedlington terrier",
            "belgian griffon",
            "belgian malinois",
            "belgian sheepdog", # Groenendael
            "belgian shepherd dog (laekenois)",
            "belgian tervuren",
            "bernese mountain dog",
            "bichon frise",
            "black russian terrier",
            "bolognese",
            "border collie",
            "borzoi",
            "boston terrier",
            "bouvier des flandres",
            "boxer",
            "brittany",
            "brussels griffon",
            "bull terrier",
            "bulldog",
            "cairn terrier",
            "cane corso",
            "cardigan welsh corgi",
            "cavalier king charles spaniel",
            "central asian shepherd dog",
            "chow chow",
            "clumber spaniel", # Oxford 추가
            "cockapoo",
            "coton de tulear",
            "dalmatian",
            "dandie dinmont terrier",
            "dobermann pinscher",
            "dogo argentino",
            "donggyeongi",
            "english cocker spaniel",
            "english pointer",
            "english setter",
            "english springer spaniel",
            "english toy spaniel", # Oxford 추가
            "fila brasileiro",
            "flat-coated retriever",
            "fox terrier (smooth)",
            "fox terrier (wire)",
            "french bulldog",
            "german shepherd dog",
            "german shorthaired pointer",
            "german wirehaired pointer",
            "giant schnauzer",
            "golden retriever",
            "gordon setter",
            "great dane",
            "great pyrenees",
            "greyhound",
            "havanese",
            "irish red and white setter",
            "irish setter",
            "irish soft coated wheaten terrier",
            "irish wolfhound",
            "italian greyhound",
            "jack russell terrier",
            "jagdterrier",
            "japanese chin",
            "japanese spitz",
            "jeju dog",
            "jindo dog",
            "kai ken",
            "kangal shepherd dog",
            "karelian bear dog",
            "keeshond", # Oxford 추가
            "kerry blue terrier",
            "kishu ken",
            "kleinspitz",
            "komondor", # Oxford 추가
            "labrador retriever",
            "lagotto romagnolo",
            "lakeland terrier",
            "leonberger", # Oxford 추가
            "lhasa apso",
            "maltese",
            "manchester terrier",
            "mastiff", # English Mastiff
            "medium poodle",
            "miniature bull terrier",
            "miniature dachshund",
            "miniature pinscher",
            "miniature poodle",
            "miniature schnauzer",
            "mittel spitz",
            "mixed dog",
            "neapolitan mastiff",
            "newfoundland",
            "norfolk terrier",
            "norwich terrier",
            "old english sheepdog",
            "olde english bulldogge",
            "papillon",
            "parson russell terrier",
            "patterdale terrier",
            "pekingese",
            "pembroke welsh corgi",
            "petit basset griffon vendéen",
            "phalène",
            "pharaoh hound",
            "plott hound",
            "pomeranian",
            "portuguese water dog",
            "presa canario",
            "pug",
            "puli",
            "pungsan dog",
            "rabbit dachshund",
            "rhodesian ridgeback",
            "rottweiler",
            "rough collie",
            "russian toy",
            "saint bernard",
            "saluki",
            "samoyed",
            "sapsali",
            "schipperke",
            "scottish deerhound",
            "scottish terrier",
            "sealyham terrier",
            "shar-pei",
            "shetland sheepdog",
            "shiba inu",
            "shih tzu",
            "shikoku",
            "siberian husky",
            "siberian laika",
            "sloughi",
            "smooth collie",
            "staffordshire bull terrier",
            "standard dachshund",
            "standard poodle",
            "standard schnauzer",
            "sussex spaniel", # Oxford 추가
            "tibetan mastiff",
            "tibetan terrier", # Oxford 추가
            "tosa inu",
            "toy manchester terrier",
            "vizsla",
            "weimaraner",
            "welsh springer spaniel",
            "welsh terrier",
            "west highland white terrier",
            "whippet",
            "white swiss shepherd dog",
            "yakutian laika",
            "yorkshire terrier"
        ]
        breed_templates = [
            "a photo of a {} dog", "this is a {} dog", "an image of a {}", "a {} breed dog"
        ]
        breed_en = zero_shot_classify(
            image_embedding,
            categories=dog_breed_categories,
            templates=breed_templates
        )
    elif animal_type_en == "cat":
        # 고양이 품종 카테고리 (Oxford + 주요 + 믹스)
        cat_breed_categories = [
            "mixed cat", "domestic shorthair cat", "domestic longhair cat",
            "korean shorthair", "abyssinian", "bengal", "birman", "bombay",
            "british shorthair", "egyptian mau", "maine coon", "persian",
            "ragdoll", "russian blue", "siamese", "sphynx"
            # 실제 적용 시 Oxford 고양이 품종 전체 포함 권장
        ]
        breed_templates = [
            "a photo of a {} cat", "this is a {} cat", "an image of a {}", "a {} breed cat"
        ]
        breed_en = zero_shot_classify(
            image_embedding,
            categories=cat_breed_categories,
            templates=breed_templates
        )

    # --- 3단계: 색상 분석 (영어) --- 수정: 카테고리 단순화 및 템플릿 개선
    color_categories = ["Black", "White", "Brown", "Gray", "Cream", "Orange", "Bicolor", "Tricolor", "Tabby", "mixed color"] # tricolor, tabby, spotted 제거
    color_templates = [
        # "the color of the animal is {}", # 제거 또는 주석 처리 고려
        # "this animal's fur is {}", # 제거 또는 주석 처리 고려
        # "the animal's primary color is {}", # 제거 또는 주석 처리 고려
        "a photo of a {} animal", # 수정: 더 직접적인 표현
        "an animal with {} fur", # 수정: 털 색상 명시
        "this is a {} colored animal" # 추가: 색상 직접 명시
        # "what is the color of this animal? {}" # 제거 또는 주석 처리 고려 (질문형)
    ]
    color_en = zero_shot_classify(
        image_embedding,
        categories=color_categories,
        templates=color_templates, # 수정된 템플릿 사용
        threshold=0.15 # 색상 분석에만 0.15 임계값 적용
    )

    # --- 4단계: 특징 분석 (영어, 객관적 기준 - 분리) --- 삭제됨 ---
    # # 크기 분석 (삭제)
    # size_categories = ["large size", "small size"]
    # size_templates = [
    #     "an animal that is {}", "a photo of a {} animal", "this animal's size is {}", "size: {}"
    # ]
    # size_en = zero_shot_classify(
    #     image_embedding,
    #     categories=size_categories,
    #     templates=size_templates
    # )
    # 
    # # 털 길이 분석 (삭제)
    # hair_categories = ["long hair", "short hair"]
    # hair_templates = [
    #     "an animal with {}", "a photo of an animal with {}", "this animal has {} hair", "hair: {}"
    # ]
    # hair_en = zero_shot_classify(
    #     image_embedding,
    #     categories=hair_categories,
    #     templates=hair_templates
    # )
    # 
    # # 분석 결과 리스트 (알 수 없음 제외) (삭제)
    # features_en = [f for f in [size_en, hair_en] if f != "알 수 없음"]
    # # 특징이 하나도 없는 경우 '일반적인' 추가 (삭제)
    # if not features_en:
    #     features_en = ["일반적인"]

    # --- 결과 표시 형식은 한국어로 유지 ---
    # 최종 분류 결과(breed_en)를 한국어로 매핑 (2단계 결과 포함)
    final_breed_ko_map = {
        # 1단계 결과 매핑 (수정)
        "dog": "강아지", "cat": "고양이", 
        # "other animal": "기타 동물", # 제거
        # 2단계 강아지 품종 매핑 (Oxford + 추가)
        "affenpinscher": "아펜핀셔",
        "afghan hound": "아프간 하운드",
        "airedale terrier": "에어데일 테리어",
        "akita inu": "아키타견",
        "alaskan malamute": "알래스칸 말라뮤트",
        "american akita": "아메리칸 아키타",
        "american bulldog": "아메리칸 불도그", 
        "american bully": "아메리칸 불리",
        "american cocker spaniel": "아메리칸 코커 스패니얼", 
        "american eskimo dog": "아메리칸 에스키모 도그",
        "american pit bull terrier": "아메리칸 핏불 테리어",
        "american staffordshire terrier": "아메리칸 스태퍼드셔 테리어",
        "anatolian shepherd dog": "아나톨리안 셰퍼드 도그",
        "australian cattle dog": "오스트레일리안 캐틀 도그",
        "australian kelpie": "오스트레일리안 켈피",
        "australian shepherd dog": "오스트레일리안 셰퍼드 도그",
        "australian silky terrier": "오스트레일리안 실키 테리어",
        "azawakh": "아자와크",
        "basenji": "바센지",
        "basset hound": "바셋 하운드", 
        "beagle": "비글", 
        "bearded collie": "비어디드 콜리",
        "bedlington terrier": "베들링턴 테리어",
        "belgian griffon": "벨지안 그리폰",
        "belgian malinois": "벨지안 말리노이즈",
        "belgian sheepdog": "벨지안 쉽독", # Groenendael
        "belgian shepherd dog (laekenois)": "벨지안 셰퍼드 독 (레케노이즈)",
        "belgian tervuren": "벨지안 테뷰런",
        "bernese mountain dog": "버니즈 마운틴 도그",
        "bichon frise": "비숑 프리제",
        "black russian terrier": "블랙 러시안 테리어",
        "bolognese": "볼로니즈",
        "border collie": "보더 콜리",
        "borzoi": "보르조이",
        "boston terrier": "보스턴 테리어",
        "bouvier des flandres": "부비에 데 플랑드르",
        "boxer": "복서", 
        "brittany": "브리타니",
        "brussels griffon": "브뤼셀 그리폰",
        "bull terrier": "불 테리어",
        "bulldog": "불도그", 
        "cairn terrier": "케언 테리어",
        "cane corso": "케인 코르소",
        "cardigan welsh corgi": "카디건 웰시 코기",
        "cavalier king charles spaniel": "캐벌리어 킹 찰스 스패니얼",
        "central asian shepherd dog": "중앙아시아 셰퍼드 도그",
        "chihuahua": "치와와", 
        "chow chow": "차우차우",
        "clumber spaniel": "클럼버 스패니얼", 
        "cockapoo": "코카푸",
        "coton de tulear": "코튼 드 툴레아",
        "dalmatian": "달마시안",
        "dandie dinmont terrier": "댄디 딘몬트 테리어",
        "dobermann pinscher": "도베르만 핀셔",
        "dogo argentino": "도고 아르헨티노",
        "donggyeongi": "동경이",
        "english cocker spaniel": "잉글리시 코커 스패니얼", 
        "english pointer": "잉글리시 포인터",
        "english setter": "잉글리시 세터", 
        "english springer spaniel": "잉글리시 스프링거 스패니얼",
        "english toy spaniel": "잉글리시 토이 스패니얼", 
        "fila brasileiro": "필라 브라질레이로",
        "flat-coated retriever": "플랫 코티드 리트리버",
        "fox terrier (smooth)": "폭스 테리어 (스무스)",
        "fox terrier (wire)": "폭스 테리어 (와이어)",
        "french bulldog": "프렌치 불도그",
        "german shepherd dog": "저먼 셰퍼드 독",
        "german shorthaired pointer": "저먼 쇼트헤어드 포인터",
        "german wirehaired pointer": "저먼 와이어헤어드 포인터",
        "giant schnauzer": "자이언트 슈나우저",
        "golden retriever": "골든 리트리버", 
        "gordon setter": "고든 세터",
        "great dane": "그레이트 데인",
        "great pyrenees": "그레이트 피레니즈", 
        "greyhound": "그레이하운드",
        "havanese": "하바니즈", 
        "irish red and white setter": "아이리시 레드 앤 화이트 세터",
        "irish setter": "아이리시 세터",
        "irish soft coated wheaten terrier": "아이리시 소프트 코티드 휘튼 테리어",
        "irish wolfhound": "아이리시 울프하운드",
        "italian greyhound": "이탈리안 그레이하운드",
        "jack russell terrier": "잭 러셀 테리어",
        "jagdterrier": "야크트테리어",
        "japanese chin": "재패니즈 친", 
        "japanese spitz": "제페니즈 스피츠",
        "jeju dog": "제주개",
        "jindo dog": "진돗개",
        "kai ken": "카이 켄",
        "kangal shepherd dog": "캉갈 셰퍼드 도그",
        "karelian bear dog": "카렐리안 베어 도그",
        "keeshond": "키스혼드", 
        "kerry blue terrier": "케리 블루 테리어",
        "kishu ken": "기슈 켄",
        "kleinspitz": "클라인스피츠",
        "komondor": "코몬도르", 
        "labrador retriever": "라브라도 리트리버", 
        "lagotto romagnolo": "라고토 로마뇰로",
        "lakeland terrier": "레이클랜드 테리어",
        "leonberger": "레온베르거", 
        "lhasa apso": "라사 압소",
        "maltese": "말티즈", 
        "manchester terrier": "맨체스터 테리어",
        "mastiff": "마스티프", # English Mastiff
        "medium poodle": "미디엄 푸들",
        "miniature bull terrier": "미니어처 불 테리어",
        "miniature dachshund": "미니어처 닥스훈트",
        "miniature pinscher": "미니어처 핀셔", 
        "miniature poodle": "미니어처 푸들",
        "miniature schnauzer": "미니어처 슈나우저",
        "mittel spitz": "미텔 스피츠",
        "mixed dog": "믹스견", 
        "neapolitan mastiff": "네오폴리탄 마스티프",
        "newfoundland": "뉴펀들랜드", 
        "norfolk terrier": "노퍽 테리어",
        "norwich terrier": "노리치 테리어",
        "old english sheepdog": "올드 잉글리시 쉽독",
        "olde english bulldogge": "올드 잉글리시 불독",
        "papillon": "파피용",
        "parson russell terrier": "파슨 러셀 테리어",
        "patterdale terrier": "패터데일 테리어",
        "pekingese": "페키니즈",
        "pembroke welsh corgi": "펨브록 웰시 코기",
        "petit basset griffon vendéen": "쁘띠 바셋 그리퐁 방댕",
        "phalène": "팔렌",
        "pharaoh hound": "파라오 하운드",
        "plott hound": "플롯 하운드",
        "pomeranian": "포메라니안", 
        "portuguese water dog": "포르투갈 워터 도그",
        "presa canario": "프레사 카나리오",
        "pug": "퍼그", 
        "puli": "풀리",
        "pungsan dog": "풍산개",
        "rabbit dachshund": "래빗 닥스훈트",
        "rhodesian ridgeback": "로디지안 리지백",
        "rottweiler": "로트와일러",
        "rough collie": "러프 콜리",
        "russian toy": "러시안 토이",
        "saint bernard": "세인트 버나드", 
        "saluki": "살루키",
        "samoyed": "사모예드", 
        "sapsali": "삽살개",
        "schipperke": "스키퍼키",
        "scottish deerhound": "스코티시 디어하운드",
        "scottish terrier": "스코티시 테리어", 
        "sealyham terrier": "실리햄 테리어",
        "shar-pei": "샤페이",
        "shetland sheepdog": "셰틀랜드 쉽독",
        "shiba inu": "시바견", 
        "shih tzu": "시츄", 
        "shikoku": "시코쿠",
        "siberian husky": "시베리안 허스키", 
        "siberian laika": "시베리안 라이카",
        "sloughi": "슬루기",
        "smooth collie": "스무스 콜리",
        "staffordshire bull terrier": "스태퍼드셔 불 테리어", 
        "standard dachshund": "스탠다드 닥스훈트",
        "standard poodle": "스탠다드 푸들",
        "standard schnauzer": "스탠다드 슈나우저",
        "sussex spaniel": "서식스 스패니얼", 
        "tibetan mastiff": "티베탄 마스티프",
        "tibetan terrier": "티베탄 테리어", 
        "tosa inu": "토사견",
        "toy manchester terrier": "토이 맨체스터 테리어",
        "vizsla": "비즐라",
        "weimaraner": "와이마라너",
        "welsh springer spaniel": "웰시 스프링거 스패니얼",
        "welsh terrier": "웰시 테리어",
        "west highland white terrier": "웨스트 하이랜드 화이트 테리어",
        "whippet": "휘핏",
        "white swiss shepherd dog": "화이트 스위스 셰퍼드 도그",
        "yakutian laika": "야쿠티안 라이카",
        "yorkshire terrier": "요크셔 테리어", 
        # 2단계 고양이 품종 매핑
        "mixed cat": "믹스묘", "domestic shorthair cat": "도메스틱 숏헤어",
        "domestic longhair cat": "도메스틱 롱헤어", "korean shorthair": "코리안 숏헤어",
        "abyssinian": "아비시니안", "bengal": "벵갈", "birman": "버만", "bombay": "봄베이",
        "british shorthair": "브리티시 숏헤어", "egyptian mau": "이집션 마우", "maine coon": "메인쿤",
        "persian": "페르시안", "ragdoll": "랙돌", "russian blue": "러시안 블루", "siamese": "샴",
        "sphynx": "스핑크스",
        # 공통
        "알 수 없음": "알 수 없음"
    }
    # breed_en (최종 품종 분류 결과)를 한국어로 변환.
    # 매핑에 없거나 1단계 결과가 '알 수 없음'이면 최종 결과도 '알 수 없음'으로 처리
    if animal_type_en == "알 수 없음":
        final_classification_ko = "알 수 없음"
    else:
        # 1단계는 통과했으므로, breed_en 결과를 매핑하되, 실패하면 1단계 결과(강아지/고양이)로 대체
        final_classification_ko = final_breed_ko_map.get(breed_en, animal_type_ko_map.get(animal_type_en, "알 수 없음"))

    # 색상 영어 -> 한국어 매핑
    color_map_ko = {
        "Black": "검은색", "White": "흰색", "Brown": "갈색", "Gray": "회색",
        "Cream": "크림색", "Orange": "주황색", "Bicolor": "이색 (점박이)", "Tricolor": "삼색", "Tabby": "태비",
        "mixed color": "복합색", "알 수 없음": "알 수 없음"
    }
    color_ko = color_map_ko.get(color_en, color_en)

    # 특징 영어 -> 한국어 매핑 (삭제됨)
    # feature_map_ko = {
    #     "large size": "대형", "small size": "소형",
    #     "long hair": "장모", "short hair": "단모",
    #     "일반적인": "일반적인"
    # }
    # features_ko_list = [feature_map_ko.get(f, f) for f in features_en] # 삭제
    # features_ko = ", ".join(features_ko_list) # 삭제
    features_ko = None # 특징 분석 로직 삭제로 None 또는 기본값 설정

    # 연령대 영어 -> 한국어 매핑
    age_group_ko_map = {
        "puppy": "새끼", "adult": "성체"
    }
    age_group_ko = age_group_ko_map.get(age_group_en, "성체")

    return {
        "breed": final_classification_ko,
        "color": color_ko,
        "features": features_ko, # 이제 None 또는 기본값이 됨
        "source": "local",
        "age_group": age_group_ko,
        "animal_type": animal_type_ko  # 동물 종류 추가 (이제 '알 수 없음' 가능)
    }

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

def parse_bbox_xml(xml_path):
    """XML 파일에서 바운딩 박스 좌표 파싱"""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        
        bbox = root.find('.//bndbox')
        
        xmin = int(bbox.find('xmin').text)
        ymin = int(bbox.find('ymin').text)
        xmax = int(bbox.find('xmax').text)
        ymax = int(bbox.find('ymax').text)
        
        return (xmin, ymin, xmax, ymax)
    except Exception as e:
        print(f"바운딩 박스 파싱 중 오류 발생: {e}")
        return None

def apply_segmentation_mask(image, mask_path):
    """세그먼테이션 마스크를 이용해 배경 제거"""
    try:
        # 마스크 로드
        mask = Image.open(mask_path)
        mask = mask.resize(image.size, Image.LANCZOS)
        
        # 마스크 배열로 변환
        mask_array = np.array(mask)
        
        # trimap 형식: 1=전경, 2=배경, 3=불명확
        # 배경 부분을 투명하게 처리
        mask_alpha = np.ones(mask_array.shape, dtype=np.uint8) * 255
        mask_alpha[mask_array == 2] = 0  # 배경 부분만 투명하게
        
        # 이미지에 알파 채널 추가
        image_array = np.array(image)
        if image_array.shape[2] == 3:  # RGB 이미지인 경우
            rgba_image = np.dstack((image_array, mask_alpha))
            return Image.fromarray(rgba_image)
        else:
            return image  # 이미 알파 채널이 있거나 다른 형식의 이미지
    except Exception as e:
        print(f"세그먼테이션 마스크 적용 중 오류 발생: {e}")
        return image  # 오류 발생 시 원본 이미지 반환

def crop_to_face_area(image, bbox):
    """바운딩 박스를 사용해 얼굴 영역 추출"""
    if bbox is None:
        return image
    
    try:
        xmin, ymin, xmax, ymax = bbox
        
        # 약간의 여백을 추가하여 잘림 방지
        padding = int(min(image.width, image.height) * 0.05)
        xmin = max(0, xmin - padding)
        ymin = max(0, ymin - padding)
        xmax = min(image.width, xmax + padding)
        ymax = min(image.height, ymax + padding)
        
        # 얼굴 영역 크롭
        face_image = image.crop((xmin, ymin, xmax, ymax))
        return face_image
    except Exception as e:
        print(f"얼굴 영역 추출 중 오류 발생: {e}")
        return image  # 오류 발생 시 원본 이미지 반환

def enhance_oxford_image(image_name):
    """Oxford 이미지 향상 (마스크 및 바운딩 박스 적용)"""
    image_path = get_local_image_path(image_name)
    
    if not os.path.exists(image_path):
        print(f"이미지를 찾을 수 없음: {image_path}")
        return None
    
    try:
        # 원본 이미지 로드
        original_image = Image.open(image_path).convert("RGB")
        
        # 바운딩 박스 XML 파일 경로
        xml_path = os.path.join(XML_DIR, f"{image_name}.xml")
        
        # 세그먼테이션 마스크 파일 경로
        mask_path = os.path.join(TRIMAP_DIR, f"{image_name}.png")
        
        # 마스크 존재 확인
        has_mask = os.path.exists(mask_path)
        # 바운딩 박스 존재 확인
        has_bbox = os.path.exists(xml_path)
        
        # 향상된 이미지 초기값은 원본 이미지
        enhanced_image = original_image
        
        # 1. 세그먼테이션 마스크 적용 (배경 제거)
        if has_mask:
            enhanced_image = apply_segmentation_mask(enhanced_image, mask_path)
        
        # 2. 바운딩 박스를 통한 얼굴 영역 추출
        if has_bbox:
            bbox = parse_bbox_xml(xml_path)
            face_image = crop_to_face_area(enhanced_image, bbox)
            
            # 얼굴 영역 이미지를 반환 (마스크와 바운딩 박스 모두 적용)
            return face_image, has_mask, has_bbox
        
        # 마스크만 적용된 이미지 반환
        return enhanced_image, has_mask, has_bbox
        
    except Exception as e:
        print(f"이미지 향상 처리 중 오류 발생: {e}")
        return None, False, False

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
                            "features": features,
                            "source": "oxford"
                        })
            
            return sample_data
    except Exception as e:
        print(f"샘플 선택 중 오류 발생: {e}")
        return []

def get_local_images():
    """Local images 폴더에서 이미지 로드 및 CLIP 분석 적용"""
    if not os.path.exists(LOCAL_IMAGES_DIR):
        print(f"오류: {LOCAL_IMAGES_DIR} 폴더를 찾을 수 없습니다.")
        return []
    
    try:
        sample_data = []
        for filename in os.listdir(LOCAL_IMAGES_DIR):
            # 이미지 파일만 처리
            if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif')):
                # 파일 경로
                image_path = os.path.join(LOCAL_IMAGES_DIR, filename)
                
                # CLIP을 사용한 이미지 분석
                print(f"CLIP으로 이미지 분석 중: {filename}")
                info = analyze_local_image_with_clip(image_path)
                
                # 샘플 데이터에 추가
                sample_data.append({
                    "image_name": os.path.splitext(filename)[0],
                    "image_path": image_path,
                    "breed": info["breed"],
                    "color": info["color"],
                    "features": info["features"],
                    "age_group": info["age_group"],
                    "animal_type": info["animal_type"],  # animal_type 추가
                    "source": "local"
                })
        
        print(f"로컬 이미지 {len(sample_data)}개 처리 완료 (CLIP 분석 적용)")
        return sample_data
    except Exception as e:
        print(f"로컬 이미지 로드 중 오류 발생: {e}")
        return []

def process_and_save_image(sample):
    """이미지 처리 및 저장 (Oxford: 품종 유지, 색상/특징 CLIP 분석)"""
    print(f"\n처리 중: {sample['breed']} - 소스: {sample['source']}")

    try:
        image_path_original = sample['image_path'] # 원본 경로 저장
        source = sample['source']
        enhanced_info = None
        image_path_for_embedding = image_path_original # 임베딩 생성에 사용할 경로

        # --- 데이터 준비 ---
        breed = sample['breed'] # Oxford/Local 모두 sample에서 가져오는 것으로 통일 (Local은 analyze_local_image_with_clip 결과)
        color_ko = sample.get('color', '알 수 없음') # 기본값
        features_ko = sample.get('features', '일반적인') # 기본값
        age_group = sample.get('age_group', '성체') # 기본값
        animal_type = sample.get('animal_type', '기타 동물') # 기본값

        if source == "oxford":
            # Oxford 이미지는 품종이 있으므로 기본적으로 성체로 설정
            age_group = '성체'
            
            # Oxford 데이터셋의 경우 파일명 첫 글자로 동물 종류 결정
            # 첫 글자가 대문자인 경우 고양이, 소문자인 경우 개
            if sample.get('image_name'):
                image_name = sample['image_name']
                animal_type = "고양이" if image_name[0].isupper() else "강아지"
            
            # Oxford: 이미지 향상 시도
            image_name = sample['image_name']
            enhanced_image, has_mask, has_bbox = enhance_oxford_image(image_name)

            if enhanced_image is not None:
                # 임시 파일 저장 전 경로 확보 및 정리
                temp_dir = "temp_enhanced_images"
                os.makedirs(temp_dir, exist_ok=True)
                temp_filename = f"temp_{image_name.replace('/', '_')}.png"
                temp_path = os.path.join(temp_dir, temp_filename)

                enhanced_image.save(temp_path)
                enhanced_info = {"has_mask": has_mask, "has_bbox": has_bbox}
                image_path_for_embedding = temp_path # 향상된 이미지로 임베딩 생성
            else:
                print(f"이미지 향상 실패: {image_name}")
                # 향상 실패 시 원본 이미지 경로 사용

            # Oxford: CLIP으로 색상 및 특징 분석 (영어 프롬프트 사용)
            try:
                print(f"  -> Oxford 이미지 CLIP 분석 중...")
                # 임베딩 생성은 아래 최종 단계에서 한 번만 수행하도록 변경
                embedding_temp = clip_service.generate_image_embedding(image_path_for_embedding)

                # 색상 분석
                color_categories = ["Black", "White", "Brown", "Gray", "Cream", "Orange", "Bicolor", "Tricolor", "Tabby", "mixed color"]
                color_templates = [
                    "a photo of a {} animal",
                    "an animal with {} fur",
                    "this is a {} colored animal"
                ]
                color_en = zero_shot_classify(embedding_temp, categories=color_categories, templates=color_templates)
                color_map_ko = {
                    "Black": "검은색", "White": "흰색", "Brown": "갈색", "Gray": "회색",
                    "Cream": "크림색", "Orange": "주황색", "Bicolor": "이색 (점박이)", "Tricolor": "삼색", "Tabby": "태비",
                    "mixed color": "복합색", "알 수 없음": "알 수 없음"
                }
                color_ko = color_map_ko.get(color_en, color_en) # 한국어 매핑

                # 특징 분석 (크기/털 길이 분리)
                # 크기 분석
                size_categories = ["large size", "small size"]
                size_templates = [
                    "an animal that is {}", "a photo of a {} animal", "this animal's size is {}", "size: {}"
                ]
                size_en = zero_shot_classify(embedding_temp, categories=size_categories, templates=size_templates)

                # 털 길이 분석
                hair_categories = ["long hair", "short hair"]
                hair_templates = [
                    "an animal with {}", "a photo of an animal with {}", "this animal has {} hair", "hair: {}"
                ]
                hair_en = zero_shot_classify(embedding_temp, categories=hair_categories, templates=hair_templates)
                
                # 분석 결과 리스트 (알 수 없음 제외)
                features_en = [f for f in [size_en, hair_en] if f != "알 수 없음"]
                # 특징이 하나도 없는 경우 '일반적인' 추가
                if not features_en:
                    features_en = ["일반적인"]

                feature_map_ko = {
                    "large size": "대형", "small size": "소형",
                    "long hair": "장모", "short hair": "단모",
                    "일반적인": "일반적인"
                }
                features_ko_list = [feature_map_ko.get(f, f) for f in features_en]
                features_ko = ", ".join(features_ko_list) # 한국어 매핑

                print(f"  -> 분석 완료: 색상({color_ko}), 특징({features_ko})")

            except Exception as clip_err:
                print(f"  -> Oxford 이미지 CLIP 분석 중 오류: {clip_err}")
                # 오류 시 기본값(sample에서 가져온 값) 유지

            # 임베딩 생성을 위해 임시 경로 유지 (삭제는 최종 저장 후)
            image_path_for_embedding = temp_path if enhanced_image is not None else image_path_original


        # Local images는 이미 get_local_images -> analyze_local_image_with_clip에서 처리된 정보 사용
        # breed, color_ko, features_ko 가 sample 딕셔너리에 이미 분석된 값으로 들어있음

        # --- 최종 임베딩 생성 및 저장 --- (Oxford/Local 공통)
        final_embedding = clip_service.generate_image_embedding(image_path_for_embedding)

        # 텍스트 설명 생성 (최종 분석된 정보 사용)
        text_description = f"{breed}. {color_ko}. {features_ko}"
        text_embedding = clip_service.generate_text_embedding(text_description)

        # 임베딩 결합
        combined_embedding = clip_service.combine_embeddings(
            final_embedding,
            text_embedding
        )

        # 저장할 데이터 최종 정리
        data_to_save = {
            "image_path": image_path_original, # DB에는 원본 경로 저장
            "breed": breed,
            "color": color_ko,
            "features": features_ko,
            "age_group": age_group,  # age_group 추가
            "animal_type": animal_type,  # animal_type 추가
            "embedding": combined_embedding.tolist(), # 임베딩 추가
            "source": source
        }

        # 마스크/바운딩 박스 정보 추가 (Oxford 향상 시)
        if enhanced_info:
            data_to_save["has_mask"] = enhanced_info["has_mask"]
            data_to_save["has_bbox"] = enhanced_info["has_bbox"]

        # Supabase에 저장
        response = clip_service.store_embedding(
            image_path=image_path_original,
            breed=breed,
            color=color_ko,
            features=features_ko,
            age_group=age_group,        # age_group 추가
            animal_type=animal_type,    # animal_type 추가
            embedding=combined_embedding, # NumPy 배열 전달
            source=source,                # source 추가
            has_mask=enhanced_info.get("has_mask") if enhanced_info else None, # has_mask 추가
            has_bbox=enhanced_info.get("has_bbox") if enhanced_info else None  # has_bbox 추가
        )

        # 에러 처리 추가
        # store_embedding 함수 내부에서 에러 처리를 하므로, 반환값을 확인
        if isinstance(response, dict) and response.get("error"):
             db_error = response["error"]
             print(f"DB 저장 실패: {db_error}")
             # 필요시 여기서 더 구체적인 오류 로깅 또는 처리
             # raise Exception(f"DB 저장 실패: {db_error}") # 오류 발생 시 처리를 멈추려면 주석 해제
             # 오류 발생 시에도 다음 이미지 처리를 계속하려면 raise를 주석 처리
        else:
            print(f"저장 성공: {breed}")

        # 임시 파일 삭제 (Oxford 향상 사용 시)
        if source == "oxford" and enhanced_info is not None:
            if os.path.exists(image_path_for_embedding):
                os.remove(image_path_for_embedding)
                # 임시 디렉토리도 비었으면 삭제 (선택적)
                try:
                    if not os.listdir(temp_dir):
                        os.rmdir(temp_dir)
                except OSError:
                    pass # 디렉토리 삭제 실패는 무시

        return True

    except Exception as e:
        print(f"처리 실패: {e}")
        # 임시 파일 삭제 시도 (오류 발생 시에도)
        if source == "oxford" and enhanced_info is not None:
             if 'temp_path' in locals() and os.path.exists(temp_path):
                 try:
                     os.remove(temp_path)
                     if not os.listdir(temp_dir):
                         os.rmdir(temp_dir)
                 except OSError:
                     pass
        return False

def load_data(source="oxford", sample_count=10, local_folder=None):
    """데이터 로드 및 Supabase에 임베딩 저장"""
    print("품종 매핑 로드 중...")
    load_breed_mappings()
    
    samples = []
    
    if source == "oxford" or source == "both":
        print(f"Oxford 데이터셋에서 랜덤 샘플 {sample_count}개 선택 중...")
        oxford_samples = get_random_samples(sample_count)
        samples.extend(oxford_samples)
    
    if source == "local" or source == "both":
        print("로컬 이미지 로드 중...")
        if local_folder and local_folder != "Local images":
            global LOCAL_IMAGES_DIR
            LOCAL_IMAGES_DIR = local_folder
            
        local_samples = get_local_images()
        samples.extend(local_samples)
    
    if not samples:
        print("샘플 선택 실패. 진행할 수 없습니다.")
        return 0
    
    print(f"{len(samples)}개 샘플 로드 완료. 임베딩 생성 및 저장 시작...")
    
    success_count = 0
    
    for idx, sample in enumerate(samples):
        if process_and_save_image(sample):
            success_count += 1
    
    print(f"\n처리 완료: {success_count}/{len(samples)} 개 이미지 저장됨")
    return success_count

def test_search():
    """샘플 검색 테스트"""
    print("\n검색 테스트 시작...")
    
    # 품종 매핑 로드
    load_breed_mappings()
    
    # 샘플 데이터 선택
    samples = []
    
    # Oxford 샘플 가져오기
    oxford_samples = get_random_samples(1)
    if oxford_samples:
        samples.extend(oxford_samples)
    
    # 로컬 이미지 샘플 가져오기
    local_samples = get_local_images()
    if local_samples and len(local_samples) > 0:
        samples.append(random.choice(local_samples))
    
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
            match_count=5,
            match_threshold=0.5  # 임계값을 낮춰 더 많은 결과 표시
        )
        
        # 결과 출력
        print(f"\n검색 결과: {len(results)} 개 항목 발견")
        for idx, item in enumerate(results):
            print(f"\n결과 {idx+1}:")
            print(f"품종: {item['breed']}")
            print(f"색상: {item['color']}")
            print(f"특징: {item['features']}")
            print(f"유사도: {item['similarity']:.4f}")
            if 'source' in item:
                print(f"소스: {item['source']}")
            if 'has_mask' in item:
                print(f"마스크 적용: {'예' if item['has_mask'] else '아니오'}")
            if 'has_bbox' in item:
                print(f"바운딩 박스 적용: {'예' if item['has_bbox'] else '아니오'}")
    
    except Exception as e:
        print(f"검색 중 오류 발생: {e}")

if __name__ == "__main__":
    print("===== 향상된 데이터 로더 =====")
    
    # 커맨드 라인 인자 파싱
    parser = argparse.ArgumentParser(description="Pet Image Embeddings Generator")
    parser.add_argument("--source", type=str, default="oxford", 
                      choices=["oxford", "local", "both"],
                      help="데이터 소스: 'oxford', 'local', 또는 'both'")
    parser.add_argument("--count", type=int, default=10,
                      help="처리할 샘플 수 (Oxford 데이터셋에만 적용)")
    parser.add_argument("--folder", type=str, default="Local images",
                      help="로컬 이미지 폴더 경로")
    parser.add_argument("--test", action="store_true",
                      help="검색 테스트 실행")
    
    args = parser.parse_args()
    
    # 데이터 처리
    success = load_data(
        source=args.source,
        sample_count=args.count,
        local_folder=args.folder
    )
    
    # 검색 테스트 요청 시 실행
    if args.test and success > 0:
        test_search()
