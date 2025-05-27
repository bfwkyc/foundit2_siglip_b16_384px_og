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

    def _ensure_storage_bucket_exists(self):
        """Supabase Storage 버킷이 존재하는지 확인하고 없으면 생성 시도"""
        try:
            # supabase-py v2 방식: list_buckets() 사용
            buckets = storage_client.storage.list_buckets()
            bucket_exists = any(bucket.name == STORAGE_BUCKET_NAME for bucket in buckets)

            if not bucket_exists:
                logger.warning(f"Storage bucket '{STORAGE_BUCKET_NAME}' not found. Attempting to create.")
                # 버킷 생성 (public 인자 제거 - 대시보드에서 설정 가정)
                # storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME, public=True)
                storage_client.storage.create_bucket(id=STORAGE_BUCKET_NAME)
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
                 storage_client.storage.from_(STORAGE_BUCKET_NAME).upload(
                     path=destination_path,
                     file=f,
                     file_options={"content-type": content_type, "upsert": "true"} # 덮어쓰기 허용 유지
                 )

            # 공개 URL 생성
            public_url = storage_client.storage.from_(STORAGE_BUCKET_NAME).get_public_url(destination_path)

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
            response = supabase.table("pet_embeddings").insert(data).execute()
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
            response = supabase.rpc(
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
            # "query_embedding": query_embedding.tolist(), 
            "match_threshold": match_threshold,
        }

        # query_embedding 추가 (중요!)
        if query_embedding is not None: # 변수명이 query_embedding으로 되어 있을 수 있음, 확인 필요 -> query_embedding으로 가정하고 진행
            params["query_embedding"] = query_embedding.tolist() # 함수 파라미터 명이 query_embedding 이라면 그것으로 사용
        else:
            logger.error("query_embedding (or image_embedding) is None, cannot call Supabase RPC.")
            return {"error": "query_embedding (or image_embedding) is missing"}

        # match_count는 None이 아닐 경우에만 params에 추가
        if match_count is not None:
            params["match_count"] = match_count
        else: # 기본값 설정 (예: 10) - Supabase 함수 기본값에 의존할 수도 있음
            params["match_count"] = 10 # 또는 함수에서 정의된 기본값 사용
            logger.info(f"match_count is None, using default value: {params['match_count']}")

        # embedding_dim 파라미터 추가
        params["embedding_dim"] = embedding_dim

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

logger.info(f"모델: {clip_service.model.__class__.__name__}, 디바이스: {clip_service.device}")
