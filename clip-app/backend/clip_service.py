import os
import torch
import numpy as np
from PIL import Image
from transformers import AutoProcessor, AutoModel
from dotenv import load_dotenv
from supabase import create_client
from storage3 import create_client as create_storage_client
from typing import List, Dict, Tuple, Any, Optional
import logging
import requests
from io import BytesIO
import mimetypes
from urllib.parse import quote
import uuid
import json
<<<<<<< HEAD
import traceback
import time
=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 환경 변수 로드
load_dotenv()

# Supabase 클라이언트 초기화
supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_KEY")
supabase = create_client(supabase_url, supabase_key)

# Supabase Storage 클라이언트 초기화 추가
storage_client = create_client(supabase_url, supabase_key)
STORAGE_BUCKET_NAME = os.getenv("SUPABASE_STORAGE_BUCKET", "pet-images")

# 시/도 코드 매핑 데이터 로드 함수 (예시)
def load_sido_map():
    sido_map = {}
    sido_json_path = os.path.join(os.path.dirname(__file__), '..', 'frontend', 'src', 'data', 'sidoCodes.json')
    try:
        with open(sido_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            logger.info(f"sidoCodes.json 로드 데이터 일부 (처음 2개 item): {data.get('response', {}).get('body', {}).get('items', {}).get('item', [])[:2]}") # 데이터 확인 로그
            for item in data.get('response', {}).get('body', {}).get('items', {}).get('item', []):
                if 'orgCd' in item and 'orgdownNm' in item:
                    sido_map[item['orgCd']] = item['orgdownNm']
                else:
                    logger.warning(f"sidoCodes.json 항목에 orgCd 또는 orgdownNm 누락: {item}")
            logger.info(f"Sido map 생성 완료: {len(sido_map)}개 항목. 키 예시 (처음 5개): {list(sido_map.keys())[:5]}")
    except FileNotFoundError:
        logger.error(f"Sido map 파일 찾기 실패: {sido_json_path}")
    except json.JSONDecodeError as e:
        logger.error(f"Sido map JSON 파싱 실패: {sido_json_path}, 오류: {e}")
    except Exception as e:
        logger.error(f"Sido map 로드 중 예외 발생: {sido_json_path}, 오류: {e}")
    return sido_map

class CLIPService:
    def __init__(self):
        # 모델 이름을 직접 지정합니다.
        # model_name = "openai/clip-vit-large-patch14" # 기존 직접 지정 코드 주석 처리
        # 환경 변수 사용 코드는 주석 처리하거나 삭제합니다.
        model_name = os.getenv("MODEL_NAME", "google/siglip-base-patch16-384") # 환경 변수에서 모델 이름 로드
        # model_name = os.getenv("MODEL_NAME", "openai/clip-vit-large-patch14")
        logger.info(f"Loading CLIP model: {model_name}")
        try:
            # CPU 사용 명시 (GPU 사용 시 수정 필요)
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info(f"Using device: {self.device}")

            # 모델과 프로세서를 로드합니다. low_cpu_mem_usage=True 옵션은 메모리 사용량을 줄여줍니다.
            self.model = AutoModel.from_pretrained( # CLIPModel -> AutoModel
                model_name,
                torch_dtype=torch.float32, # CPU 환경에서는 float32가 더 안정적일 수 있습니다.
                low_cpu_mem_usage=True
            ).to(self.device)
            self.processor = AutoProcessor.from_pretrained(model_name) # CLIPProcessor -> AutoProcessor
            self.model.eval()  # 평가 모드로 설정
            logger.info("CLIP model and processor loaded successfully.")
<<<<<<< HEAD
            
            # Supabase 클라이언트를 인스턴스 변수로 할당
            self.supabase = supabase
            self.storage_client = storage_client

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
            # Storage 버킷 존재 확인 또는 생성 (선택적)
            self._ensure_storage_bucket_exists()
            self.sido_map = load_sido_map() # 시/도 매핑 정보 로드
            if not self.sido_map:
                logger.warning("Sido map이 비어있습니다. 시/도 필터링이 작동하지 않을 수 있습니다.")
            else:
                logger.info(f"CLIPService에 sido_map 성공적으로 로드됨: {len(self.sido_map)}개 항목.")
        except Exception as e:
            logger.error(f"Error loading CLIP model or sido_map: {e}")
            raise

<<<<<<< HEAD
    def get_supabase_client(self):
        """Supabase 클라이언트 인스턴스를 반환합니다."""
        return self.supabase

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    def _ensure_storage_bucket_exists(self):
        """Supabase Storage 버킷이 존재하는지 확인하고 없으면 생성 시도"""
        try:
            # supabase-py v2 방식: list_buckets() 사용
<<<<<<< HEAD
            buckets = self.storage_client.storage.list_buckets()
=======
            buckets = storage_client.storage.list_buckets()
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
            bucket_exists = any(bucket.name == STORAGE_BUCKET_NAME for bucket in buckets)

            if not bucket_exists:
                logger.warning(f"Storage bucket '{STORAGE_BUCKET_NAME}' not found. Attempting to create.")
                # 버킷 생성 (public 인자 제거 - 대시보드에서 설정 가정)
                # storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME, public=True)
<<<<<<< HEAD
                self.storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME)
=======
                storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME)
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
                logger.info(f"Storage bucket '{STORAGE_BUCKET_NAME}' created successfully. Ensure it is set to Public in the dashboard.")
            else:
                logger.info(f"Storage bucket '{STORAGE_BUCKET_NAME}' found.")
        except Exception as e:
            # 버킷 생성/확인 중 오류 발생 시 로깅 (권한 문제 등 가능성)
            logger.error(f"Error checking/creating storage bucket '{STORAGE_BUCKET_NAME}': {e}. Please ensure the bucket exists and service key has permissions.")

    def _upload_image_to_storage(self, image_path: str, destination_path_prefix: str = None) -> Optional[str]:
        """이미지를 Supabase Storage에 업로드하고 공개 URL 반환 (파일명은 UUID 사용)"""
        if not os.path.exists(image_path):
            logger.error(f"Image file not found for upload: {image_path}")
            return None

        try:
            # 파일 확장자 추출 (점 포함, 예: .jpg)
            _, extension = os.path.splitext(image_path)
            if not extension: # 확장자가 없는 경우 기본값 설정 (선택적)
                extension = '.bin' # 또는 오류 처리
                logger.warning(f"File {image_path} has no extension, using {extension}")
            
            # UUID 기반 새 파일명 생성
            new_filename = f"{uuid.uuid4()}{extension.lower()}" # 확장자는 소문자로 통일
            
            # 최종 Storage 경로 설정 (prefix 사용)
            # 예: destination_path_prefix = "local/" -> "local/uuid.jpg"
            # 예: destination_path_prefix = None -> "uuid.jpg"
            if destination_path_prefix:
                # prefix 마지막에 /가 없으면 추가
                if not destination_path_prefix.endswith('/'):
                    destination_path_prefix += '/'
                destination_path = f"{destination_path_prefix}{new_filename}"
            else:
                destination_path = new_filename
            
            logger.info(f"Attempting to upload to Storage path: {destination_path}")
            
            # 파일 타입 추정 (원본 파일 경로 기준)
            content_type, _ = mimetypes.guess_type(image_path)
            if content_type is None:
                content_type = 'application/octet-stream'

            # 파일 업로드
            with open(image_path, 'rb') as f:
<<<<<<< HEAD
                 self.storage_client.storage.from_(STORAGE_BUCKET_NAME).upload(
=======
                 storage_client.storage.from_(STORAGE_BUCKET_NAME).upload(
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
                     path=destination_path,
                     file=f,
                     file_options={"content-type": content_type, "upsert": "true"} # 덮어쓰기 허용 유지
                 )

            # 공개 URL 생성
<<<<<<< HEAD
            public_url = self.storage_client.storage.from_(STORAGE_BUCKET_NAME).get_public_url(destination_path)
=======
            public_url = storage_client.storage.from_(STORAGE_BUCKET_NAME).get_public_url(destination_path)
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

            logger.info(f"Image uploaded successfully: {image_path} -> {public_url}")
            return public_url

        except Exception as e:
            logger.error(f"Failed to upload image {image_path} to Supabase Storage: {e}")
            return None

    def generate_image_embedding(self, image_path: str) -> np.ndarray:
        """이미지에서 임베딩 벡터 생성"""
        try:
            image = Image.open(image_path).convert("RGB")
        except FileNotFoundError:
            logger.error(f"Image file not found: {image_path}")
            return None
        except Exception as e:
            logger.error(f"Error opening image {image_path}: {e}")
            return None

        inputs = self.processor(images=image, return_tensors="pt").to(self.device)
        
        with torch.no_grad():
            image_features = self.model.get_image_features(**inputs)
            # image_features = torch.sigmoid(image_features) # Sigmoid 적용 REMOVED
            
        # L2 정규화 (api_to_db.py와 동일하게 수정)
        image_embeddings = torch.nn.functional.normalize(image_features, p=2, dim=-1)
        return image_embeddings.cpu().numpy().flatten()

    def generate_text_embedding(self, text: str) -> np.ndarray:
        """텍스트에서 임베딩 벡터 생성"""
        inputs = self.processor(text=text, return_tensors="pt", padding=True, truncation=True).to(self.device)
        
        with torch.no_grad():
            text_features = self.model.get_text_features(**inputs)
            # text_features = torch.sigmoid(text_features) # Sigmoid 적용 REMOVED
            
        # L2 정규화 (api_to_db.py와 동일하게 수정)
        text_embeddings = torch.nn.functional.normalize(text_features, p=2, dim=-1)
        return text_embeddings.cpu().numpy().flatten()

    def combine_embeddings(self, image_embedding: np.ndarray, text_embedding: np.ndarray, 
                         alpha: float = 0.6) -> np.ndarray:
        """이미지와 텍스트 임베딩 결합 (가중 평균)"""
        if image_embedding is None or text_embedding is None:
            logger.error("Cannot combine None embeddings.")
            return None

        combined = alpha * image_embedding + (1 - alpha) * text_embedding
        # L2 정규화
        combined_norm = combined / np.linalg.norm(combined)
        return combined_norm

    def store_embedding(self, image_path: str, breed: str, color: str = None, 
                       features: str = None, age_group: str = None, animal_type: str = None, embedding: np.ndarray = None,
                       source: str = None, has_mask: bool = None, has_bbox: bool = None) -> Dict:
        """Supabase에 임베딩, 메타데이터 및 이미지 URL 저장 (UUID 파일명 사용)"""
        if embedding is None:
            logger.warning(f"store_embedding 호출 시 embedding이 None입니다. 이미지 경로({image_path})로 재생성 시도.")
            embedding = self.generate_image_embedding(image_path)
            if embedding is None:
                return {"error": "Embedding generation failed"}

        # Storage에 저장될 경로 prefix 설정 (예: "local/" 또는 "oxford/")
        storage_prefix = f"{source}/" if source else "unknown/"
        image_url = self._upload_image_to_storage(image_path, destination_path_prefix=storage_prefix)

        if image_url is None:
            logger.error(f"Image upload failed for {image_path}. Storing data without image URL.")

        # 원본 파일명은 original_path에 저장
        original_filename = os.path.basename(image_path)

        data = {
            "image_url": image_url,
            "breed": breed,
            "color": color,
            "features": features,
            "age_group": age_group,
            "animal_type": animal_type,
            "embedding": embedding.tolist(),
            "source": source,
            "has_mask": has_mask,
            "has_bbox": has_bbox,
            # "original_path": image_path # 기존: 전체 경로 저장
            "original_path": original_filename # 수정: 원본 파일명만 저장 (선택적)
        }
        # None 값 필드는 제거하여 DB에 null로 저장되도록 함
        data = {k: v for k, v in data.items() if v is not None}
        
        try:
<<<<<<< HEAD
            response = self.supabase.table("pet_embeddings").insert(data).execute()
=======
            response = supabase.table("pet_embeddings").insert(data).execute()
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
            if hasattr(response, 'data') and response.data:
                return response.data
            elif hasattr(response, 'error') and response.error:
                 logger.error(f"Supabase 저장 오류: {response.error}")
                 return {"error": str(response.error)}
            else:
                logger.error(f"Supabase 저장 중 예상치 못한 응답: {response}")
                return {"error": "Unknown Supabase error"}
        except Exception as e:
            logger.error(f"Supabase 저장 중 예외 발생: {e}")
            return {"error": str(e)}

    def search_similar_pets(self, query_embedding: np.ndarray, match_threshold: float = 0.7, 
                          match_count: int = 20) -> List[Dict]:
        """Supabase에서 유사한 반려동물 검색 (로컬 이미지)"""
        if query_embedding is None:
            logger.error("Query embedding is None, cannot search.")
            return []
        try:
            # 로컬 DB 검색 (pet_embeddings 테이블, match_pets RPC 함수)
            # logger.info(f"Searching similar pets with threshold: {match_threshold}, count: {match_count}, embedding shape: {query_embedding.shape}")
<<<<<<< HEAD
            response = self.supabase.rpc(
=======
            response = supabase.rpc(
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
                "match_pets", 
                {
                    "query_embedding": query_embedding.tolist(),
                    "match_threshold": match_threshold,
                    "match_count": match_count
                }
            ).execute()

            if hasattr(response, 'data') and response.data:
                logger.info(f"Found {len(response.data)} similar pets from local DB.")
                # 'id' 필드가 없는 경우 추가 (public.pet_embeddings.id 사용)
                for item in response.data:
                    if 'id' not in item and 'pet_id' in item: # 'pet_id'는 match_pets 함수 반환값 기준
                        item['id'] = item['pet_id']
                return response.data
            elif hasattr(response, 'error') and response.error:
                logger.error(f"Error searching similar pets in local DB: {response.error}")
                return []
            else:
                logger.warning("No data or error in Supabase response for local search.")
                return []
        except Exception as e:
            logger.error(f"Exception during Supabase local search: {e}")
            return []

    def search_api_animals(self, query_embedding: np.ndarray, match_threshold: float = 0.1,
<<<<<<< HEAD
                           match_count: int = None, sido_org_cd: str = None, animal_type: str = None) -> List[Dict]:
        """
        공공 API 동물 데이터 테이블에서 유사도 검색을 수행합니다.
        Supabase RPC 함수 'match_api_animal_data_siglip_b_16_384px'를 호출합니다.

        Args:
            query_embedding: 검색 기준이 되는 임베딩 벡터 (Numpy 배열).
            match_threshold: 유사도 임계값.
            match_count: 반환할 최대 결과 수.
            sido_org_cd: 검색할 시/도 orgCd (공공데이터 포털 기준). None이면 전체 검색.
            animal_type: 검색할 축종 (예: '개', '고양이'). None이면 전체 검색.

        Returns:
            검색된 동물 정보 리스트. 각 항목은 딕셔너리 형태.
        """
        rpc_function_name = 'match_api_animal_data_siglip_b_16_384px'
        
        # 입력된 query_embedding을 Python 리스트로 변환
        if isinstance(query_embedding, np.ndarray):
            query_embedding_list = query_embedding.tolist()
        elif isinstance(query_embedding, list):
            query_embedding_list = query_embedding
        else:
            logger.error(f"Invalid type for query_embedding: {type(query_embedding)}. Expected numpy.ndarray or list.")
            return []

        # sido_org_cd를 orgnm prefix로 변환 시도 (sido_map 사용)
        # 프론트엔드에서 이미 orgCd가 아닌 orgNm의 prefix를 전달할 수도 있으므로,
        # 이 부분은 app.py 또는 search_public_api_by_embedding에서 처리하는 것이 더 적절할 수 있습니다.
        # 현재는 sido_org_cd가 이미 orgnm prefix라고 가정하거나, None으로 처리합니다.
        # 또는, sido_code를 직접 p_org_name_prefix로 사용하도록 수정. (현재 sido_org_cd는 orgCd)
        
        # orgnm_prefix = None
        # if sido_org_cd and self.sido_map:
        #     # sido_map은 orgCd -> orgdownNm 형태. 
        #     # RPC 함수는 orgnm의 prefix를 기대하므로, 여기서 변환이 필요할 수 있음.
        #     # 예: "서울특별시", "경기도" 등. 하지만 RPC 함수 SQL을 보면 sido_org_cd가 orgnm prefix로 직접 사용됨.
        #     # 따라서 sido_org_cd가 이미 orgnm prefix 형태라고 가정하거나, 
        #     # 혹은 RPC 함수가 orgCd를 받아 내부적으로 처리하도록 수정되어야 함.
        #     # 현재 SQL 대로면, sido_org_cd는 이미 "서울", "경기" 같은 prefix여야 함.
        #     # 프론트엔드에서 넘어오는 sido_code는 영문 시도 코드일 가능성이 높으므로,
        #     # 여기서 매핑 또는 변환 과정이 필요.
        #     # 지금은 직접 sido_org_cd를 p_org_name_prefix로 사용.
        #     orgnm_prefix = sido_org_cd 
        
        # RPC 함수 호출을 위한 파라미터 준비
        # DB 함수 시그니처: match_api_animal_data_siglip_b_16_384px(embedding_dim, match_count, match_threshold, p_org_name_prefix, query_embedding)
        params = {
            'query_embedding': query_embedding_list,  # 실제 임베딩 값 (리스트)
            'match_threshold': float(match_threshold),  # 유사도 임계값
            'match_count': int(match_count) if match_count is not None else 30, # 결과 수 (기본값 30)
            'p_org_name_prefix': sido_org_cd, # 시/도 이름 접두사 (None일 수 있음)
            'embedding_dim': 768, # 모델 임베딩 차원 (SigLIP B/16 @384px)
            'p_animal_type': animal_type # 축종 파라미터 추가
        }

        logger.info(f"Calling RPC function '{rpc_function_name}' with params: {list(params.keys())}")
        # logger.debug(f"RPC params content: query_embedding type {type(params['query_embedding'])}, first 3: {str(params['query_embedding'][:3]) if isinstance(params['query_embedding'], list) else 'N/A'}, threshold: {params['match_threshold']}, count: {params['match_count']}, org_prefix: {params['p_org_name_prefix']}, dim: {params['embedding_dim']}")

        try:
            response = self.supabase.rpc(rpc_function_name, params).execute()
            
            if response.data:
                # imageUrl 필드 추가 (popfile1 사용, 프록시 URL로 변환)
                # 이 로직은 search_public_api_by_embedding 함수로 이동하거나 여기서 바로 처리
                results = []
                for item in response.data:
                    # 기본 popfile 값 설정
                    popfile_url = item.get('popfile1')
                    
                    # popfile_url이 있고, 전체 URL이 아닌 경우 (예: '/comm/getImage?imagekey=...')
                    # 또는 http로 시작하지 않는 경우 프록시 URL로 구성
                    # 공공 API의 popfile은 전체 URL 형태 ("http://www.animal.go.kr/files/shelter/2023/...")
                    # 이미지가 정상적으로 표시되지 않는 경우를 대비하여 프록시 URL 사용 고려 가능
                    current_backend_url = os.getenv('REACT_APP_BACKEND_URL', 'http://localhost:5002') # .env 파일 또는 설정에서 가져오도록 수정
                    
                    # item['imageUrl'] = f"{current_backend_url}/api/image-proxy?url={quote(popfile_url)}" if popfile_url else None
                    
                    # 백엔드 프록시 URL로 변환하여 할당
                    if popfile_url:
                         # quote 함수를 사용하여 URL을 안전하게 인코딩
                        encoded_popfile_url = quote(popfile_url, safe='') # safe=''는 모든 문자를 인코딩합니다.
                        item['imageUrl'] = f"{current_backend_url}/api/image-proxy?url={encoded_popfile_url}"
                    else:
                        item['imageUrl'] = None
                    
                    results.append(item)
                return results
            else:
                # 오류가 없지만 데이터가 없는 경우 (예: 검색 결과 없음)
                # response.error가 None이고 response.data가 비어있거나 None일 수 있음
                if hasattr(response, 'error') and response.error:
                    logger.error(f"Error in RPC call to {rpc_function_name}: {response.error}")
                    # 에러 객체의 세부 내용을 로깅 (예: response.error.message, response.error.details)
                    # APIError 객체일 경우, response.error는 dict 형태일 수 있음
                    if isinstance(response.error, dict):
                        logger.error(f"RPC Error details: code={response.error.get('code')}, message={response.error.get('message')}, details={response.error.get('details')}")
                    else:
                        logger.error(f"RPC Error object: {response.error}")

                return [] # 데이터가 없으면 빈 리스트 반환
        except Exception as e:
            logger.error(f"Exception in search_api_animals: {e}")
            logger.error(traceback.format_exc()) # 전체 트레이스백 로깅
            return []

    def search_public_api_by_embedding(self, query_embedding: List[float], 
                                     sido_code: Optional[str] = None,
                                     animal_type: Optional[str] = None, # animal_type 파라미터 추가
                                     match_threshold: float = 0.1, 
                                     match_count: int = 10000,
                                     embedding_dim: int = 768) -> Tuple[List[Dict], Dict]: # 반환 타입 명시
        """
        사용자 이미지 임베딩을 기반으로 공공 API 데이터에서 유사 동물 검색.
        내부적으로 search_api_animals를 호출합니다.
        """
        start_time = time.perf_counter()
        logger.info(f"search_public_api_by_embedding called with sido_code: {sido_code}, animal_type: {animal_type}, threshold: {match_threshold}, count: {match_count}")

        # sido_code (예: "6110000")를 sido_org_nm_prefix (예: "서울특별시")로 변환 로직 추가 필요
        # 현재는 sido_code가 RPC 함수가 기대하는 orgnm prefix라고 가정.
        # 또는 RPC 함수가 orgCd를 직접 다루도록 수정.
        # 공공 API 명세의 시도 코드는 orgCd 이므로, 이를 orgNm으로 변환해야 함.
        # 예를 들어, 프론트엔드에서 sido "6110000" (서울특별시)를 보내면,
        # RPC의 p_org_name_prefix 파라미터에는 "서울특별시" 또는 "서울" 같은 문자열이 들어가야 함.
        
        # sido_code (orgCd)를 sido_map을 사용하여 orgdownNm (예: "서울특별시")으로 변환
        actual_sido_org_cd_for_rpc = None
        if sido_code and self.sido_map:
            actual_sido_org_cd_for_rpc = self.sido_map.get(sido_code) # orgdownNm (예: "서울특별시")
            if not actual_sido_org_cd_for_rpc:
                logger.warning(f"Sido code {sido_code} not found in sido_map. Searching all regions.")
        elif sido_code: # sido_map이 로드되지 않았거나 sido_code가 맵에 없는 경우
             logger.warning(f"Sido map not available or sido code {sido_code} not found. Searching all regions or using raw sido_code if RPC handles it.")
             # 이 경우, sido_code를 그대로 넘기거나 (RPC가 orgCd도 처리한다면), None으로 처리하여 전체 검색
             # 현재 SQL 함수는 orgnm의 prefix를 기대하므로, 매핑되지 않으면 None으로 하는 것이 안전.
             actual_sido_org_cd_for_rpc = None # 또는 sido_code 원본을 넘길지 결정 필요

        # search_api_animals 함수는 numpy 배열 또는 리스트를 처리할 수 있도록 수정됨
        results = self.search_api_animals(
            query_embedding=np.array(query_embedding), # search_api_animals는 np.array를 받을 수 있음
            match_threshold=match_threshold,
            match_count=match_count,
            sido_org_cd=actual_sido_org_cd_for_rpc, # 변환된 시/도 이름 prefix 또는 원본 sido_code (또는 None)
            animal_type=animal_type # animal_type 전달
        )
        
        processing_time_ms = (time.perf_counter() - start_time) * 1000 # 코드 추가: 처리 시간 계산
        logger.info(f"search_public_api_by_embedding completed. Found {len(results)} results. Processing time: {processing_time_ms:.2f} ms")

        query_info = {
            'sido_code_sent': sido_code,
            'animal_type_sent': animal_type, # query_info에 추가
            'sido_org_cd_used_for_rpc': actual_sido_org_cd_for_rpc,
            'match_threshold': match_threshold,
            'match_count': match_count,
            'embedding_dim_assumed': embedding_dim, # 실제 RPC에 전달된 값은 search_api_animals 내부에서 고정
            'model_name_used_for_embedding': os.getenv("MODEL_NAME", "google/siglip-base-patch16-384"),
            'results_count': len(results),
            'processing_time_ms': processing_time_ms # 코드 추가: query_info에 처리 시간 포함
        }
        return results, query_info

    def get_embedding_details_by_id(self, result_id: int) -> Optional[Dict]:
        """ID를 사용하여 Supabase에서 특정 임베딩의 상세 정보 조회 (image_url 포함)"""
        try:
            response = self.supabase.table("pet_embeddings") \
=======
                           match_count: int = None, sido_org_cd: str = None) -> List[Dict]:
        """Supabase에서 공공 API 데이터 기반 유사 동물 검색 (새로운 768차원 모델 및 RPC 사용)"""
        
        if query_embedding is None:
            logger.error("Query embedding is None for API search, cannot proceed.")
            return []

        # 입력 임베딩 차원 로깅 및 확인
        embedding_dim = query_embedding.shape[0]
        logger.info(f"search_api_animals called with embedding_dim: {embedding_dim}, match_threshold: {match_threshold}, match_count: {match_count}, sido_org_cd: {sido_org_cd}")

        if embedding_dim != 768:
            logger.error(f"Incorrect embedding dimension for 'match_api_animal_data_openai'. Expected 768, got {embedding_dim}. Aborting search.")
            # PGRST202와 유사한 오류 메시지를 명시적으로 로깅 (실제 RPC 오류는 아님)
            logger.error("Simulated PGRST202: The provided vector has an incorrect number of dimensions. Expected 768 dimensions.")
            return []

        params = {
            "query_embedding": query_embedding.tolist(),
            "match_threshold": match_threshold,
        }
        # match_count는 None이 아닐 경우에만 params에 추가
        if match_count is not None:
            params["match_count"] = match_count
        else: # 기본값 설정 (예: 10) - Supabase 함수 기본값에 의존할 수도 있음
            params["match_count"] = 10 # 또는 함수에서 정의된 기본값 사용
            logger.info(f"match_count is None, using default value: {params['match_count']}")


        # 시/도 코드 매핑 및 p_org_name_prefix 파라미터 설정
        p_org_name_prefix_value = None
        if sido_org_cd:
            if self.sido_map:
                p_org_name_prefix_value = self.sido_map.get(str(sido_org_cd)) # sido_org_cd를 문자열로 조회
                if p_org_name_prefix_value:
                    params["p_org_name_prefix"] = p_org_name_prefix_value
                    logger.info(f"Mapped sido_org_cd '{sido_org_cd}' to p_org_name_prefix '{p_org_name_prefix_value}'.")
                else:
                    logger.warning(f"Failed to map sido_org_cd '{sido_org_cd}' to a known org_name_prefix. Searching without sido filter.")
            else:
                logger.warning("Sido map is not loaded or empty. Cannot apply sido_org_cd filter.")
        else:
            logger.info("sido_org_cd not provided. Searching without sido filter.")
            # p_org_name_prefix를 명시적으로 None으로 전달하거나 파라미터에서 제외 (함수 정의에 따라 다름)
            # 여기서는 params에 추가하지 않아 함수 기본값(모든 지역)을 사용하도록 함
            # params["p_org_name_prefix"] = None # 필요 시 명시적 None 전달

        try:
            # 대상 RPC 함수 이름 변경
            rpc_function_name = "match_api_animal_data_siglip_b_16_384px"
            logger.info(f"Calling Supabase RPC function '{rpc_function_name}' with params: "
                        f"match_threshold={params['match_threshold']}, "
                        f"match_count={params['match_count']}, "
                        f"p_org_name_prefix='{params.get('p_org_name_prefix', 'N/A')}', "
                        f"embedding_dim={embedding_dim}")

            response = supabase.rpc(rpc_function_name, params).execute()

            if hasattr(response, 'data') and response.data:
                logger.info(f"Supabase RPC '{rpc_function_name}' call successful. Found {len(response.data)} animals from public API data.")
                # 데이터 후처리 (예: 'id' 필드 통일)
                for item in response.data:
                    # 공공 API 데이터의 경우 'desertionNo'를 'id'로 사용 가능
                    if 'id' not in item and 'desertionNo' in item:
                        item['id'] = str(item['desertionNo']) # desertionNo는 문자열로 통일
                    if 'similarity' not in item and 'similarity_score' in item: # RPC 함수 반환 필드명 확인 필요
                         item['similarity'] = item['similarity_score']

                return response.data
            elif hasattr(response, 'error') and response.error:
                error_details = response.error
                # PGRST202 (잘못된 차원) 오류를 명시적으로 확인하고 로깅
                if "PGRST202" in str(error_details) and "different vector dimensions" in str(error_details).lower():
                     logger.error(f"Supabase RPC '{rpc_function_name}' call failed with PGRST202: Different vector dimensions. "
                                  f"Client-side check passed (dim={embedding_dim}), but server rejected. Error: {error_details}")
                else:
                    logger.error(f"Error calling Supabase RPC '{rpc_function_name}': {error_details}")
                return []
            else:
                logger.warning(f"No data or error in Supabase RPC '{rpc_function_name}' response. Returning empty list.")
                return []
        except Exception as e:
            logger.error(f"Exception during Supabase RPC '{rpc_function_name}' call: {e}", exc_info=True) # 스택 트레이스 포함
            return []

    def get_embedding_details_by_id(self, result_id: int) -> Optional[Dict]:
        """ID를 사용하여 Supabase에서 특정 임베딩의 상세 정보 조회 (image_url 포함)"""
        try:
            response = supabase.table("pet_embeddings") \
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
                .select("id, image_url, breed, color, features, source, age_group, animal_type, original_path") \
                .eq("id", result_id) \
                .limit(1) \
                .execute()

            if hasattr(response, 'data') and response.data:
                result = response.data[0]
                result['similarity'] = 0.0
                return result
            elif hasattr(response, 'error') and response.error:
                 logger.error(f"Supabase 상세 정보 조회 오류 (ID: {result_id}): {response.error}")
                 return None
            else:
                logger.info(f"ID {result_id}에 해당하는 데이터를 찾을 수 없습니다.")
                return None
        except Exception as e:
            logger.error(f"Supabase 상세 정보 조회 중 예외 발생 (ID: {result_id}): {e}")
            return None

    def search_by_image_and_text(self, image_path: str, text_query: str = None, 
                               alpha: float = 0.6, match_count: int = 20, match_threshold: float = 0.7) -> List[Dict]:
        """이미지와 텍스트 조합으로 검색 (image_url 반환)"""
        image_embedding = self.generate_image_embedding(image_path)
        if image_embedding is None:
             return []

        if text_query:
            text_embedding = self.generate_text_embedding(text_query)
            if text_embedding is None:
                 logger.warning("Text embedding generation failed, searching with image only.")
                 combined_embedding = image_embedding
            else:
                 combined_embedding = self.combine_embeddings(image_embedding, text_embedding, alpha)
                 if combined_embedding is None:
                      return []
        else:
            combined_embedding = image_embedding

        return self.search_similar_pets(combined_embedding, match_threshold=match_threshold, match_count=match_count)

    def batch_process_dataset(self, dataset_dir: str, metadata: List[Dict]) -> None:
        """데이터셋 전체 처리 및 임베딩 저장"""
        for item in metadata:
            full_image_path = os.path.join(dataset_dir, item.get('image_path', item.get('original_path', '')))
            if not full_image_path or not os.path.exists(full_image_path):
                logger.warning(f"Image path not found or invalid in metadata item: {item}. Skipping.")
                continue

            self.store_embedding(
                image_path=full_image_path,
                breed=item.get('breed'),
                color=item.get('color'),
                features=item.get('features'),
                age_group=item.get('age_group'),
                animal_type=item.get('animal_type'),
                embedding=None,
                source=item.get('source'),
                has_mask=item.get('has_mask'),
                has_bbox=item.get('has_bbox')
            )

# 단일 인스턴스 생성
clip_service = CLIPService()

<<<<<<< HEAD
# Numpy 배열을 JSON으로 직렬화하기 위한 커스텀 인코더
class NumpyArrayEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return json.JSONEncoder.default(self, obj)

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
logger.info(f"모델: {clip_service.model.__class__.__name__}, 디바이스: {clip_service.device}")
