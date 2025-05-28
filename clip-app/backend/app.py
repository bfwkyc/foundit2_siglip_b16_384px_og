from flask import Flask, request, jsonify, abort, Response
from flask_cors import CORS
from werkzeug.utils import secure_filename
import os
import logging
import traceback
import json
import time
from datetime import datetime
from clip_service import CLIPService
# from clip_service import supabase # supabase 객체를 직접 사용하려면 주석 해제 또는 clip_service.supabase 사용
import tempfile
from dotenv import load_dotenv
import requests
from urllib.parse import unquote
import hashlib
import uuid
from io import BytesIO

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Flask 앱 초기화
app = Flask(__name__)
CORS(app, origins=["http://localhost:*", "https://foundit2-siglip-b16-384px.vercel.app"])

# 설정
UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), 'clip_uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 허용 파일 확장자
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

# 앱 설정
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 최대 16MB 파일 허용

# CLIP 서비스 초기화
clip_service = CLIPService()

def allowed_file(filename):
    """
    허용된 파일 확장자인지 확인
    """
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/api/health', methods=['GET'])
def health_check():
    """
    서버 상태 확인 엔드포인트
    """
    return jsonify({
        'status': 'ok',
        'model': 'google/siglip-base-patch16-384',
        'device': clip_service.device
    })

@app.route('/api/models', methods=['GET'])
def get_models():
    """
    사용 가능한 모델 목록 반환
    """
    return jsonify({
        'models': ['google/siglip-base-patch16-384'],
        'default': 'google/siglip-base-patch16-384'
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
    match_threshold = data.get('match_threshold', 0.1) # 기본값 설정
    match_count = data.get('match_count', 30) # match_count 추가

    # query_embedding 타입 확인 및 검증 강화
    if not isinstance(query_embedding, list):
        logger.warning(f"Search public animals: Invalid type for embedding: {type(query_embedding)}. Expected list.")
        return jsonify({'error': '이미지 임베딩 형식이 올바르지 않습니다. 리스트(배열) 형식이어야 합니다.'}), 400
        
    if not query_embedding:
        logger.warning("Search public animals: Embedding list is empty.")
        return jsonify({'error': '이미지 임베딩이 비어 있습니다.'}), 400

    # sido_code는 필수가 아닐 수 있으므로, 없으면 None 또는 빈 문자열로 처리
    if sido_code == "": # 프론트엔드에서 '전체'의 경우 빈 문자열로 올 수 있음
        sido_code = None

    try:
        # match_threshold 타입을 float으로 변환 시도
        match_threshold = float(match_threshold)
    except ValueError:
        logger.warning(f"Search public animals: Invalid match_threshold value: {match_threshold}")
        return jsonify({'error': '유효하지 않은 유사도 임계값입니다.'}), 400

    # 모델 차원 (SigLIP B/16 @384px는 768차원)
    # 이 값은 Supabase RPC 함수 호출 시 필요할 수 있습니다.
    # embedding_dim = 768 # clip_service 또는 설정에서 가져올 수 있도록 수정 가능

    logger.info(f"Searching public animals with embedding, sido: {sido_code}, threshold: {match_threshold}")

    try:
        # CLIPService를 통해 Supabase RPC 함수 호출 (임베딩 직접 전달)
        # clip_service.search_public_api_by_embedding 함수가 있다고 가정
        # 이 함수는 내부적으로 Supabase RPC (예: match_api_animal_data_siglip_b_16_384px)를 호출해야 함
        results, query_info = clip_service.search_public_api_by_embedding(
            query_embedding=query_embedding,
            sido_code=sido_code,
            match_threshold=match_threshold,
            match_count=match_count
            # embedding_dim=embedding_dim # RPC 함수 시그니처에 따라 필요시 전달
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
    if 'image' not in request.files:
        logger.warning("Upload attempt without image file.")
        return jsonify({'error': '이미지 파일이 필요합니다'}), 400

    file = request.files['image']
    if file.filename == '':
        logger.warning("Upload attempt with empty filename.")
        return jsonify({'error': '선택된 파일이 없습니다'}), 400

    if not allowed_file(file.filename):
        logger.warning(f"Upload attempt with not allowed file type: {file.filename}")
        return jsonify({'error': '허용되지 않는 파일 형식입니다 (png, jpg, jpeg 허용)'}), 400

    name = request.form.get('name')
    upkindnm = request.form.get('upkindnm')
    kindnm = request.form.get('kindnm')
    sexcd = request.form.get('sexcd')
    colorcd = request.form.get('colorcd')
    neuteryn = request.form.get('neuteryn')
    specialmark = request.form.get('specialmark')
    missing_date = request.form.get('missing_date')
    missing_location = request.form.get('missing_location')
    missing_details = request.form.get('missing_details')
    original_filename_secure = secure_filename(file.filename) # 원본 파일명 안전하게 처리

    try:
        image_bytes = file.read()
        file.seek(0) 

        image_hash = hashlib.sha256(image_bytes).hexdigest()
        logger.info(f"Image hash calculated: {image_hash} for filename: {original_filename_secure}")

        existing_image_response = clip_service.supabase.table('api_animal_data_siglip_b_16_384px_user') \
            .select('user_image_id, image_embedding, stored_image_path') \
            .eq('image_hash', image_hash) \
            .execute()

        if existing_image_response.data:
            logger.info(f"Duplicate image found with hash: {image_hash}")
            existing_image = existing_image_response.data
            # 중복 이미지의 경우, 기존 임베딩과 ID 반환
            # Supabase에서 가져온 임베딩은 이미 리스트 형태일 것입니다.
            existing_embedding = existing_image[0].get('image_embedding')
            existing_user_image_id = existing_image[0].get('user_image_id')
            existing_stored_image_path = existing_image[0].get('stored_image_path')

            # 임베딩이 리스트인지 다시 확인
            if not isinstance(existing_embedding, list):
                logger.error(f"Existing embedding is not a list type: {type(existing_embedding)}")
                # 리스트가 아닌 경우 문자열이면 파싱 시도 (만약을 위한 방어 코드)
                if isinstance(existing_embedding, str):
                    try:
                        existing_embedding = json.loads(existing_embedding)
                        logger.warning("Attempted to parse existing embedding string to list.")
                    except json.JSONDecodeError:
                        logger.error("Failed to parse existing embedding string to list.")
                        return jsonify({'error': '기존 이미지 임베딩 로드 중 문제가 발생했습니다.'}), 500
                else:
                    return jsonify({'error': '기존 이미지 임베딩 로드 중 문제가 발생했습니다.'}), 500

            logger.info("Returning existing image info with embedding as list.")
            # jsonify 대신 json.dumps를 사용하여 명시적으로 JSON 응답 구성
            response_payload = {
                "embedding": existing_embedding, # 리스트 형태
                "user_image_id": existing_user_image_id,
                "message": "이미지가 이미 존재합니다.",
                "stored_image_path": existing_stored_image_path # 기존 경로 포함
            }
            return Response(
                json.dumps(response_payload),
                mimetype='application/json',
                status=200
            )

        logger.info(f"New image (hash: {image_hash}). Processing...")
        
        temp_dir = app.config['UPLOAD_FOLDER']
        # UUID를 파일명에 추가하여 중복 방지 및 고유성 확보
        temp_filename = f"{str(uuid.uuid4())}_{original_filename_secure}"
        temp_filepath = os.path.join(temp_dir, temp_filename)
        
        with open(temp_filepath, 'wb') as temp_f:
            temp_f.write(image_bytes) # image_bytes를 직접 사용
        
        logger.info(f"Image temporarily saved to: {temp_filepath}")

        stored_image_url = clip_service._upload_image_to_storage(temp_filepath, destination_path_prefix="user_uploads/")
        
        if not stored_image_url:
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            logger.error(f"Failed to upload image to Supabase Storage for hash: {image_hash}")
            return jsonify({'error': 'Supabase Storage에 이미지 업로드 실패'}), 500
        
        logger.info(f"Image uploaded to Supabase Storage: {stored_image_url}")

        image_embedding_np = clip_service.generate_image_embedding(temp_filepath)
        if image_embedding_np is None:
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            logger.error(f"Failed to generate image embedding for hash: {image_hash}")
            return jsonify({'error': '이미지 임베딩 생성 실패'}), 500
        
        image_embedding_list = image_embedding_np.tolist()
        logger.info(f"Image embedding generated for hash: {image_hash}")

        if os.path.exists(temp_filepath):
            os.remove(temp_filepath)
            logger.info(f"Temporary file deleted: {temp_filepath}")

        user_image_id = str(uuid.uuid4())
        
        insert_data = {
            'user_image_id': user_image_id,
            'image_hash': image_hash,
            'image_embedding': image_embedding_list,
            'original_filename': original_filename_secure, # 안전한 파일명 사용
            'stored_image_path': stored_image_url,
            'name': name,
            'upkindnm': upkindnm,
            'kindnm': kindnm,
            'sexcd': sexcd,
            'colorcd': colorcd,
            'neuteryn': neuteryn,
            'specialmark': specialmark,
            'missing_date': missing_date,
            'missing_location': missing_location,
            'missing_details': missing_details
        }
        insert_data_cleaned = {k: v for k, v in insert_data.items() if v is not None}

        insert_response = clip_service.supabase.table('api_animal_data_siglip_b_16_384px_user') \
            .insert(insert_data_cleaned) \
            .execute()

        if hasattr(insert_response, 'data') and insert_response.data:
            # 응답 데이터가 실제로 있는지, 그리고 비어있지 않은지 확인 (특히 v1 -> v2 마이그레이션시 주의)
            # Supabase python v2에서는 성공 시 data가 있고, 그 안에 실제 insert된 row가 list로 반환됨
            # 여기서는 data가 존재하고, 그 list의 길이가 0보다 크면 성공으로 간주 (실제로는 1일 것)
            if len(insert_response.data) > 0:
                logger.info(f"New image data saved to DB with user_image_id: {user_image_id}")
                return jsonify({
                    'message': '이미지 업로드 및 처리 성공',
                    'user_image_id': user_image_id,
                    'embedding': image_embedding_list,
                    'stored_image_path': stored_image_url
                }), 201
            else:
                logger.error(f"DB insert successful according to status, but no data returned in response. Hash: {image_hash}, Response: {insert_response}")
                return jsonify({'error': 'DB 저장 응답에 데이터가 없습니다.'}), 500
        elif hasattr(insert_response, 'error') and insert_response.error:
            error_message = f"DB 저장 실패: {insert_response.error.message if hasattr(insert_response.error, 'message') else insert_response.error}"
            logger.error(f"{error_message} for hash: {image_hash}. Details: {insert_response.error}")
            return jsonify({'error': error_message}), 500
        else:
            # 예상치 못한 응답 (오류도 없고 데이터도 없는 경우 등)
            logger.error(f"DB insert attempt for hash {image_hash} resulted in an unexpected response: {insert_response}")
            return jsonify({'error': 'DB 저장 중 알 수 없는 오류 발생'}), 500

    except Exception as e:
        logger.error(f"Exception in /api/upload_user_image for file {original_filename_secure if 'original_filename_secure' in locals() else 'N/A'}: {e}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'서버 내부 오류: {str(e)}'}), 500

if __name__ == '__main__':
    # 서버 실행
    logger.info(f"CLIP API 서버 시작 (포트 5002)")
    logger.info(f"모델: google/siglip-base-patch16-384, 디바이스: {clip_service.device}")
    port = int(os.environ.get('PORT', 5002))
    app.run(host='0.0.0.0', port=port, debug=True)
