# Backend script to fetch data from public API, process it, and store in Supabase DB.
# Placeholder for now. 
# num_of_rows

import os
import atexit
import requests
from dotenv import load_dotenv
from supabase import create_client, Client
from PIL import Image
from transformers import AutoProcessor, AutoModel
import torch
import datetime # Added for timestamp
import ssl # For TLS context
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager
import logging # 로깅 라이브러리 추가
import traceback # 스택 트레이스 로깅을 위해 추가
import time
from siglip2_service import get_siglip2_service

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
SCRIPT_START_TIME = time.perf_counter()


def log_script_elapsed_time() -> None:
    elapsed_seconds = time.perf_counter() - SCRIPT_START_TIME
    logging.info(
        "api_to_db.py total elapsed time: %.2f seconds",
        elapsed_seconds,
    )


atexit.register(log_script_elapsed_time)

# Custom HTTPAdapter to force TLS version and adjust ciphers
class CustomTLSAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False):
        # Create a custom SSL context
        context = ssl.create_default_context()
        # context.ssl_version = ssl.PROTOCOL_TLSv1_2 # Already tried, can be redundant or part of default context
        context.set_ciphers('DEFAULT@SECLEVEL=1') # Lower security level, more compatible ciphers
        # Alternatively, try a specific list if the above doesn't work, e.g.:
        # context.set_ciphers('ECDHE+AESGCM:CHACHA20') # Modern ciphers
        # Or be more permissive for older servers (less secure):
        # context.set_ciphers('ALL')

        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_context=context # Use the custom SSL context
        )

# Load environment variables from .env file
load_dotenv()

# Get environment variables
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
PUBLIC_API_SERVICE_KEY = os.environ.get("PUBLIC_API_SERVICE_KEY")
MODEL_NAME = os.environ.get("MODEL_NAME") # Already in .env, will be used for CLIP

TARGET_TABLE_NAME = "api_animal_data_siglip_b_16_384px" # 대상 테이블 이름 변경
PUBLIC_API_NUM_ROWS_ENV = "PUBLIC_API_NUM_ROWS"

# Initialize Supabase client
supabase: Client | None = None
if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
        logging.info("Supabase client initialized successfully.")
    except Exception as e:
        logging.error(f"Error initializing Supabase client: {e}")
        logging.error(traceback.format_exc())
        supabase = None
else:
    logging.warning("Supabase URL or Key is missing. Supabase client not initialized.")

# Initialize CLIP model and processor
device = "cuda" if torch.cuda.is_available() else "cpu"
logging.info(f"Using device: {device}")
clip_processor = None
clip_model = None
siglip2_service = None
try:
    clip_processor = AutoProcessor.from_pretrained(MODEL_NAME)
    clip_model = AutoModel.from_pretrained(MODEL_NAME).to(device)
    logging.info(f"CLIP model {MODEL_NAME} loaded successfully on {device}.")

    if device != "cuda":
        raise RuntimeError("api_to_db.py requires CUDA for SigLIP 2 dual embedding generation.")
    siglip2_service = get_siglip2_service()
    logging.info("SigLIP 2 service loaded for dual embedding generation.")
except Exception as e:
    logging.error(f"Error loading CLIP model: {e}")
    logging.error(traceback.format_exc())
    clip_processor = None
    clip_model = None
    siglip2_service = None

logging.info("Environment variables loaded.")
if not all([SUPABASE_URL, SUPABASE_KEY, PUBLIC_API_SERVICE_KEY, MODEL_NAME]):
    logging.warning("One or more environment variables are missing. Please check your .env file.")
else:
    logging.info(f"Supabase URL: {SUPABASE_URL[:30]}...")
    logging.info("Public API Service Key: configured")
    logging.info(f"CLIP Model Name: {MODEL_NAME}")
    logging.info(f"Target Supabase table: {TARGET_TABLE_NAME}")

# Placeholder for the rest of the script

def process_animal_data(api_item):
    """
    Processes a single animal item from the API response.
    Extracts metadata, downloads image, and generates CLIP embedding.

    Args:
        api_item (dict): A dictionary representing a single animal's data from the API.

    Returns:
        dict: A dictionary containing processed metadata and image embedding,
              or None if processing fails (e.g., image download or embedding error).
    """
    if not clip_model or not clip_processor:
        logging.error("CLIP model/processor not loaded. Cannot process animal data.")
        return None

    processed_data = {}
    try:
        # Map API fields to database columns based on "250515 개발 계획.md"
        # Ensure all keys in processed_data are lowercase to match DB column names
        processed_data['desertion_no'] = api_item.get('desertionNo')
        processed_data['happen_dt'] = api_item.get('happenDt')
        processed_data['happen_place'] = api_item.get('happenPlace')
        processed_data['kind_full_nm'] = api_item.get('kindFullNm', api_item.get('kindCd'))
        processed_data['up_kind_cd'] = api_item.get('upKindCd') or api_item.get('upkindCd')
        processed_data['up_kind_nm'] = api_item.get('upKindNm')
        processed_data['kind_cd'] = api_item.get('kindCd')
        processed_data['kind_nm'] = api_item.get('kindNm')
        processed_data['color_cd'] = api_item.get('colorCd')
        processed_data['age'] = api_item.get('age')
        processed_data['weight'] = api_item.get('weight')
        processed_data['notice_no'] = api_item.get('noticeNo')
        processed_data['notice_sdt'] = api_item.get('noticeSdt')
        processed_data['notice_edt'] = api_item.get('noticeEdt')
        
        image_url = api_item.get('popfile1')
        processed_data['popfile1'] = image_url
        processed_data['popfile2'] = api_item.get('popfile2')
        processed_data['rfid_cd'] = api_item.get('rfidCd')
        processed_data['process_state'] = api_item.get('processState')
        processed_data['sex_cd'] = api_item.get('sexCd')
        processed_data['neuter_yn'] = api_item.get('neuterYn')
        processed_data['special_mark'] = api_item.get('specialMark')
        processed_data['care_reg_no'] = api_item.get('careRegNo')
        processed_data['care_nm'] = api_item.get('careNm')
        processed_data['care_tel'] = api_item.get('careTel')
        processed_data['care_addr'] = api_item.get('careAddr')
        processed_data['care_owner_nm'] = api_item.get('careOwnerNm')
        processed_data['org_nm'] = api_item.get('orgNm')
        processed_data['etc_bigo'] = api_item.get('etcBigo')
        processed_data['upd_tm'] = api_item.get('updTm')

        if not image_url:
            logging.warning(f"No image URL (popfile1) for desertion_no: {processed_data.get('desertion_no')}. Skipping embedding generation.")
            return None 

        logging.info(f"Downloading image for desertion_no: {processed_data.get('desertion_no')} from {image_url}")
        
        session = requests.Session()
        session.mount('http://', CustomTLSAdapter())
        session.mount('https://', CustomTLSAdapter())
        image_response = session.get(image_url, stream=True, timeout=10)
        image_response.raise_for_status()
        image = Image.open(image_response.raw).convert("RGB")
        embedding_total_ms = 0.0
        popfile1_embedding_start = time.perf_counter()

        with torch.no_grad():
            inputs = clip_processor(text=None, images=image, return_tensors="pt", padding=True)
            inputs = {k: v.to(device) for k, v in inputs.items()}
            image_features = clip_model.get_image_features(**inputs)
            
            # Sigmoid Activation and L2 Normalization
            # image_features = torch.sigmoid(image_features) # Sigmoid activation REMOVED
            image_features = torch.nn.functional.normalize(image_features, p=2, dim=-1) # L2 normalization
            
        embedding = image_features.cpu().numpy().flatten().tolist()
        embedding_dimension = len(embedding)
        processed_data['image_embedding'] = embedding
        logging.info(f"Successfully generated embedding for desertion_no: {processed_data.get('desertion_no')}. Dimension: {embedding_dimension}")

        processed_data['image_embedding_siglip2'] = None
        processed_data['image_embedding_siglip2_status'] = 'pending'
        processed_data['image_embedding_siglip2_error'] = None
        processed_data['image_embedding_siglip2_created_at'] = None
        try:
            siglip2_embedding = siglip2_service.generate_image_embedding_from_image(image)
            processed_data['image_embedding_siglip2'] = siglip2_embedding.tolist()
            processed_data['image_embedding_siglip2_status'] = 'completed'
            processed_data['image_embedding_siglip2_created_at'] = (
                datetime.datetime.now(datetime.timezone.utc).isoformat()
            )
            logging.info(
                f"Successfully generated SigLIP 2 embedding for "
                f"desertion_no: {processed_data.get('desertion_no')}. "
                f"Dimension: {len(processed_data['image_embedding_siglip2'])}"
            )
        except Exception as siglip2_error:
            logging.error(
                f"Failed to generate SigLIP 2 popfile1 embedding for "
                f"desertion_no: {processed_data.get('desertion_no')}: "
                f"{siglip2_error}"
            )
            logging.error(traceback.format_exc())
            processed_data['image_embedding_siglip2_status'] = 'failed'
            processed_data['image_embedding_siglip2_error'] = (
                f"{type(siglip2_error).__name__}: {siglip2_error}"
            )[:2000]

        popfile1_embedding_ms = (
            time.perf_counter() - popfile1_embedding_start
        ) * 1000
        embedding_total_ms += popfile1_embedding_ms
        logging.info(
            f"Embedding time for popfile1, desertion_no: "
            f"{processed_data.get('desertion_no')}: "
            f"{popfile1_embedding_ms:.2f} ms"
        )

        # popfile2 임베딩은 신규 API 데이터 저장 시 함께 생성합니다.
        # popfile2 처리 실패가 popfile1 기반 데이터 저장까지 중단시키지 않도록
        # 상태와 오류를 row에 기록하고 계속 진행합니다.
        popfile2_url = processed_data.get('popfile2')
        processed_data['image_embedding_2_status'] = 'pending'
        processed_data['image_embedding_2_error'] = None
        processed_data['image_embedding_2_created_at'] = None

        if not popfile2_url:
            processed_data['image_embedding_2_status'] = 'failed'
            processed_data['image_embedding_2_error'] = 'popfile2 URL is missing'
            logging.warning(
                f"No image URL (popfile2) for desertion_no: "
                f"{processed_data.get('desertion_no')}"
            )
            processed_data['image_embedding_2_siglip2_status'] = 'failed'
            processed_data['image_embedding_2_siglip2_error'] = (
                'popfile2 URL is missing'
            )
            processed_data['image_embedding_2_siglip2_created_at'] = None
        else:
            popfile2_embedding_start = time.perf_counter()
            try:
                logging.info(
                    f"Generating popfile2 embedding for desertion_no: "
                    f"{processed_data.get('desertion_no')}"
                )
                popfile2_response = session.get(popfile2_url, stream=True, timeout=10)
                popfile2_response.raise_for_status()
                popfile2_image = Image.open(popfile2_response.raw).convert("RGB")

                with torch.no_grad():
                    popfile2_inputs = clip_processor(
                        text=None,
                        images=popfile2_image,
                        return_tensors="pt",
                        padding=True,
                    )
                    popfile2_inputs = {
                        key: value.to(device)
                        for key, value in popfile2_inputs.items()
                    }
                    popfile2_features = clip_model.get_image_features(
                        **popfile2_inputs
                    )
                    popfile2_features = torch.nn.functional.normalize(
                        popfile2_features,
                        p=2,
                        dim=-1,
                    )

                popfile2_embedding = (
                    popfile2_features.cpu().numpy().flatten().tolist()
                )
                popfile2_dimension = len(popfile2_embedding)
                if popfile2_dimension != 768:
                    raise ValueError(
                        f"Expected popfile2 embedding dimension 768, "
                        f"got {popfile2_dimension}"
                    )

                processed_data['image_embedding_2'] = popfile2_embedding
                processed_data['image_embedding_2_siglip2'] = None
                processed_data['image_embedding_2_siglip2_status'] = 'pending'
                processed_data['image_embedding_2_siglip2_error'] = None
                processed_data['image_embedding_2_siglip2_created_at'] = None
                try:
                    siglip2_embedding_2 = (
                        siglip2_service.generate_image_embedding_from_image(
                            popfile2_image
                        )
                    )
                    processed_data['image_embedding_2_siglip2'] = (
                        siglip2_embedding_2.tolist()
                    )
                    processed_data['image_embedding_2_siglip2_status'] = 'completed'
                    processed_data['image_embedding_2_siglip2_created_at'] = (
                        datetime.datetime.now(datetime.timezone.utc).isoformat()
                    )
                    logging.info(
                        f"Successfully generated SigLIP 2 embedding for "
                        f"popfile2, desertion_no: "
                        f"{processed_data.get('desertion_no')}. Dimension: "
                        f"{len(processed_data['image_embedding_2_siglip2'])}"
                    )
                except Exception as siglip2_error:
                    logging.error(
                        f"Failed to generate SigLIP 2 popfile2 embedding for "
                        f"desertion_no: "
                        f"{processed_data.get('desertion_no')}: "
                        f"{siglip2_error}"
                    )
                    logging.error(traceback.format_exc())
                    processed_data['image_embedding_2_siglip2_status'] = 'failed'
                    processed_data['image_embedding_2_siglip2_error'] = (
                        f"{type(siglip2_error).__name__}: {siglip2_error}"
                    )[:2000]

                processed_data['image_embedding_2_status'] = 'completed'
                processed_data['image_embedding_2_created_at'] = (
                    datetime.datetime.now(datetime.timezone.utc).isoformat()
                )
                logging.info(
                    f"Successfully generated popfile2 embedding for "
                    f"desertion_no: {processed_data.get('desertion_no')}. "
                    f"Dimension: {popfile2_dimension}"
                )
            except Exception as popfile2_error:
                processed_data['image_embedding_2_status'] = 'failed'
                processed_data['image_embedding_2_error'] = (
                    f"{type(popfile2_error).__name__}: {popfile2_error}"
                )[:2000]
                processed_data['image_embedding_2_created_at'] = None
                logging.error(
                    f"Failed to generate popfile2 embedding for "
                    f"desertion_no {processed_data.get('desertion_no')}: "
                    f"{popfile2_error}"
                )
                logging.error(traceback.format_exc())

            popfile2_embedding_ms = (
                time.perf_counter() - popfile2_embedding_start
            ) * 1000
            embedding_total_ms += popfile2_embedding_ms
            logging.info(
                f"Embedding time for popfile2, desertion_no: "
                f"{processed_data.get('desertion_no')}: "
                f"{popfile2_embedding_ms:.2f} ms"
            )

        logging.info(
            f"Total embedding time for desertion_no: "
            f"{processed_data.get('desertion_no')}: "
            f"{embedding_total_ms:.2f} ms"
        )
        return processed_data

    except requests.exceptions.RequestException as e:
        logging.error(f"Error downloading image {image_url if 'image_url' in locals() else 'unknown URL'} for desertion_no {processed_data.get('desertion_no')}: {e}")
        logging.error(traceback.format_exc())
        return None
    except IOError as e:
        logging.error(f"Error opening image {image_url if 'image_url' in locals() else 'unknown URL'} for desertion_no {processed_data.get('desertion_no')}: {e}")
        logging.error(traceback.format_exc())
        return None
    except Exception as e:
        logging.error(f"An unexpected error occurred during processing of desertion_no {processed_data.get('desertion_no')}: {e}")
        logging.error(traceback.format_exc())
        return None

def save_to_supabase(animal_data_with_embedding):
    """
    Saves the processed animal data (metadata + embedding) to the Supabase DB.
    Skips if desertion_no already exists.

    Args:
        animal_data_with_embedding (dict): The animal data to save.

    Returns:
        bool: True if data was saved or skipped due to existing entry, False on error.
    """
    if not supabase:
        logging.error("Supabase client is not initialized. Cannot save data.")
        return False

    try:
        # Check if the record already exists
        # Ensure 'desertion_no' is used as the key if that's how it's stored in the dictionary
        desertion_no_to_check = animal_data_with_embedding.get('desertion_no')
        if not desertion_no_to_check:
            logging.error("Error: desertion_no is missing in the data to be saved.")
            return False

        # Corrected usage: Use .select() with .eq() and .execute()
        # Query to check if the desertion_no already exists
        response = supabase.table(TARGET_TABLE_NAME).select('desertionno').eq('desertionno', desertion_no_to_check).execute()
        
        # Check if response.data is not empty, meaning the record exists
        if response.data:
            existing_row_update = {
                'api_data_retrieved_at': datetime.datetime.now(
                    datetime.timezone.utc
                ).isoformat(),
                'db_updated_at': datetime.datetime.now(
                    datetime.timezone.utc
                ).isoformat(),
            }
            for key in [
                'image_embedding_siglip2',
                'image_embedding_siglip2_status',
                'image_embedding_siglip2_error',
                'image_embedding_siglip2_created_at',
                'image_embedding_2',
                'image_embedding_2_siglip2',
                'image_embedding_2_status',
                'image_embedding_2_error',
                'image_embedding_2_created_at',
                'image_embedding_2_siglip2_status',
                'image_embedding_2_siglip2_error',
                'image_embedding_2_siglip2_created_at',
            ]:
                if key in animal_data_with_embedding:
                    existing_row_update[key] = animal_data_with_embedding[key]

            if existing_row_update:
                supabase.table(TARGET_TABLE_NAME).update(
                    existing_row_update
                ).eq('desertionno', desertion_no_to_check).execute()
                logging.info(
                    f"Data for desertion_no {desertion_no_to_check} already exists. "
                    f"Updated embeddings and synchronization timestamps."
                )
            return True

        # animal_data_with_embedding의 키는 snake_case (예: 'desertion_no', 'api_data_retrieved_at')
        # DB 컬럼명은 대부분 소문자(언더스코어 없음), 일부는 snake_case (예: 'desertionno', 'api_data_retrieved_at')

        # api_data_retrieved_at는 여기서 설정 또는 이미 animal_data_with_embedding에 포함되어 있을 수 있음
        if 'api_data_retrieved_at' not in animal_data_with_embedding:
            animal_data_with_embedding['api_data_retrieved_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        
        data_to_insert_db_keys = {}
        for py_key, value in animal_data_with_embedding.items():
            if py_key == 'kind_full_nm': # DB에 없는 컬럼이므로 제외
                continue

            # DB 컬럼명으로 변환
            if py_key in [
                'api_data_retrieved_at',
                'db_created_at',
                'db_updated_at',
                'image_embedding',
                'image_embedding_2',
                'image_embedding_siglip2',
                'image_embedding_2_siglip2',
                'image_embedding_2_status',
                'image_embedding_2_error',
                'image_embedding_2_created_at',
                'image_embedding_siglip2_status',
                'image_embedding_siglip2_error',
                'image_embedding_siglip2_created_at',
                'image_embedding_2_siglip2_status',
                'image_embedding_2_siglip2_error',
                'image_embedding_2_siglip2_created_at',
            ]:
                db_column_name = py_key # 이 컬럼들은 Python snake_case와 DB 컬럼명이 동일
            else:
                db_column_name = py_key.lower().replace('_', '') # 나머지는 소문자화 및 언더스코어 제거
            
            data_to_insert_db_keys[db_column_name] = value

        insert_response = supabase.table(TARGET_TABLE_NAME).insert(data_to_insert_db_keys).execute()

        # Check if insert_response.data is not empty and handle potential errors
        if insert_response.data:
            logging.info(f"Successfully saved data for desertion_no {desertion_no_to_check} to {TARGET_TABLE_NAME}.")
            return True
        else:
            # Handle cases where insert_response.data might be empty or error occurred
            # Supabase client usually raises an exception on error, but good to check.
            logging.error(f"Failed to save data for desertion_no {desertion_no_to_check} to {TARGET_TABLE_NAME}. Response: {insert_response}")
            return False

    except Exception as e:
        logging.error(f"Error saving data for desertion_no {animal_data_with_embedding.get('desertion_no', 'N/A')} to {TARGET_TABLE_NAME}: {e}")
        logging.error(traceback.format_exc())
        return False

def get_public_api_num_rows() -> int:
    """Return the public API row count from the environment."""
    raw_value = os.getenv(PUBLIC_API_NUM_ROWS_ENV, "10")
    try:
        num_of_rows = int(raw_value)
    except ValueError as exc:
        raise ValueError(
            f"{PUBLIC_API_NUM_ROWS_ENV} must be an integer: {raw_value}"
        ) from exc

    if num_of_rows < 1:
        raise ValueError(
            f"{PUBLIC_API_NUM_ROWS_ENV} must be greater than 0: {num_of_rows}"
        )
    return num_of_rows


def fetch_recent_animals(api_key, num_of_rows=None):
    """
    Fetches the most recently registered lost animals from the public API.

    Args:
        api_key (str): The API key for the public API.
        num_of_rows (int): The number of rows to fetch.

    Returns:
        list: A list of animal items if successful, None otherwise.
    """
    if num_of_rows is None:
        num_of_rows = get_public_api_num_rows()

    logging.info(f"Fetching {num_of_rows} recent animals from public API.")
    base_url = "https://apis.data.go.kr/1543061/abandonmentPublicService_v2/abandonmentPublic_v2"
    params = {
        "serviceKey": decode_service_key(api_key),
        "_type": "json",
        "numOfRows": str(num_of_rows),
        "pageNo": "1",
        # "upkind": "417000" # 예: 개만 가져오려면
    }
    
    # SSL 문제를 피하기 위해 custom adapter 사용
    session = requests.Session()
    session.mount('http://', CustomTLSAdapter())
    session.mount('https://', CustomTLSAdapter())

    try:
        response = session.get(base_url, params=params, timeout=30) # 타임아웃 증가
        response.raise_for_status() # 오류 발생 시 예외 발생
        logging.info(f"API call successful. Status code: {response.status_code}")
        
        data = response.json()
        if data.get("response", {}).get("header", {}).get("resultCode") == "00":
            items = data.get("response", {}).get("body", {}).get("items", {}).get("item", [])
            if not isinstance(items, list): # 항목이 하나일 경우 dict로 올 수 있음
                items = [items]
            logging.info(f"Successfully fetched {len(items)} items from API.")
            return items
        else:
            error_msg = data.get("response", {}).get("header", {}).get("resultMsg", "Unknown API error")
            logging.error(f"API error: {error_msg} (ResultCode: {data.get('response', {}).get('header', {}).get('resultCode')})")
            return None
    except requests.exceptions.Timeout:
        logging.error(f"API call timed out after 30 seconds.")
        logging.error(traceback.format_exc())
        return None
    except requests.exceptions.RequestException as e:
        logging.error(f"API call failed: {e}")
        logging.error(traceback.format_exc())
        return None
    except ValueError as e: # JSON 디코딩 오류 처리
        logging.error(f"Error decoding JSON response from API: {e}")
        logging.error(traceback.format_exc())
        return None

def decode_service_key(encoded_key):
    # 실제 환경에서는 URL 디코딩이 필요할 수 있으나, .env에 이미 디코딩된 키를 저장하는 것을 권장
    # from urllib.parse import unquote
    # return unquote(encoded_key)
    return encoded_key # .env에 정상적인 키가 있다고 가정

def main():
    logging.info("Starting api_to_db.py script.")
    if not supabase:
        logging.error("Supabase client not initialized. Exiting script.")
        return

    if not clip_model or not clip_processor:
        logging.error("CLIP model/processor not loaded. Exiting script.")
        return

    if not siglip2_service:
        logging.error("SigLIP 2 service not loaded. Exiting script.")
        return

    if not PUBLIC_API_SERVICE_KEY:
        logging.error("Public API Service Key is missing. Exiting script.")
        return

    # 테스트 실행에서는 최근 API 1페이지에서 5개만 가져옵니다.
    animals = fetch_recent_animals(PUBLIC_API_SERVICE_KEY)
    
    if animals:
        logging.info(f"Fetched {len(animals)} animals from the API.")
        saved_count = 0
        processed_count = 0
        skipped_due_to_error_count = 0

        for animal_api_data in animals:
            logging.info(f"--- Processing animal with desertionNo (from API): {animal_api_data.get('desertionNo')} ---")
            processed_animal = process_animal_data(animal_api_data)
            processed_count += 1
            
            if processed_animal:
                # desertion_no를 기준으로 DB에 저장 시도
                if save_to_supabase(processed_animal):
                    # save_to_supabase가 True를 반환하면 저장 성공 또는 이미 존재하여 건너뛴 경우
                    # 실제 저장된 경우만 카운트하려면 save_to_supabase의 반환값을 더 세분화해야 함
                    # 여기서는 Supabase 저장 시도 자체가 성공(또는 건너뛰기)한 경우로 간주
                    logging.info(f"Successfully handled (saved or skipped) data for desertion_no: {processed_animal.get('desertion_no')}")
                    # saved_count는 실제로 insert된 경우만 카운트하도록 save_to_supabase 수정 필요.
                    # 현재는 True면 그냥 넘어감. 실제 저장 여부는 save_to_supabase 로그로 확인.
                else:
                    logging.error(f"Failed to save data for desertion_no: {processed_animal.get('desertion_no')}")
                    skipped_due_to_error_count += 1
            else:
                logging.warning(f"Processing failed for animal with desertionNo (from API): {animal_api_data.get('desertionNo')}. Skipping save.")
                skipped_due_to_error_count += 1
        
        # 실제 저장된 카운트는 Supabase 로그나 DB 확인으로, 여기서는 시도/성공/실패/건너뛴 개수 요약
        logging.info(f"--- Summary ---")
        logging.info(f"Total items received from API: {len(animals)}")
        logging.info(f"Items attempted for processing: {processed_count}")
        # save_to_supabase가 True를 반환한 경우 (신규 저장 또는 중복으로 인한 건너뛰기)
        # 실제 INSERT된 개수를 알려면 save_to_supabase의 반환값 수정 필요
        # logging.info(f"Items successfully saved or skipped (already exists) in Supabase: {saved_count}")
        logging.info(f"Items skipped due to processing/saving errors: {skipped_due_to_error_count}")

    else:
        logging.warning("No animals fetched from the API or an error occurred during fetch.")
    
    logging.info("api_to_db.py script finished.")

if __name__ == "__main__":
    main()

# Next steps:
# 1. Implement process_animal_data(api_item) - DONE
# 2. Implement save_to_supabase(animal_data_with_embedding) - DONE
# 3. Implement the main execution logic to tie these functions together. - DONE
# 4. Thoroughly test the script.
# 5. Review field mappings in `process_animal_data` against `실제 API 응답 명세.md` if necessary.
