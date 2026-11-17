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
import traceback
import time
import re
import threading

from postgrest.exceptions import APIError
from rpc_paging import DEFAULT_PAGE_SIZE, call_with_timeout_retry, fetch_all_pages
import public_filters as pf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 환경 변수 로드
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# SigLIP 1은 새 실행 경로에서 쓰지 않는다(기획 §4.2). 롤백할 때만 ENABLE_LEGACY_SIGLIP1=1로 켠다.
LEGACY_SIGLIP1_ENABLED = os.getenv("ENABLE_LEGACY_SIGLIP1", "0") == "1"

# 공공 검색 RPC를 한 번에 받는 행 수. Supabase API 설정의 'Max Rows'(기본 1000) 이하여야 한다.
# 대시보드에서 Max Rows를 더 작게 바꿨다면 같은 값을 환경 변수 SUPABASE_API_MAX_ROWS로 준다.
PUBLIC_SEARCH_PAGE_SIZE = int(os.getenv("SUPABASE_API_MAX_ROWS", str(DEFAULT_PAGE_SIZE)))


class LegacySiglip1Disabled(RuntimeError):
    """SigLIP 1 추론이 꺼져 있을 때 SigLIP 1 임베딩을 요청하면 난다."""

# Supabase 클라이언트 초기화
supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_KEY")
if not supabase_url or not supabase_key:
    raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in clip-app/backend/.env")
if not re.match(r"^[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?[A-Za-z0-9-_.+/=]*$", supabase_key):
    raise RuntimeError(
        "SUPABASE_KEY must be a Supabase JWT API key, such as the anon key or service_role key. "
        "The current value is not accepted by supabase-py."
    )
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
        # SigLIP 1 모델은 여기서 올리지 않는다. 롤백용 경로가 처음 쓸 때 _load_legacy_model()이 올린다.
        self.model_name = os.getenv("MODEL_NAME", "google/siglip-base-patch16-384")
        self.model = None
        self.processor = None
        self.device = None
        self._model_lock = threading.Lock()
        try:
            # Supabase 클라이언트를 인스턴스 변수로 할당
            self.supabase = supabase
            self.storage_client = storage_client

            # Storage 버킷 존재 확인 또는 생성 (선택적)
            self._ensure_storage_bucket_exists()
            self.sido_map = load_sido_map() # 시/도 매핑 정보 로드
            if not self.sido_map:
                logger.warning("Sido map이 비어있습니다. 시/도 필터링이 작동하지 않을 수 있습니다.")
            else:
                logger.info(f"CLIPService에 sido_map 성공적으로 로드됨: {len(self.sido_map)}개 항목.")
        except Exception as e:
            logger.error(f"Error initializing CLIPService (Supabase, storage, sido_map): {e}")
            raise

    def _load_legacy_model(self):
        """SigLIP 1 모델을 처음 쓸 때 한 번 올린다. 꺼져 있으면 LegacySiglip1Disabled를 낸다."""
        if not LEGACY_SIGLIP1_ENABLED:
            raise LegacySiglip1Disabled(
                "SigLIP 1 추론은 꺼져 있습니다. 롤백할 때만 ENABLE_LEGACY_SIGLIP1=1로 켭니다."
            )
        with self._model_lock:
            if self.model is None:
                logger.info(f"Loading legacy SigLIP 1 model: {self.model_name}")
                device = "cuda" if torch.cuda.is_available() else "cpu"
                model = AutoModel.from_pretrained(
                    self.model_name,
                    torch_dtype=torch.float32,
                    low_cpu_mem_usage=True
                ).to(device)
                model.eval()
                self.processor = AutoProcessor.from_pretrained(self.model_name)
                self.device = device
                self.model = model
                logger.info(f"Legacy SigLIP 1 model loaded on {device}.")

    def get_supabase_client(self):
        """Supabase 클라이언트 인스턴스를 반환합니다."""
        return self.supabase

    def _ensure_storage_bucket_exists(self):
        """Supabase Storage 버킷이 존재하는지 확인하고 없으면 생성 시도"""
        try:
            # supabase-py v2 방식: list_buckets() 사용
            buckets = self.storage_client.storage.list_buckets()
            bucket_exists = any(bucket.name == STORAGE_BUCKET_NAME for bucket in buckets)

            if not bucket_exists:
                logger.warning(f"Storage bucket '{STORAGE_BUCKET_NAME}' not found. Attempting to create.")
                # 버킷 생성 (public 인자 제거 - 대시보드에서 설정 가정)
                # storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME, public=True)
                self.storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME)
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
                 self.storage_client.storage.from_(STORAGE_BUCKET_NAME).upload(
                     path=destination_path,
                     file=f,
                     file_options={"content-type": content_type, "upsert": "true"} # 덮어쓰기 허용 유지
                 )

            # 공개 URL 생성
            public_url = self.storage_client.storage.from_(STORAGE_BUCKET_NAME).get_public_url(destination_path)

            logger.info(f"Image uploaded successfully: {image_path} -> {public_url}")
            return public_url

        except Exception as e:
            logger.error(f"Failed to upload image {image_path} to Supabase Storage: {e}")
            return None

    def generate_image_embedding(self, image_path: str) -> np.ndarray:
        """이미지에서 SigLIP 1 임베딩 벡터 생성 (롤백용, 꺼져 있으면 LegacySiglip1Disabled)"""
        self._load_legacy_model()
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
        """텍스트에서 SigLIP 1 임베딩 벡터 생성 (롤백용, 꺼져 있으면 LegacySiglip1Disabled)"""
        self._load_legacy_model()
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
            response = self.supabase.table("pet_embeddings").insert(data).execute()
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
            response = self.supabase.rpc(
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

    def search_public_api_by_embedding_siglip2(
        self,
        query_embedding: List[float],
        sido_code: Optional[str] = None,
        animal_type: Optional[str] = None,
        match_threshold: float = 0.1,
        match_count: int = 10000,
        or_filters: Optional[List[str]] = None,
        select_columns: Optional[List[str]] = None,
    ) -> Tuple[List[Dict], Dict]:
        """Search the SigLIP 2 vector columns without changing the v1 path.

        or_filters: PostgREST `or` 조건 목록(public_filters.postgrest_filter_groups). DB가 RPC 결과를 거른다.
        select_columns: 받을 칸 목록(public_filters.PUBLIC_SEARCH_RESULT_COLUMNS).
        둘 다 없으면(기본값) 지금까지와 같은 요청이다(평가 도구 breed_eval_stage6 등이 이 경로를 쓴다).
        """
        start_time = time.perf_counter()

        if not isinstance(query_embedding, list) or len(query_embedding) != 1152:
            raise ValueError("SigLIP 2 query embedding must be a 1152-item list.")
        if not np.isfinite(np.asarray(query_embedding, dtype=np.float32)).all():
            raise ValueError("SigLIP 2 query embedding contains NaN or Inf.")

        actual_sido_prefix = None
        if sido_code and self.sido_map:
            actual_sido_prefix = self.sido_map.get(sido_code)
            if not actual_sido_prefix:
                logger.warning(
                    "Sido code %s was not found. Searching all regions.",
                    sido_code,
                )
        elif sido_code:
            logger.warning(
                "Sido map is unavailable for code %s. Searching all regions.",
                sido_code,
            )

        rpc_function_name = "match_api_animal_data_siglip2"
        params = {
            "query_embedding": query_embedding,
            "match_threshold": float(match_threshold),
            "match_count": int(match_count),
            "p_org_name_prefix": actual_sido_prefix,
            "p_animal_type": animal_type,
        }

        logger.info(
            "Calling SigLIP 2 RPC '%s' with threshold=%s count=%s",
            rpc_function_name,
            params["match_threshold"],
            params["match_count"],
        )

        # Supabase는 한 번에 PUBLIC_SEARCH_PAGE_SIZE(Max Rows)행까지만 주므로 쪽 단위로 이어서 받는다.
        # 순서를 (유사도 내림차순, desertionno)로 고정해야 동점 행이 쪽 사이에서 빠지거나 겹치지 않는다.
        # DB 캐시가 식은 뒤 첫 요청이 8초 제한(57014)에 걸리는 일이 있어, 그때만 같은 쪽을 한 번 더 부른다
        # (기획 261117_검색_시간초과_기획.md 1단계). 첫 시도가 데이터를 메모리에 올려 두 번째는 대개 빠르다.
        pages_fetched = 0

        def fetch_page(start: int, end: int):
            nonlocal pages_fetched
            pages_fetched += 1

            def request_page():
                builder = pf.apply_search_request_options(
                    self.supabase.rpc(rpc_function_name, params),
                    or_filters=or_filters,
                    select_columns=select_columns,
                )
                return (
                    builder
                    .order("similarity", desc=True)
                    .order("desertionno")
                    .range(start, end)
                    .execute()
                    .data
                )

            return call_with_timeout_retry(
                request_page,
                retries=1,
                exc_types=(APIError,),
                logger=logger,
                label="Public search RPC",
            )

        results = fetch_all_pages(fetch_page, params["match_count"], PUBLIC_SEARCH_PAGE_SIZE)
        processing_time_ms = (time.perf_counter() - start_time) * 1000

        query_info = {
            "sido_code_sent": sido_code,
            "sido_org_name_prefix_used": actual_sido_prefix,
            "animal_type_sent": animal_type,
            "match_threshold": float(match_threshold),
            "match_count": int(match_count),
            "embedding_dim_assumed": 1152,
            "model_name_used_for_embedding": os.getenv(
                "SIGLIP2_MODEL_NAME",
                "google/siglip2-so400m-patch16-384",
            ),
            "embedding_model_version": "siglip2",
            "results_count": len(results),
            "rpc_pages_fetched": pages_fetched,
            "processing_time_ms": processing_time_ms,
        }
        return results, query_info

    def get_embedding_details_by_id(self, result_id: int) -> Optional[Dict]:
        """ID를 사용하여 Supabase에서 특정 임베딩의 상세 정보 조회 (image_url 포함)"""
        try:
            response = self.supabase.table("pet_embeddings") \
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

# Numpy 배열을 JSON으로 직렬화하기 위한 커스텀 인코더
class NumpyArrayEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return json.JSONEncoder.default(self, obj)

logger.info(
    "CLIPService ready (Supabase). SigLIP 1 model: %s",
    "loads on first use" if LEGACY_SIGLIP1_ENABLED else "disabled",
)
