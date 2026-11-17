from flask import Flask, request, jsonify, abort, Response
from flask_cors import CORS
from werkzeug.utils import secure_filename
import os
import logging
import traceback
import json
import time
import math
import functools
import threading
from datetime import datetime
from clip_service import clip_service, LEGACY_SIGLIP1_ENABLED
# from clip_service import supabase # supabase 객체를 직접 사용하려면 주석 해제 또는 clip_service.supabase 사용
import tempfile
from dotenv import load_dotenv
import requests
from urllib.parse import unquote
import hashlib
import uuid
from io import BytesIO
import re
from postgrest.exceptions import APIError
import prompt_catalog as pc
import breed_priority as bp
import public_filters as pf
import search_result_cache as src
import image_proxy_guard as igp
import user_image_io as uio
from breed_classifier import get_breed_classifier, get_breed_classifier_status
from siglip2_service import (
    SIGLIP2_EMBEDDING_DIM,
    SIGLIP2_MODEL_NAME,
    SIGLIP2_MODEL_REVISION,
    get_siglip2_service,
)

# app.py 자체에서 백엔드 환경 변수를 명시적으로 로드합니다.
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Flask 앱 초기화
app = Flask(__name__)

CORS_ALLOWED_ORIGINS = [
    r"^http://localhost(:\d+)?$",
    r"^http://127\.0\.0\.1(:\d+)?$",
    r"^https://foundit2-siglip-b16-384px\.vercel\.app$",
    r"^https://foundit2-siglip-b16-384px-og-lime\.vercel\.app$",
    r"^https://foundit2-siglip-b16-384px-og-[a-z0-9-]+\.vercel\.app$",
]


CORS(
    app,
    origins=CORS_ALLOWED_ORIGINS,
    methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "ngrok-skip-browser-warning"],
)

# 설정
UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), 'clip_uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 허용 파일 확장자
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

# 앱 설정
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 최대 16MB 파일 허용

USER_IMAGE_TABLE = 'upload_user_siglip_b_16_384px'
# PostgreSQL unique_violation: 같은 image_hash를 두 요청이 동시에 처음 넣을 때 난다.
UNIQUE_VIOLATION = '23505'
# 공공 검색이 받는 최대 행 수(검색 RPC의 match_count 기본값). 품종 우선순위를 쓸 때는 항상 이 값을 쓴다.
# Supabase는 한 번에 1000행까지만 주므로 clip_service가 쪽 단위(.range)로 이어서 받는다.
PUBLIC_SEARCH_MAX_MATCH_COUNT = 10000
# 공공 검색 요청의 offset(정렬 뒤 몇 번째 행부터 보낼지) 상한(2026-11-17, 마지막 쪽에서 더 불러오기).
PUBLIC_SEARCH_MAX_OFFSET = 100000
# 더 불러오기용 쪽 표(page_token) 글자 수 상한(2026-11-18). 서버가 만드는 표는 43글자다.
PUBLIC_SEARCH_MAX_PAGE_TOKEN_LENGTH = 200

# 더 불러오기 결과 기억(2026-11-18, 기획 261118_더불러오기_결과기억_기획.md 2절). 프로세스 하나에 하나만 둔다.
# 설정(만료·개수)은 다른 검색 설정처럼 요청마다 읽고, 값이 바뀌면 새로 만든다(기억은 비워진다. 그래도 "miss"로 다시 검색하므로
# 동작은 맞다). 시험은 _public_search_result_cache_clock을 바꾸고 reset_public_search_result_cache()로 비운다.
_public_search_result_cache = None
_public_search_result_cache_lock = threading.Lock()
_public_search_result_cache_clock = time.monotonic


def get_public_search_result_cache(ttl_seconds, max_entries):
    """지금 설정에 맞는 결과 기억 저장소. 설정이 바뀌었으면 새로 만든다."""
    global _public_search_result_cache
    with _public_search_result_cache_lock:
        cache = _public_search_result_cache
        if cache is None or cache.ttl_seconds != ttl_seconds or cache.max_entries != max_entries:
            cache = src.ResultCache(ttl_seconds, max_entries, clock=_public_search_result_cache_clock)
            _public_search_result_cache = cache
        return cache


def reset_public_search_result_cache():
    """기억을 버린다(시험용). 다음 요청이 지금 설정·시계로 새로 만든다."""
    global _public_search_result_cache
    with _public_search_result_cache_lock:
        _public_search_result_cache = None

# SigLIP 1 CLIPService singleton is imported from clip_service (Supabase 연결용, SigLIP 1 모델은 롤백 때만).
siglip2_service_instance = None
_siglip2_lock = threading.Lock()


def get_siglip2_embedding_service():
    """Return the SigLIP 2 service singleton (서버 시작 때 한 번 만든다).

    python app.py가 아닌 방식으로 띄워 첫 요청에서 만들 때도 동시 요청이 모델을 두 번 올리지 않게 잠근다.
    """
    global siglip2_service_instance
    if siglip2_service_instance is None:
        with _siglip2_lock:
            if siglip2_service_instance is None:
                siglip2_service_instance = get_siglip2_service()
    return siglip2_service_instance


def legacy_siglip1_route(view):
    """SigLIP 1 라우트는 ENABLE_LEGACY_SIGLIP1=1일 때만 동작하고, 아니면 410을 돌려준다(기획 §4.2)."""
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if not LEGACY_SIGLIP1_ENABLED:
            return jsonify({
                'error': 'SigLIP 1 경로는 꺼져 있습니다. /api/upload_user_image와 /api/search_public_animals(SigLIP 2)를 쓰세요.'
            }), 410
        return view(*args, **kwargs)
    return wrapper


def ai_animal_type_fields(embedding):
    """(공개 응답 칸, DB 칸) 형태로 SigLIP 2 벡터의 AI 축종을 돌려준다.

    분류기를 만들지 못했거나 판별이 실패하면 예측 없이 돌려주고 업로드는 계속한다(기획 §14).
    """
    empty = ({'ai_predicted_animal_type': None, 'animal_type_candidates': []}, {})
    try:
        result = get_breed_classifier().classify_animal_type(embedding)
    except Exception as error:
        logger.warning(f"AI 축종 판별을 건너뜁니다: {type(error).__name__}: {error}")
        return empty
    return result.public_dict(), {
        'ai_predicted_animal_type': result.predicted,
        'prompt_catalog_version': result.meta['prompt_catalog_version'],
    }


@functools.lru_cache(maxsize=1)
def breed_code_animal_types():
    """breed_catalog.json의 정규화 품종 코드 → 축종(dog/cat/other)."""
    classes = pc.breed_classes(pc.load_json(pc.BREED_CATALOG_PATH))
    return {code: info['animal_type'] for code, info in classes.items()}


@functools.lru_cache(maxsize=1)
def breed_choices_by_animal_type():
    """직접 고르는 품종 목록: 축종(dog/cat) → [{breed_code, name_ko, breed_group_code}] (이름 가나다순).

    AI 추천 대상이 아닌 항목(uncertain 등)도 직접 선택에는 쓴다(기획 §11.2).
    """
    catalog = pc.load_json(pc.BREED_CATALOG_PATH)
    choices = {animal_type: {} for animal_type in pc.BREED_ANIMAL_TYPES}
    for entry in catalog['entries']:
        by_code = choices.get(entry['animal_type'])
        if by_code is None:
            continue
        by_code.setdefault(entry['normalized_breed_code'], {
            'breed_code': entry['normalized_breed_code'],
            'name_ko': entry['normalized_name_ko'],
            'breed_group_code': entry['normalized_breed_group_code'],
        })
    return {
        animal_type: sorted(by_code.values(), key=lambda item: (item['name_ko'], item['breed_code']))
        for animal_type, by_code in choices.items()
    }

def allowed_file(filename):
    """
    허용된 파일 확장자인지 확인
    """
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def parse_embedding_value(value, field_name):
    """Convert a Supabase vector response into a Python list."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field_name} 데이터 변환 실패") from exc

    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(f"{field_name} 데이터 형식이 올바르지 않습니다.")
    return value

@app.route('/api/health', methods=['GET'])
def health_check():
    """
    서버 상태 확인 엔드포인트. 모델이나 분류기를 새로 만들지 않고 지금 상태만 알려 준다.
    """
    legacy_model = os.getenv(
        'MODEL_NAME',
        'google/siglip-base-patch16-384',
    )
    service = siglip2_service_instance
    breed_classifier_status = get_breed_classifier_status()
    healthy = service is not None and breed_classifier_status['ready']
    return jsonify({
        'status': 'ok' if healthy else 'degraded',
        'model': SIGLIP2_MODEL_NAME,
        'active_model': SIGLIP2_MODEL_NAME,
        'legacy_model': legacy_model,
        'embedding_dim': SIGLIP2_EMBEDDING_DIM,
        'device': str(service.device) if service is not None else None,
        'siglip2': {
            'loaded': service is not None,
            'model': SIGLIP2_MODEL_NAME,
            'revision': SIGLIP2_MODEL_REVISION,
            'embedding_dim': SIGLIP2_EMBEDDING_DIM,
        },
        'breed_classifier': breed_classifier_status,
        'legacy_siglip1_enabled': LEGACY_SIGLIP1_ENABLED,
    })

@app.route('/api/models', methods=['GET'])
def get_models():
    """
    사용 가능한 모델 목록 반환
    """
    active_model = os.getenv(
        'SIGLIP2_MODEL_NAME',
        'google/siglip2-so400m-patch16-384',
    )
    legacy_model = os.getenv(
        'MODEL_NAME',
        'google/siglip-base-patch16-384',
    )
    return jsonify({
        'models': [active_model],
        'default': active_model,
        'active_model': active_model,
        'legacy_model': legacy_model,
        'embedding_dim': 1152,
    })

@app.route('/api/embed', methods=['POST'])
@legacy_siglip1_route
def embed():
    """
    이미지 및 텍스트 임베딩 생성
    """
    if 'image' not in request.files and 'text' not in request.form:
        return jsonify({'error': '이미지 파일 또는 텍스트가 필요합니다'}), 400
    
    # 이미지 처리
    image_embedding = None
    if 'image' in request.files:
        file = request.files['image']
        if file.filename != '' and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            try:
                image_embedding = clip_service.generate_image_embedding(filepath).tolist()
            finally:
                if os.path.exists(filepath):
                    os.remove(filepath)
    
    # 텍스트 처리
    text_embedding = None
    if 'text' in request.form:
        text = request.form['text']
        if text:
            text_embedding = clip_service.generate_text_embedding(text).tolist()
    
    # 결합된 임베딩
    combined_embedding = None
    if image_embedding and text_embedding:
        alpha = float(request.form.get('alpha', 0.6))
        combined_embedding = clip_service.combine_embeddings(
            image_embedding=image_embedding,
            text_embedding=text_embedding,
            alpha=alpha
        ).tolist()
    
    return jsonify({
        'image_embedding': image_embedding,
        'text_embedding': text_embedding,
        'combined_embedding': combined_embedding
    })

@app.route('/api/search', methods=['POST'])
@legacy_siglip1_route
def search():
    """
    이미지 및 텍스트로 검색
    """
    if 'image' not in request.files:
        return jsonify({'error': '이미지 파일이 필요합니다'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': '선택된 파일이 없습니다'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': '허용되지 않는 파일 형식입니다'}), 400
    
    # 텍스트 쿼리 (선택사항)
    text_query = request.form.get('text_query', '')
    
    # 가중치 (기본값 0.6)
    alpha = float(request.form.get('alpha', 0.6))
    
    # 결과 수 (기본값 20)
    count = int(request.form.get('count', 20))
    
    # 이미지 저장
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    try:
        # 검색 실행
        results = clip_service.search_by_image_and_text(
            image_path=filepath,
            text_query=text_query,
            alpha=alpha,
            match_count=count
        )
        
        return jsonify({
            'results': results,
            'query': {
                'image': filename,
                'text': text_query,
                'alpha': alpha
            }
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        # 임시 파일 삭제
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/api/store', methods=['POST'])
@legacy_siglip1_route
def store():
    """
    데이터베이스에 임베딩 저장
    """
    if 'image' not in request.files:
        return jsonify({'error': '이미지 파일이 필요합니다'}), 400
    
    file = request.files['image']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': '유효하지 않은 이미지 파일입니다'}), 400
    
    # 필수 메타데이터
    if 'breed' not in request.form:
        return jsonify({'error': '품종(breed) 정보가 필요합니다'}), 400
    
    breed = request.form['breed']
    color = request.form.get('color')
    features = request.form.get('features')
    age_group = request.form.get('age_group', '성체')  # 기본값은 '성체'
    animal_type = request.form.get('animal_type', '기타 동물')  # 기본값은 '기타 동물'
    
    # 이미지 저장
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    try:
        # 임베딩 생성 및 저장
        embedding = clip_service.generate_image_embedding(filepath)
        result = clip_service.store_embedding(
            image_path=filename,  # 실제 파일 경로가 아닌 파일명만 저장
            breed=breed,
            color=color,
            features=features,
            age_group=age_group,  # age_group 추가
            animal_type=animal_type,  # animal_type 추가
            embedding=embedding
        )
        
        return jsonify({
            'status': 'success',
            'data': result
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/api/process_dataset', methods=['POST'])
@legacy_siglip1_route
def process_dataset():
    """
    데이터셋 처리 및 임베딩 저장
    """
    if not request.is_json:
        return jsonify({'error': 'JSON 형식이 필요합니다'}), 400
    
    data = request.json
    if 'dataset_dir' not in data or 'metadata' not in data:
        return jsonify({'error': '데이터셋 경로와 메타데이터가 필요합니다'}), 400
    
    dataset_dir = data['dataset_dir']
    metadata = data['metadata']
    
    if not os.path.isdir(dataset_dir):
        return jsonify({'error': f'경로를 찾을 수 없습니다: {dataset_dir}'}), 400
    
    try:
        clip_service.batch_process_dataset(dataset_dir, metadata)
        return jsonify({
            'status': 'success',
            'processed_items': len(metadata)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/results/<int:result_id>', methods=['GET'])
def get_result_details(result_id):
    """
    특정 결과 ID에 대한 상세 정보 조회
    """
    try:
        details = clip_service.get_embedding_details_by_id(result_id)
        if details:
            return jsonify(details)
        else:
            # ID에 해당하는 데이터가 없으면 404 반환
            abort(404, description=f"Result ID {result_id} not found.")
    except Exception as e:
        logger.error(f"Error fetching details for result ID {result_id}: {e}")
        traceback.print_exc() # 개발 중 상세 오류 확인용
        return jsonify({'error': 'Internal server error while fetching details'}), 500

@app.route('/api/search_public_animals', methods=['POST'])
def search_public_animals():
    """
    업로드된 사용자 이미지의 임베딩을 기반으로 공공 API 데이터에서 유사 동물 검색
    이제 이미지 파일 대신 JSON으로 임베딩을 직접 받습니다.
    """
    start_time = time.time()
    logger.info("Search public animals endpoint called.")

    if not request.is_json:
        logger.warning("Search public animals: Request is not JSON.")
        return jsonify({'error': '요청 형식이 JSON이 아닙니다.'}), 400

    data = request.get_json()
    logger.info(f"Received data keys: {data.keys() if isinstance(data, dict) else 'Not a dict'}") # 받은 데이터의 키 로깅

    query_embedding = data.get('embedding')
    sido_code = data.get('sido')  # 프론트엔드에서 'sido'로 보냄
    animal_type = data.get('animal_type') # '축종' 필터 파라미터 추가
    configured_threshold = os.getenv('SIGLIP2_MATCH_THRESHOLD', '0.1')
    match_count = data.get('match_count', PUBLIC_SEARCH_MAX_MATCH_COUNT) # match_count 기본값은 10000
    # 2026-11-18 독립 검토: 결과 기억이 생기면서 받은 행을 10분 동안 들고 있으므로, 요청이 고른 개수가 메모리를 정하지 않게
    # 정수(bool 아님)만 받고 상한(PUBLIC_SEARCH_MAX_MATCH_COUNT)으로 자른다. 화면은 이 값을 보내지 않는다.
    if isinstance(match_count, bool) or not isinstance(match_count, int) or match_count < 1:
        logger.warning("Search public animals: invalid match_count: %r", match_count)
        return jsonify({'error': 'match_count는 1 이상의 정수여야 합니다.'}), 400
    match_count = min(match_count, PUBLIC_SEARCH_MAX_MATCH_COUNT)

    # query_embedding 타입 확인 및 검증 강화
    if not isinstance(query_embedding, list):
        logger.warning(f"Search public animals: Invalid type for embedding: {type(query_embedding)}. Expected list.")
        return jsonify({'error': '이미지 임베딩 형식이 올바르지 않습니다. 리스트(배열) 형식이어야 합니다.'}), 400
        
    if not query_embedding:
        logger.warning("Search public animals: Embedding list is empty.")
        return jsonify({'error': '이미지 임베딩이 비어 있습니다.'}), 400

    if len(query_embedding) != 1152:
        logger.warning(
            "Search public animals: Expected 1152 dimensions, got %s.",
            len(query_embedding),
        )
        return jsonify({
            'error': 'SigLIP 2 이미지 임베딩은 1,152차원이어야 합니다.'
        }), 400

    try:
        if not all(math.isfinite(float(value)) for value in query_embedding):
            raise ValueError("Embedding contains NaN or Inf")
    except (TypeError, ValueError):
        logger.warning("Search public animals: Embedding contains invalid values.")
        return jsonify({
            'error': '이미지 임베딩에 유효하지 않은 값이 포함되어 있습니다.'
        }), 400

    # 더 불러오기(2026-11-17, 기획 261116_결과순서_발견일_기획.md 8절): 같은 검색을 다시 하고 정렬 뒤 offset번째 행부터 보낸다.
    # 없거나 null이면 0. bool·소수(1000.0 포함)·문자열은 받지 않는다. 잘못된 값은 DB를 부르기 전에 400으로 끊는다.
    offset = data.get('offset')
    if offset is None:
        offset = 0
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= PUBLIC_SEARCH_MAX_OFFSET:
        logger.warning("Search public animals: invalid offset: %r", offset)
        return jsonify({'error': f'offset은 0 이상 {PUBLIC_SEARCH_MAX_OFFSET} 이하의 정수여야 합니다.'}), 400

    # 쪽 표(2026-11-18, 결과 기억): 없거나 null이면 쓰지 않는다. 1~200글자 문자열이 아니면 DB를 부르기 전에 400.
    # 서버가 모르는 표(만료·재시작·한도로 밀림)는 오류가 아니라 "miss"로 다시 검색한다.
    page_token = data.get('page_token')
    if page_token is not None and (
            not isinstance(page_token, str) or not 1 <= len(page_token) <= PUBLIC_SEARCH_MAX_PAGE_TOKEN_LENGTH):
        logger.warning("Search public animals: invalid page_token (type=%s)", type(page_token).__name__)
        return jsonify({'error': 'page_token 형식이 올바르지 않습니다.'}), 400

    # 품종 우선순위(기획 §10.2~10.3): breed_codes는 [사용자가 고른 품종, AI 후보…] 순서다.
    # 없거나 빈 목록이면 우선순위 없이 지금 방식(축종·지역 조건 안에서 이미지 유사도순)으로 검색한다.
    breed_codes = data.get('breed_codes')
    priority_groups = []
    group_tables = None
    if breed_codes is not None:
        try:
            group_tables = bp.get_group_tables()
        except Exception:
            logger.exception("Search public animals: 품종 카탈로그를 읽지 못했습니다.")
            return jsonify({'error': '품종 카탈로그를 읽지 못했습니다.'}), 500
        try:
            priority_groups = bp.priority_groups_from_request(breed_codes, animal_type, group_tables)
        except ValueError as error:
            logger.warning("Search public animals: invalid breed_codes: %s", error)
            return jsonify({'error': str(error)}), 400
    if priority_groups:
        # 그룹 구성원이 잘려 나가지 않도록 임계값을 넘는 행을 모두 받는다(클라이언트가 준 match_count는 쓰지 않는다).
        match_count = PUBLIC_SEARCH_MAX_MATCH_COUNT

    # sido_code는 필수가 아닐 수 있으므로, 없으면 None 또는 빈 문자열로 처리
    if sido_code == "": # 프론트엔드에서 '전체'의 경우 빈 문자열로 올 수 있음
        sido_code = None

    try:
        # 임계값은 클라이언트 입력이 아닌 백엔드 환경 변수만 사용합니다.
        match_threshold = float(configured_threshold)
    except (TypeError, ValueError):
        logger.error(
            "Invalid SIGLIP2_MATCH_THRESHOLD configuration: %s",
            configured_threshold,
        )
        return jsonify({'error': '서버의 SigLIP 2 유사도 임계값 설정이 올바르지 않습니다.'}), 500

    # 숨기기 규칙·상태 판정 설정(2026-11-15, 기획 261115_검색범위_상태표시_속도_기획.md 3·4절).
    # 임계값과 같이 설정이 잘못되면 검색하지 않고 500으로 답한다(값은 응답에 넣지 않는다).
    try:
        filter_settings = pf.read_filter_settings()
        stale_days = pf.read_stale_days()
    except pf.FilterConfigError as error:
        logger.error("Invalid public search filter configuration: %s", error)
        return jsonify({'error': '서버의 공공 검색 숨기기 설정이 올바르지 않습니다.'}), 500

    # 브라우저로 보낼 최대 행 수(2026-11-15, 기획 5절 (c), 기본 1000). 잘못되면 위 설정과 같이 500.
    try:
        max_results = pf.read_max_results()
    except pf.FilterConfigError as error:
        logger.error("Invalid public search result limit configuration: %s", error)
        return jsonify({'error': '서버의 공공 검색 결과 개수 설정이 올바르지 않습니다.'}), 500

    # 품종 그룹 안을 발견일 최근순으로 놓을 행 수(2026-11-15; 2026-11-17부터 기본은 None = 그룹 전체, 0이면 끔,
    # N이면 유사도 앞 N행만). 잘못되면 위 설정과 같이 500.
    try:
        group_recent_top = pf.read_group_recent_top()
    except pf.FilterConfigError as error:
        logger.error("Invalid public search group recent-top configuration: %s", error)
        return jsonify({'error': '서버의 공공 검색 품종 그룹 정렬 설정이 올바르지 않습니다.'}), 500

    # 더 불러오기 결과 기억 설정(2026-11-18). 잘못되면 위 설정과 같이 500.
    try:
        cache_ttl_seconds = pf.read_result_cache_ttl_seconds()
        cache_max_entries = pf.read_result_cache_max_entries()
    except pf.FilterConfigError as error:
        logger.error("Invalid public search result cache configuration: %s", error)
        return jsonify({'error': '서버의 공공 검색 결과 기억 설정이 올바르지 않습니다.'}), 500
    result_cache = get_public_search_result_cache(cache_ttl_seconds, cache_max_entries)

    # 조건 지문: 쪽 표가 같아도 결과를 바꾸는 조건이 하나라도 다르면 기억을 쓰지 않는다.
    # 임베딩·지역·축종·품종 코드에 더해, 같은 요청이라도 결과가 달라지는 값(검색 개수, 임계값, 숨기기·상태·그룹 정렬 설정)을 넣는다.
    # 보낼 행 수(max_results)는 자르기에만 쓰므로 넣지 않는다. 임베딩 원본은 기억하지 않는다.
    cache_entry = None
    fingerprint = None
    if result_cache.enabled:
        fingerprint = src.make_fingerprint(query_embedding, sido_code, animal_type, breed_codes, extra={
            'match_count': match_count,
            'match_threshold': match_threshold,
            'filter_settings': filter_settings,
            'stale_days': stale_days,
            'group_recent_top': group_recent_top,
        })
        if page_token is not None:
            cache_entry = result_cache.get(page_token, fingerprint)
    result_cache_state = 'off' if not result_cache.enabled else ('hit' if cache_entry is not None else 'miss')

    # 모델 차원 (SigLIP B/16 @384px는 768차원)
    # 이 값은 Supabase RPC 함수 호출 시 필요할 수 있습니다.
    # embedding_dim = 768 # clip_service 또는 설정에서 가져올 수 있도록 수정 가능

    if cache_entry is not None:
        # 기억이 있고 조건이 같다: DB 검색·숨기기·정렬·상태 코드를 건너뛰고 기억한 정렬 결과를 그대로 자른다.
        # 오류가 나도 아래 검색 경로와 같은 JSON 오류로 답하도록 try 안에 둔다(2026-11-18 독립 검토).
        try:
            total_count = len(cache_entry.rows)
            results = cache_entry.slice(offset, offset + max_results)
            end_offset = offset + len(results)
            results_truncated = end_offset < total_count
            processing_time_ms = (time.time() - start_time) * 1000
            logger.info(
                f"Public animals search served from result cache in {processing_time_ms:.2f} ms "
                f"(result_cache=hit, offset={offset}, returned={len(results)}, total={total_count})"
            )
            return jsonify({
                'results': results,
                'query_info': {
                    **cache_entry.info,
                    'breed_priority_counts': list(cache_entry.info.get('breed_priority_counts') or []),
                    # 이 요청은 DB를 부르지 않았다(기억한 info에는 첫 검색의 쪽 수가 들어 있다). 칸이 있을 때만 0으로 바꿔
                    # 응답 칸 모양은 DB 검색 때와 같게 둔다.
                    **({'rpc_pages_fetched': 0} if 'rpc_pages_fetched' in cache_entry.info else {}),
                    'returned_count': len(results),
                    'results_truncated': results_truncated,
                    'offset': offset,
                    'next_offset': end_offset if results_truncated else None,
                    'processing_time_ms': processing_time_ms,
                    # 남은 행이 있을 때만 같은 표를 다시 준다.
                    'page_token': page_token if results_truncated else None,
                    'result_cache': 'hit',
                }
            })
        except Exception as e:
            logger.error(f"Error while serving public animals search from result cache: {e}")
            logger.error(traceback.format_exc())
            return jsonify({'error': f'검색 중 오류 발생: {str(e)}'}), 500

    logger.info(f"Searching public animals with embedding, sido: {sido_code}, animal_type: {animal_type}, threshold: {match_threshold}, priority_groups: {len(priority_groups)}, offset: {offset}, result_cache: {result_cache_state}")

    try:
        # 숨길 행은 검색 RPC 요청의 PostgREST 조건으로 DB가 먼저 거른다(2026-11-14, 2026-11-15 규칙 바꿈).
        # 기본은 PUBLIC_SEARCH_HIDDEN_STATES(기본 `종료(반환)`)만 숨긴다. PUBLIC_SEARCH_HIDE_ENDED·
        # PUBLIC_SEARCH_HIDE_NOTICE_ENDED(기본 0)를 1로 두면 옛 동작(종료 전부·공고 기간 지남 숨김)이 더해진다(합집합).
        # 값이 없는 행은 거르지 않는다. 화면과 서버가 쓰는 칸만 받는다(public_filters.PUBLIC_SEARCH_RESULT_COLUMNS).
        # DB 함수는 바꾸지 않는다.
        now = datetime.now(pf.KOREA_TZ)
        today = pf.korea_today(now)
        status_cutoff = pf.stale_cutoff(now, stale_days)
        db_filters = pf.postgrest_filter_groups(filter_settings, today)

        # SigLIP 2 전용 RPC를 호출하며 기존 SigLIP 1 검색 경로는 보존합니다.
        results, query_info = clip_service.search_public_api_by_embedding_siglip2(
            query_embedding=query_embedding,
            sido_code=sido_code,
            animal_type=animal_type, # animal_type 파라미터 전달
            match_threshold=match_threshold,
            match_count=match_count,
            or_filters=db_filters,
            select_columns=list(pf.PUBLIC_SEARCH_RESULT_COLUMNS),
        )

        # 두 번째 안전장치: DB 조건을 통과한 경계 값(앞 공백 낀 처리 상태 등)도 같은 뜻으로 거른다.
        # (DB는 원래 값을 정확히 비교하고, 파이썬은 앞뒤 공백을 지운 값으로 비교한다.)
        # 걸러진 행이 있으면 로그만 남긴다(응답에는 숨긴 개수를 넣지 않는다).
        rows_from_db = len(results)
        results, hidden_counts = pf.filter_public_results(
            results, filter_settings['hide_ended'], filter_settings['hide_notice_ended'], today,
            hidden_states=filter_settings['hidden_states'],
        )
        if hidden_counts['hidden_ended'] or hidden_counts['hidden_state'] or hidden_counts['hidden_notice_ended']:
            logger.warning(
                "Public search safety filter removed rows that passed the DB filter: "
                "ended=%s state=%s notice_ended=%s rows_from_db=%s (check with public_data_format_check.py)",
                hidden_counts['hidden_ended'], hidden_counts['hidden_state'], hidden_counts['hidden_notice_ended'],
                rows_from_db,
            )
        query_info = {
            **query_info,
            'results_count': len(results),
        }

        # 우선순위 묶음이 있으면 [그룹1, 그룹2, 그룹3, 그 밖(유사도순)] 순서로 다시 정렬한다. 행은 빼거나 늘리지 않는다.
        # 각 그룹 안은 발견일 최근순(기본 그룹 전체, 설정하면 유사도 앞 group_recent_top행만)이다(breed_priority.py).
        breed_priority_counts = []
        if priority_groups:
            results, breed_priority_counts = bp.prioritize_by_breed_groups(
                results, priority_groups, group_tables.group_by_kindcd, recent_top=group_recent_top
            )

        # 각 행에 상태 코드(public_status)를 더한다(응답에서만, DB 칸 아님). 순서·다른 칸은 그대로다.
        # 공고 끝남 판정은 숨기기 규칙과 같은 함수·같은 한국 날짜(today)를 쓴다.
        results = pf.with_public_status(results, today, status_cutoff)

        # offset번째 행부터 max_results행만 보낸다(기획 5절 (c), 2026-11-17 offset 더함). 우선순위 정렬 뒤에 자르므로
        # 고른 품종 묶음이 먼저 남는다. results_count는 자르기 전 전체 개수, breed_priority_counts도 전체 목록 기준 그대로다.
        # results_truncated는 "이 묶음 뒤에 남은 행이 있다"는 뜻이다(offset 0이면 전과 같은 값).
        all_results = results
        total_count = len(results)
        results = results[offset:offset + max_results]
        end_offset = offset + len(results)
        results_truncated = end_offset < total_count

        # 결과 기억(2026-11-18): 남은 행이 있을 때만 자르기 전 정렬된 전체 행과 자르기 전 query_info를 기억하고 새 쪽 표를 준다
        # (남은 행이 없으면 더 불러올 일이 없어 메모리를 쓰지 않는다). 검색이 오류로 끝나면 여기까지 오지 않으므로 기억하지 않는다.
        new_page_token = None
        if result_cache.enabled and results_truncated:
            new_page_token = result_cache.put(fingerprint, all_results, {
                **query_info,
                'breed_priority_applied': bool(priority_groups),
                'breed_priority_counts': list(breed_priority_counts),
            })

        query_info['returned_count'] = len(results)
        query_info['results_truncated'] = results_truncated
        query_info['offset'] = offset
        query_info['next_offset'] = end_offset if results_truncated else None

        processing_time_ms = (time.time() - start_time) * 1000
        logger.info(
            f"Public animals search completed in {processing_time_ms:.2f} ms "
            f"(priority_counts={breed_priority_counts}, offset={offset}, returned={len(results)}, total={total_count}, "
            f"result_cache={result_cache_state})"
        )

        # 묶음 이름·점수는 브라우저로 보내지 않는다(기획 §12.2). 우선순위 그룹별 행 수만 알린다.
        return jsonify({
            'results': results,
            'query_info': {
                **query_info,
                'processing_time_ms': processing_time_ms,
                'breed_priority_applied': bool(priority_groups),
                'breed_priority_counts': breed_priority_counts,
                # 더 불러오기 때 같이 보낼 쪽 표(남은 행이 없거나 기능이 꺼져 있으면 null)와 기억 사용 여부
                # ("miss" = DB에서 검색함, 첫 검색 포함. "off" = 기능 꺼짐. "hit"는 위 기억 경로에서만).
                'page_token': new_page_token,
                'result_cache': result_cache_state,
            }
        })
    except Exception as e:
        logger.error(f"Error during public animals search: {e}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'검색 중 오류 발생: {str(e)}'}), 500

@app.route('/api/image-proxy', methods=['GET'])
def image_proxy():
    image_url = request.args.get('url')
    if not image_url:
        logger.error("Image URL is required for proxy.")
        return jsonify({'error': 'Image URL is required'}), 400

    decoded_url = unquote(image_url)
    decoded_url = decoded_url.strip() # URL 양 끝의 공백 제거

    # 공개 배포 전 보안(SSRF 방지): 허용 목록(기본 openapi.animal.go.kr)에 없는 주소는 가져오지 않는다.
    if not igp.image_proxy_allowed(decoded_url, igp.allowed_hosts_from_env()):
        logger.warning("Image proxy: 허용 목록에 없는 주소를 거절했습니다.")
        return jsonify({'error': '허용되지 않은 이미지 주소입니다.'}), 403

    logger.info(f"Proxying image from URL: {decoded_url}")

    try:
        # User-Agent를 설정하여 일부 서버의 접근 차단 방지 및 Expect 헤더 비활성화
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Expect': ''  # Expect 헤더 비활성화
        }
        # 리다이렉트는 따라가지 않는다(허용된 주소가 안쪽 주소로 돌려 보내는 우회 방지).
        response = requests.get(decoded_url, headers=headers, stream=True, timeout=10, allow_redirects=False)
        if 300 <= response.status_code < 400:
            logger.warning(f"Image proxy: 리다이렉트 응답({response.status_code})은 따라가지 않습니다.")
            return jsonify({'error': '이미지 서버가 다른 주소로 안내해 가져올 수 없습니다.'}), 502
        response.raise_for_status()  # HTTP 오류 발생 시 예외 발생

        # 원본 Content-Type 유지 및 CORS 헤더 추가
        content_type = response.headers.get('Content-Type', 'image/jpeg') # 기본값을 image/jpeg로 설정
        
        # Flask Response 객체 생성
        flask_response = Response(response.iter_content(chunk_size=8192), content_type=content_type)
        flask_response.headers['Access-Control-Allow-Origin'] = '*' # CORS 헤더 추가
        
        logger.info(f"Successfully proxied image from {decoded_url} with Content-Type: {content_type}")
        return flask_response

    except requests.exceptions.RequestException as e:
        logger.error(f"Error proxying image from {decoded_url}: {e}")
        # traceback.print_exc() # 디버깅 시 상세 오류 출력
        # status_code = e.response.status_code if e.response is not None else 500 # 원본 상태 코드 반영 시도
        return jsonify({'error': f'Failed to retrieve image: {str(e)}'}), getattr(e.response, 'status_code', 500)
    except Exception as e:
        logger.error(f"Unexpected error proxying image from {decoded_url}: {e}")
        traceback.print_exc()
        return jsonify({'error': 'An unexpected error occurred while retrieving the image'}), 500

def find_user_image_by_hash(supabase_client, image_hash):
    """같은 해시의 사용자 이미지 행(필요한 칸만) 또는 None."""
    response = supabase_client.table(USER_IMAGE_TABLE) \
        .select('user_image_id, image_embedding_siglip2, ai_predicted_animal_type') \
        .eq('image_hash', image_hash) \
        .execute()
    return response.data[0] if response.data else None


def upload_response_fields(ai_public):
    """업로드 응답(새 행·중복)에 공통으로 더하는 칸. 점수는 넣지 않는다."""
    return {'embedding_model': 'siglip2', 'embedding_dim': SIGLIP2_EMBEDDING_DIM, **ai_public}


def duplicate_upload_response(supabase_client, row, image_bytes):
    """이미 있는 행으로 응답한다. SigLIP 2 벡터나 AI 축종이 비어 있는 옛 행은 채운다."""
    user_image_id = row['user_image_id']
    try:
        siglip2_embedding = parse_embedding_value(
            row.get('image_embedding_siglip2'),
            '기존 SigLIP 2 임베딩',
        )
    except ValueError as embedding_error:
        logger.error(str(embedding_error))
        return jsonify({'error': str(embedding_error)}), 500

    updates = {}
    if siglip2_embedding is None:
        try:
            image = uio.open_upright_rgb(image_bytes)
            siglip2_embedding = (
                get_siglip2_embedding_service()
                .generate_image_embedding_from_image(image)
                .tolist()
            )
        except Exception as siglip2_error:
            logger.error(
                "Failed to generate missing SigLIP 2 embedding for "
                f"user_image_id {user_image_id}: {siglip2_error}"
            )
            logger.error(traceback.format_exc())
            return jsonify({
                'error': '중복 이미지의 SigLIP 2 임베딩 생성에 실패했습니다.'
            }), 500
        updates['image_embedding_siglip2'] = siglip2_embedding
    else:
        orientation = uio.exif_orientation(image_bytes)
        if orientation in uio.TRANSPOSING_ORIENTATIONS:
            # 옛 행은 그대로 둔다(EXIF 기획 4절 A). 저장 벡터가 세우기 전 화소로 만들어졌을 수 있어
            # 표시 값만 남긴다(행 id·파일 이름 없음). 건수는 이 줄을 세어 본다.
            logger.warning(
                f"Duplicate upload with EXIF orientation {orientation}; "
                "its stored SigLIP 2 vector may have been made from unrotated pixels."
            )

    ai_public, ai_columns = ai_animal_type_fields(siglip2_embedding)
    stored_animal_type = row.get('ai_predicted_animal_type')
    if stored_animal_type is None:
        updates.update(ai_columns)
    else:
        # 저장된 AI 값을 그대로 알려 준다(분류기 실패·프롬프트 목록 변경 때도 DB와 응답이 같게).
        ai_public = {
            'ai_predicted_animal_type': stored_animal_type,
            'animal_type_candidates': [stored_animal_type] + [
                animal_type for animal_type in ai_public['animal_type_candidates']
                if animal_type != stored_animal_type
            ],
        }

    if updates:
        try:
            supabase_client.table(USER_IMAGE_TABLE) \
                .update(updates) \
                .eq('user_image_id', user_image_id) \
                .execute()
            logger.info(f"Filled {sorted(updates)} for duplicate user_image_id: {user_image_id}")
        except Exception as update_error:
            logger.error(f"Failed to fill {sorted(updates)} for user_image_id {user_image_id}: {update_error}")
            if 'image_embedding_siglip2' in updates:
                return jsonify({
                    'error': '중복 이미지의 SigLIP 2 임베딩 저장에 실패했습니다.'
                }), 500

    logger.info(f"Duplicate image detected. Returning existing user_image_id: {user_image_id}")
    return jsonify({
        'message': '중복된 이미지입니다. 기존 정보를 사용합니다.',
        'user_image_id': user_image_id,
        'embedding': siglip2_embedding,
        'is_duplicate': True,
        **upload_response_fields(ai_public),
    }), 200


@app.route('/api/upload_user_image', methods=['POST'])
def upload_user_image():
    """
    사용자 이미지를 받아 SHA-256 해시로 중복을 확인하고, 새 이미지면 SigLIP 2 벡터와 AI 축종을 저장합니다.
    SigLIP 1 벡터는 만들지 않습니다(기획 §4.2). 응답의 embedding은 SigLIP 2 벡터이며 공공 검색에 씁니다.
    중복 이미지일 경우 기존 user_image_id와 벡터를 반환합니다.
    """
    logger.info("Received request for /api/upload_user_image")

    if 'image' not in request.files:
        logger.warning("No image file provided in the request.")
        return jsonify({'error': '이미지 파일이 필요합니다.'}), 400

    file = request.files['image']

    if file.filename == '':
        logger.warning("No file selected.")
        return jsonify({'error': '선택된 파일이 없습니다.'}), 400

    if not allowed_file(file.filename):
        logger.warning(f"File type not allowed: {file.filename}")
        return jsonify({'error': '허용되지 않는 파일 형식입니다. (png, jpg, jpeg)'}), 400

    try:
        filename = secure_filename(file.filename)

        # 파일을 메모리에서 직접 처리 (임시 파일 저장 X)
        image_bytes = file.read()

        # 1. 이미지 해시 생성
        image_hash = hashlib.sha256(image_bytes).hexdigest()
        logger.info(f"Generated image hash: {image_hash}")

        # 2. Supabase에서 이미지 해시로 중복 검사
        supabase_client = clip_service.get_supabase_client()
        existing_row = find_user_image_by_hash(supabase_client, image_hash)
        if existing_row:
            return duplicate_upload_response(supabase_client, existing_row, image_bytes)

        # 3. 중복이 아니면 SigLIP 2 이미지 벡터와 AI 축종을 만든다 (SigLIP 1은 만들지 않음)
        try:
            image = uio.open_upright_rgb(image_bytes)
        except Exception as decode_error:
            logger.warning(f"Uploaded file is not a readable image: {decode_error}")
            return jsonify({'error': '이미지 파일을 열 수 없습니다.'}), 400

        try:
            new_siglip2_embedding = (
                get_siglip2_embedding_service()
                .generate_image_embedding_from_image(image)
                .tolist()
            )
        except Exception as siglip2_error:
            logger.error(f"Failed to generate SigLIP 2 embedding: {siglip2_error}")
            logger.error(traceback.format_exc())
            return jsonify({
                'error': 'SigLIP 2 이미지 임베딩 생성에 실패했습니다.'
            }), 500

        ai_public, ai_columns = ai_animal_type_fields(new_siglip2_embedding)

        # 4. 새로운 user_image_id 생성 (UUID 사용)
        new_user_image_id = str(uuid.uuid4())
        logger.info(f"New image. Generated user_image_id: {new_user_image_id}")

        # 5. Supabase에 해시, SigLIP 2 벡터, AI 축종 저장 (SigLIP 1 칸 image_embedding은 비워 둔다)
        storage_path = f"user_uploaded_images/{new_user_image_id}_{filename}"

        db_insert_data = {
            'user_image_id': new_user_image_id,
            'image_hash': image_hash,
            'image_embedding_siglip2': new_siglip2_embedding,
            'original_filename': filename,
            'uploaded_at': datetime.utcnow().isoformat(),
            'stored_image_path': storage_path,
            **ai_columns,
        }

        try:
            insert_response = supabase_client.table(USER_IMAGE_TABLE) \
                                             .insert(db_insert_data) \
                                             .execute()
        except APIError as insert_error:
            if insert_error.code != UNIQUE_VIOLATION:
                raise
            # 같은 사진을 다른 요청이 먼저 저장했다. 그 행을 중복으로 돌려준다.
            existing_row = find_user_image_by_hash(supabase_client, image_hash)
            if not existing_row:
                raise
            logger.info("Concurrent upload of the same image; answering with the stored row.")
            return duplicate_upload_response(supabase_client, existing_row, image_bytes)

        if insert_response.data:
            logger.info(
                f"Inserted new user image {new_user_image_id} "
                f"(AI animal type: {ai_public['ai_predicted_animal_type']})"
            )
            return jsonify({
                'message': '이미지가 성공적으로 업로드되고 처리되었습니다.',
                'user_image_id': new_user_image_id,
                'embedding': new_siglip2_embedding,
                'is_duplicate': False,
                **upload_response_fields(ai_public),
            }), 201
        else:
            logger.error("Failed to insert new image metadata to DB: empty response.")
            return jsonify({'error': '데이터베이스 저장에 실패했습니다.'}), 500

    except Exception as e:
        logger.error(f"Error in /api/upload_user_image: {e}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'이미지 처리 중 오류 발생: {str(e)}'}), 500

@app.route('/api/save_animal_metadata', methods=['POST'])
def save_animal_metadata():
    """
    프론트엔드로부터 받은 동물 메타데이터를 user_image_id를 기준으로 Supabase에 저장 또는 업데이트합니다.
    """
    logger.info("Received request for /api/save_animal_metadata")

    if not request.is_json:
        logger.warning("Request is not JSON")
        return jsonify({'error': 'JSON 형식의 요청이 필요합니다.'}), 400

    data = request.get_json()
    if not isinstance(data, dict):
        logger.warning("Request body is not a JSON object")
        return jsonify({'error': 'JSON 형식의 요청이 필요합니다.'}), 400
    logger.info(f"Received data: {data}")

    if 'user_image_id' not in data or not data['user_image_id']:
        logger.warning(f"Missing user_image_id in request data")
        return jsonify({'error': 'user_image_id가 누락되었습니다.'}), 400

    # 모양이 틀린 id를 DB에 보내면 DB가 거절해 500이 된다. 먼저 uuid인지 보고, 표준 형식(소문자 8-4-4-4-12)으로 바꿔 쓴다.
    # (uuid.UUID는 줄바꿈·앞 공백·'+'·'urn:uuid:'·중괄호가 붙은 문자열도 받아 주므로 검증한 원본을 그대로 쓰지 않는다.)
    try:
        user_image_id = str(uuid.UUID(str(data.get('user_image_id'))))
    except ValueError:
        logger.warning("Invalid user_image_id format in request data")
        return jsonify({'error': '올바르지 않은 user_image_id입니다.'}), 400

    # 사용자 확정 축종은 화면이 보내는 upkindcd에서 서버가 바꿔 넣는다(빈 값·모르는 코드는 NULL).
    upkindcd = data.get('upkindcd')
    confirmed_animal_type = pc.UPKIND_TO_ANIMAL_TYPE.get(str(upkindcd)) if upkindcd else None
    confirmed_breed_code = data.get('user_confirmed_breed_code') or None
    if confirmed_breed_code is not None:
        try:
            breed_animal_types = breed_code_animal_types()
        except Exception:
            logger.exception("품종 카탈로그를 읽지 못했습니다.")
            return jsonify({'error': '품종 카탈로그를 읽지 못했습니다.'}), 500
        breed_animal_type = (
            breed_animal_types.get(confirmed_breed_code)
            if isinstance(confirmed_breed_code, str) else None
        )
        if breed_animal_type is None:
            return jsonify({'error': '알 수 없는 품종 코드입니다.'}), 400
        if confirmed_animal_type is None:
            return jsonify({'error': '품종 코드를 보내려면 축종(upkindcd)도 함께 보내야 합니다.'}), 400
        if breed_animal_type != confirmed_animal_type:
            return jsonify({'error': '품종 코드의 축종이 선택한 축종과 다릅니다.'}), 400

    metadata_to_save = {
        'name': data.get('name'),
        'upkindnm': data.get('upkindnm'),
        'upkindcd': data.get('upkindcd'),
        'kindnm': data.get('kindnm'),
        'sexcd': data.get('sexcd'),
        'colorcd': data.get('colorcd'),
        'neuteryn': data.get('neuteryn'),
        'specialmark': data.get('specialmark'),
        'missing_date': data.get('missing_date'),
        'missing_location': data.get('missing_location'),
        'missing_details': data.get('missing_details'),
        # 사용자 확정값. AI 칸(ai_*)은 이 API에서 쓰지 않는다(AI 값으로 확정값을 덮어쓰지 않음, 기획 §12.3).
        'user_confirmed_animal_type': confirmed_animal_type,
    }
    # 품종 코드는 요청에 칸이 있을 때만 쓴다(이 칸을 보내지 않는 카드 저장이 확정 품종을 지우지 않게).
    if 'user_confirmed_breed_code' in data:
        metadata_to_save['user_confirmed_breed_code'] = confirmed_breed_code

    try:
        supabase_client = clip_service.get_supabase_client()
        
        logger.info(f"Attempting to update metadata for user_image_id: {user_image_id} with data: {metadata_to_save}")
        
        update_response = supabase_client.table('upload_user_siglip_b_16_384px') \
                                     .update(metadata_to_save) \
                                     .eq('user_image_id', user_image_id) \
                                     .execute()
        
        if update_response.data:
            logger.info(f"Successfully updated metadata for user_image_id: {user_image_id}.")
            # 행 전체(벡터·AI 내부 칸)가 아니라 저장한 칸만 돌려준다.
            return jsonify({
                'message': '동물 정보가 성공적으로 업데이트되었습니다.',
                'data': [{'user_image_id': user_image_id, **metadata_to_save}],
            }), 200
        else:
            if hasattr(update_response, 'error') and update_response.error is not None:
                 logger.error(f"Error updating metadata for user_image_id: {user_image_id}. Error: {update_response.error}")
                 return jsonify({'error': f'데이터베이스 업데이트 중 오류 발생: {update_response.error.get("message", "알 수 없는 오류")}'}), 500
            
            check_existence = supabase_client.table('upload_user_siglip_b_16_384px') \
                                             .select('user_image_id') \
                                             .eq('user_image_id', user_image_id) \
                                             .maybe_single() \
                                             .execute()
            
            # postgrest 1.0.2의 maybe_single()은 0행이면 None을 돌려준다.
            if check_existence is not None and check_existence.data:
                logger.info(f"Metadata for user_image_id: {user_image_id} already up-to-date or no changes applied. Update response was empty but record exists.")
                return jsonify({'message': '동물 정보가 이미 최신 상태이거나 변경사항이 없습니다.', 'data': []}), 200
            else:
                logger.error(f"Failed to update metadata: user_image_id {user_image_id} not found in DB for update, though it should exist.")
                return jsonify({'error': f'메타데이터를 업데이트할 대상 동물 정보를 찾을 수 없습니다 (ID: {user_image_id}). 먼저 이미지를 등록해주세요.'}), 404

    except Exception as e:
        logger.error(f"Error in /api/save_animal_metadata for user_image_id {user_image_id}: {e}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'메타데이터 저장 중 서버 오류 발생: {str(e)}'}), 500

@app.route('/api/breeds', methods=['GET'])
def get_breeds():
    """직접 고르는 품종 목록을 돌려준다. 카탈로그 파일만 읽는다(DB·모델 없음). 'other'는 품종이 없어 빈 목록이다."""
    animal_type = request.args.get('animal_type')
    if animal_type not in pc.ANIMAL_TYPES:
        return jsonify({'error': 'animal_type은 dog, cat, other 중 하나여야 합니다.'}), 400
    try:
        choices = breed_choices_by_animal_type()
    except Exception:
        logger.exception("품종 카탈로그를 읽지 못했습니다.")
        return jsonify({'error': '품종 카탈로그를 읽지 못했습니다.'}), 500
    return jsonify({'animal_type': animal_type, 'breeds': choices.get(animal_type, [])}), 200


@app.route('/api/classify_breed', methods=['POST'])
def classify_breed():
    """저장된 SigLIP 2 벡터로 사용자가 확인한 축종의 품종 후보 3개를 계산해 돌려준다.

    계산만 한다. DB에 쓰지 않는다(소유권 확인이 생기기 전이라 ai_* 품종 칸은 채우지 않는다, 기획 §16 4단계).
    점수는 돌려주지 않는다(기획 §12.2). 실패하면 4xx/5xx를 돌려주고, 화면은 이미지 유사도 검색을 그대로 쓴다.
    """
    data = request.get_json(silent=True) if request.is_json else None
    if not isinstance(data, dict):
        return jsonify({'error': 'JSON 형식의 요청이 필요합니다.'}), 400

    user_image_id = data.get('user_image_id')
    animal_type = data.get('animal_type')
    if not isinstance(user_image_id, str) or not user_image_id:
        return jsonify({'error': 'user_image_id가 누락되었습니다.'}), 400
    try:
        # uuid.UUID는 줄바꿈·앞 공백·'+'·'urn:uuid:'·중괄호가 붙은 문자열도 받아 준다.
        # 검증한 값 그대로 DB 조회·로그·응답에 쓰지 않고, 표준 형식(소문자 8-4-4-4-12)으로 바꿔 쓴다.
        user_image_id = str(uuid.UUID(user_image_id))
    except ValueError:
        return jsonify({'error': '올바르지 않은 user_image_id입니다.'}), 400
    if animal_type not in pc.ANIMAL_TYPES:
        return jsonify({'error': 'animal_type은 dog, cat, other 중 하나여야 합니다.'}), 400

    if animal_type == 'other':
        # 기타축종은 품종 분류를 하지 않는다(기획 §12.2). 벡터를 읽을 필요가 없어 DB도 부르지 않는다.
        return jsonify({
            'user_image_id': user_image_id,
            'animal_type': 'other',
            'status': 'not_applicable',
            'breed_recommendations': [],
        }), 200

    try:
        rows = clip_service.get_supabase_client().table(USER_IMAGE_TABLE) \
            .select('image_embedding_siglip2') \
            .eq('user_image_id', user_image_id) \
            .limit(1) \
            .execute()
    except Exception:
        logger.exception(f"classify_breed: 저장 벡터 조회 실패 user_image_id={user_image_id}")
        return jsonify({'error': '저장된 이미지 정보를 읽지 못했습니다.'}), 500
    if not rows.data:
        return jsonify({'error': '해당 user_image_id의 이미지를 찾을 수 없습니다. 먼저 이미지를 올려 주세요.'}), 404

    try:
        embedding = parse_embedding_value(rows.data[0].get('image_embedding_siglip2'), 'image_embedding_siglip2')
    except ValueError:
        logger.exception(f"classify_breed: 저장 벡터 변환 실패 user_image_id={user_image_id}")
        return jsonify({'error': '저장된 이미지 벡터를 읽지 못했습니다.'}), 500
    if embedding is None:
        return jsonify({'error': '이 이미지에는 품종 분류에 쓸 벡터가 없습니다. 이미지를 다시 올려 주세요.'}), 409

    try:
        result = get_breed_classifier().recommend_breeds(embedding, animal_type)
    except Exception as error:
        logger.error(f"classify_breed: 품종 분류 실패 user_image_id={user_image_id}: {type(error).__name__}: {error}")
        return jsonify({'error': '품종 추천을 지금 사용할 수 없습니다.', 'status': 'unavailable'}), 503

    logger.info(
        f"classify_breed user_image_id={user_image_id} animal_type={animal_type} "
        f"status={result.status} top={[item['breed_code'] for item in result.items]}"
    )
    return jsonify({'user_image_id': user_image_id, **result.public_dict()}), 200


@app.route('/api/animal_types', methods=['GET'])
def get_animal_types():
    try:
        # clip_service의 Supabase 클라이언트를 사용하여 'upkindnm' 컬럼 조회
        response = clip_service.supabase.table('api_animal_data_siglip_b_16_384px').select('upkindnm').execute()
        
        if not response.data:
            return jsonify([])

        # 중복 제거
        animal_types = set(item['upkindnm'] for item in response.data if item.get('upkindnm'))
        # '기타'를 맨 뒤로 보내기 위한 정렬 (선택적)
        sorted_animal_types = sorted(list(animal_types), key=lambda x: (x == '기타', x))

        return jsonify(sorted_animal_types)
    except Exception as e:
        logger.error(f"Error fetching animal types: {e}")
        logger.error(traceback.format_exc()) # 디버깅을 위한 상세 트레이스백 로깅
        return jsonify({"error": "Failed to fetch animal types"}), 500

@app.route('/api/sigungu', methods=['GET'])
def get_sigungu():
    sido = request.args.get('sido')
    # ... existing code ...

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 7000))
    logger.info(f"CLIP API 서버 시작 (포트 {port})")

    # 요청을 받기 전에 한 스레드에서 모델과 분류기를 한 번만 만든다(동시 첫 요청에 두 번 올라가지 않게).
    try:
        siglip2 = get_siglip2_embedding_service()
    except Exception:
        logger.exception("SigLIP 2 모델을 불러오지 못해 서버를 시작하지 않습니다.")
        raise SystemExit(1)
    logger.info(
        "SigLIP 2: model=%s revision=%s dim=%d device=%s",
        siglip2.model_name,
        siglip2.revision,
        SIGLIP2_EMBEDDING_DIM,
        siglip2.device,
    )
    try:
        classifier = get_breed_classifier()
        classifier_info = classifier.info()
        logger.info(
            "품종 분류기 준비: catalog=%s breed_mapping=%s prompt_catalog=%s breed_prior=%s text_cache_key=%s build=%.2fs",
            classifier.breed_catalog['catalog_version'],
            classifier_info['breed_mapping_version'],
            classifier_info['prompt_catalog_version'],
            classifier_info['breed_prior_version'],
            classifier_info['text_cache_key'],
            classifier_info['build_seconds'],
        )
    except Exception:
        logger.exception("품종 분류기를 만들지 못했습니다. AI 축종 없이 업로드와 검색만 동작합니다.")
    logger.info("SigLIP 1(롤백용): %s", "켜짐" if LEGACY_SIGLIP1_ENABLED else "꺼짐")
    # debug는 FLASK_DEBUG=1일 때만 켠다. reloader는 모델을 두 번 로드하므로 항상 끈다.
    debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
    logger.info("Flask debug: %s, reloader: off", debug_mode)
    if debug_mode:
        logger.warning("FLASK_DEBUG=1: 오류 시 traceback이 외부 요청에도 노출됩니다. 터널 공개 중에는 끄세요.")
    app.run(host='0.0.0.0', port=port, debug=debug_mode, use_reloader=False)
