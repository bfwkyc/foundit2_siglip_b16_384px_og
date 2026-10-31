from flask import Flask, request, jsonify, abort, Response
from flask_cors import CORS
from werkzeug.utils import secure_filename
import os
import logging
import traceback
import json
import time
import math
from datetime import datetime
from clip_service import clip_service
# from clip_service import supabase # supabase 객체를 직접 사용하려면 주석 해제 또는 clip_service.supabase 사용
import tempfile
from dotenv import load_dotenv
import requests
from urllib.parse import unquote
import hashlib
import uuid
from io import BytesIO
import re
from PIL import Image
from siglip2_service import get_siglip2_service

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

# SigLIP 1 CLIPService singleton is imported from clip_service.
siglip2_service_instance = None


def get_siglip2_embedding_service():
    """Return the lazy-loaded SigLIP 2 service singleton."""
    global siglip2_service_instance
    if siglip2_service_instance is None:
        siglip2_service_instance = get_siglip2_service()
    return siglip2_service_instance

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
    서버 상태 확인 엔드포인트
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
        'status': 'ok',
        'model': active_model,
        'active_model': active_model,
        'legacy_model': legacy_model,
        'embedding_dim': 1152,
        'device': clip_service.device,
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
    match_count = data.get('match_count', 10000) # match_count 기본값을 10000으로 수정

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

    # 모델 차원 (SigLIP B/16 @384px는 768차원)
    # 이 값은 Supabase RPC 함수 호출 시 필요할 수 있습니다.
    # embedding_dim = 768 # clip_service 또는 설정에서 가져올 수 있도록 수정 가능

    logger.info(f"Searching public animals with embedding, sido: {sido_code}, animal_type: {animal_type}, threshold: {match_threshold}")

    try:
        # SigLIP 2 전용 RPC를 호출하며 기존 SigLIP 1 검색 경로는 보존합니다.
        results, query_info = clip_service.search_public_api_by_embedding_siglip2(
            query_embedding=query_embedding,
            sido_code=sido_code,
            animal_type=animal_type, # animal_type 파라미터 전달
            match_threshold=match_threshold,
            match_count=match_count
        )
        
        processing_time_ms = (time.time() - start_time) * 1000
        logger.info(f"Public animals search completed in {processing_time_ms:.2f} ms")

        return jsonify({
            'results': results,
            'query_info': {**query_info, 'processing_time_ms': processing_time_ms}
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
    logger.info(f"Proxying image from URL: {decoded_url}")

    try:
        # User-Agent를 설정하여 일부 서버의 접근 차단 방지 및 Expect 헤더 비활성화
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Expect': ''  # Expect 헤더 비활성화
        }
        response = requests.get(decoded_url, headers=headers, stream=True, timeout=10)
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

@app.route('/api/upload_user_image', methods=['POST'])
def upload_user_image():
    """
    사용자가 업로드한 이미지를 처리하고, 임베딩을 생성하며,
    이미지 해시를 기반으로 중복을 확인한 후 Supabase에 저장합니다.
    중복 이미지가 아닐 경우에만 새로운 user_image_id를 생성하고 저장하며,
    중복 이미지일 경우 기존 user_image_id와 임베딩을 반환합니다.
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
        file.seek(0) # 다음 처리를 위해 파일 포인터 재설정 (필요시)

        # 1. 이미지 해시 생성
        image_hash = hashlib.sha256(image_bytes).hexdigest()
        logger.info(f"Generated image hash: {image_hash}")

        # 2. Supabase에서 이미지 해시로 중복 검사
        supabase_client = clip_service.get_supabase_client()
        
        existing_image_query = supabase_client.table('upload_user_siglip_b_16_384px') \
                                       .select('user_image_id, image_embedding, image_embedding_siglip2') \
                                       .eq('image_hash', image_hash) \
                                       .execute()

        logger.info(f"Supabase query for existing image hash executed. Response: {existing_image_query.data}")

        if existing_image_query.data:
            existing_image_data = existing_image_query.data[0]
            user_image_id = existing_image_data['user_image_id']
            
            try:
                image_embedding = parse_embedding_value(
                    existing_image_data.get('image_embedding'),
                    '기존 SigLIP 1 임베딩',
                )
                siglip2_embedding = parse_embedding_value(
                    existing_image_data.get('image_embedding_siglip2'),
                    '기존 SigLIP 2 임베딩',
                )
            except ValueError as embedding_error:
                logger.error(str(embedding_error))
                return jsonify({'error': str(embedding_error)}), 500

            if siglip2_embedding is None:
                try:
                    image = Image.open(BytesIO(image_bytes)).convert("RGB")
                    siglip2_embedding = (
                        get_siglip2_embedding_service()
                        .generate_image_embedding_from_image(image)
                        .tolist()
                    )
                    supabase_client.table('upload_user_siglip_b_16_384px') \
                        .update({'image_embedding_siglip2': siglip2_embedding}) \
                        .eq('user_image_id', user_image_id) \
                        .execute()
                    logger.info(
                        "Generated missing SigLIP 2 embedding for duplicate "
                        f"user_image_id: {user_image_id}"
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

            logger.info(f"Duplicate image detected. Returning existing user_image_id: {user_image_id}")
            return jsonify({
                'message': '중복된 이미지입니다. 기존 정보를 사용합니다.',
                'user_image_id': user_image_id,
                'embedding': siglip2_embedding,
                'is_duplicate': True 
            }), 200

        # 3. 중복이 아니면, 이미지 임베딩 생성
        image_stream = BytesIO(image_bytes)
        temp_dir = app.config['UPLOAD_FOLDER']
        temp_filename = f"{uuid.uuid4().hex}_{filename}"
        temp_filepath = os.path.join(temp_dir, temp_filename)

        with open(temp_filepath, 'wb') as temp_f:
            temp_f.write(image_bytes)
        
        new_image_embedding = None
        try:
            new_image_embedding_array = clip_service.generate_image_embedding(temp_filepath)
            if hasattr(new_image_embedding_array, 'tolist'):
                 new_image_embedding = new_image_embedding_array.tolist()
            else:
                 new_image_embedding = new_image_embedding_array 
                 logger.warning(f"generate_image_embedding did not return a numpy array. Type: {type(new_image_embedding_array)}")

        finally:
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
        
        if new_image_embedding is None:
            logger.error("Failed to generate embedding for new image.")
            return jsonify({'error': '이미지 임베딩 생성에 실패했습니다.'}), 500

        try:
            image = Image.open(BytesIO(image_bytes)).convert("RGB")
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

        # 4. 새로운 user_image_id 생성 (UUID 사용)
        new_user_image_id = str(uuid.uuid4())
        logger.info(f"New image. Generated user_image_id: {new_user_image_id}")

        # 5. Supabase에 이미지 메타데이터, 해시, 임베딩 저장
        storage_path = f"user_uploaded_images/{new_user_image_id}_{filename}"

        db_insert_data = {
            'user_image_id': new_user_image_id,
            'image_hash': image_hash,
            'image_embedding': new_image_embedding,
            'image_embedding_siglip2': new_siglip2_embedding,
            'original_filename': filename,
            'uploaded_at': datetime.utcnow().isoformat(),
            'stored_image_path': storage_path 
        }
        
        insert_response = supabase_client.table('upload_user_siglip_b_16_384px') \
                                         .insert(db_insert_data) \
                                         .execute()

        if insert_response.data:
            logger.info(f"Successfully inserted new image metadata to DB. Response: {insert_response.data}")
            return jsonify({
                'message': '이미지가 성공적으로 업로드되고 처리되었습니다.',
                'user_image_id': new_user_image_id,
                'embedding': new_siglip2_embedding,
                'is_duplicate': False
            }), 201
        else:
            logger.error(f"Failed to insert new image metadata to DB. Error: {getattr(insert_response, 'error', 'Unknown error')}")
            return jsonify({'error': f'데이터베이스 저장에 실패했습니다.'}), 500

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
    logger.info(f"Received data: {data}")

    if 'user_image_id' not in data or not data['user_image_id']:
        logger.warning(f"Missing user_image_id in request data")
        return jsonify({'error': 'user_image_id가 누락되었습니다.'}), 400

    user_image_id = data.get('user_image_id')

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
    }

    try:
        supabase_client = clip_service.get_supabase_client()
        
        logger.info(f"Attempting to update metadata for user_image_id: {user_image_id} with data: {metadata_to_save}")
        
        update_response = supabase_client.table('upload_user_siglip_b_16_384px') \
                                     .update(metadata_to_save) \
                                     .eq('user_image_id', user_image_id) \
                                     .execute()
        
        if update_response.data:
            logger.info(f"Successfully updated metadata for user_image_id: {user_image_id}. Response: {update_response.data}")
            return jsonify({'message': '동물 정보가 성공적으로 업데이트되었습니다.', 'data': update_response.data}), 200
        else:
            if hasattr(update_response, 'error') and update_response.error is not None:
                 logger.error(f"Error updating metadata for user_image_id: {user_image_id}. Error: {update_response.error}")
                 return jsonify({'error': f'데이터베이스 업데이트 중 오류 발생: {update_response.error.get("message", "알 수 없는 오류")}'}), 500
            
            check_existence = supabase_client.table('upload_user_siglip_b_16_384px') \
                                             .select('user_image_id') \
                                             .eq('user_image_id', user_image_id) \
                                             .maybe_single() \
                                             .execute()
            
            if check_existence.data:
                logger.info(f"Metadata for user_image_id: {user_image_id} already up-to-date or no changes applied. Update response was empty but record exists.")
                return jsonify({'message': '동물 정보가 이미 최신 상태이거나 변경사항이 없습니다.', 'data': []}), 200
            else:
                logger.error(f"Failed to update metadata: user_image_id {user_image_id} not found in DB for update, though it should exist.")
                return jsonify({'error': f'메타데이터를 업데이트할 대상 동물 정보를 찾을 수 없습니다 (ID: {user_image_id}). 먼저 이미지를 등록해주세요.'}), 404

    except Exception as e:
        logger.error(f"Error in /api/save_animal_metadata for user_image_id {user_image_id}: {e}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'메타데이터 저장 중 서버 오류 발생: {str(e)}'}), 500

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
    active_model = os.getenv(
        'SIGLIP2_MODEL_NAME',
        'google/siglip2-so400m-patch16-384',
    )
    legacy_model = os.getenv(
        'MODEL_NAME',
        'google/siglip-base-patch16-384',
    )
    # 서버 실행
    logger.info(f"CLIP API 서버 시작 (포트 {port})")
    logger.info(
        "활성 공공 검색 모델: %s, 임베딩 차원: 1152",
        active_model,
    )
    logger.info(
        "롤백·병행 저장 모델: %s, 디바이스: %s",
        legacy_model,
        clip_service.device,
    )
    # debug는 FLASK_DEBUG=1일 때만 켠다. reloader는 모델을 두 번 로드하므로 항상 끈다.
    debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
    logger.info("Flask debug: %s, reloader: off", debug_mode)
    if debug_mode:
        logger.warning("FLASK_DEBUG=1: 오류 시 traceback이 외부 요청에도 노출됩니다. 터널 공개 중에는 끄세요.")
    app.run(host='0.0.0.0', port=port, debug=debug_mode, use_reloader=False)
