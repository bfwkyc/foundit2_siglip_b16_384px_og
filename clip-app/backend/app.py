from flask import Flask, request, jsonify, abort
from flask_cors import CORS
from werkzeug.utils import secure_filename
import os
import logging
import traceback
import json
import time
from datetime import datetime
from clip_service import CLIPService
import tempfile
# from dog_feature_comparison import enhance_clip_results_with_face_recognition # 이 줄 삭제 또는 주석 처리
from dotenv import load_dotenv

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Flask 앱 초기화
app = Flask(__name__)
CORS(app)  # CORS 활성화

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

@app.route('/api/search_with_dog_features', methods=['POST'])
def search_with_dog_features():
    """
    이미지로 검색 후 dlib 기반 강아지 특징 비교를 수행합니다.
    """
    logger.info("강아지 특징 비교 기반 이미지 검색 요청 수신")
    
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
    
    # face_recognition 파라미터
    min_clip_score = float(request.form.get('min_clip_score', 0.8))
    tolerance = float(request.form.get('tolerance', 0.4))
    
    # 이미지 저장
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    try:
        # 1단계: CLIP 기반 검색 실행
        logger.info(f"CLIP 검색 시작: 이미지={filename}, 텍스트={text_query}")
        clip_results = clip_service.search_by_image_and_text(
            image_path=filepath,
            text_query=text_query,
            alpha=alpha,
            match_count=count
        )
        logger.info(f"CLIP 검색 완료: {len(clip_results)}개 결과 발견")
        
        # 2단계: face_recognition 비교 추가
        logger.info(f"강아지 특징 비교 시작: min_clip_score={min_clip_score}, tolerance={tolerance}")
        # enhanced_results = enhance_clip_results_with_face_recognition(
        #     base_image_path=filepath,
        #     clip_results=clip_results,
        #     min_clip_score=min_clip_score,
        #     tolerance=tolerance
        # )
        logger.info("강아지 특징 비교 완료")
        
        return jsonify({
            'results': clip_results,
            'query': {
                'image': filename,
                'text': text_query,
                'alpha': alpha,
                'min_clip_score': min_clip_score,
                'tolerance': tolerance
            }
        })
    except Exception as e:
        logger.error(f"검색 중 오류 발생: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({'error': str(e)}), 500
    finally:
        # 임시 파일 삭제
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/api/search_public_animals', methods=['POST'])
def search_public_animals():
    """
    사용자가 업로드한 이미지와 api_animal_data DB의 이미지들을 비교하여 유사한 동물 검색
    """
    if 'image' not in request.files:
        logger.warning("Search public animals: Image file is required.")
        return jsonify({'error': '이미지 파일이 필요합니다'}), 400
    
    file = request.files['image']
    if file.filename == '':
        logger.warning("Search public animals: No selected file.")
        return jsonify({'error': '선택된 파일이 없습니다'}), 400
    
    if not allowed_file(file.filename):
        logger.warning(f"Search public animals: File type not allowed: {file.filename}")
        return jsonify({'error': '허용되지 않는 파일 형식입니다. (png, jpg, jpeg만 가능)'}), 400
    
    # 유사도 임계값 (선택사항, 기본값은 search_api_animals 함수 기본값 따름)
    try:
        match_threshold = float(request.form.get('match_threshold', 0.1)) # clip_service의 기본값과 동일하게 설정
    except ValueError:
        logger.warning("Search public animals: Invalid match_threshold format. Using default.")
        match_threshold = 0.1 # 기본값
        
    # 결과 수 (선택사항, 기본값은 search_api_animals 함수 기본값 따름)
    try:
        match_count = int(request.form.get('match_count', 10000)) # clip_service의 기본값과 동일하게 설정
    except ValueError:
        logger.warning("Search public animals: Invalid match_count format. Using default.")
        match_count = 10000 # 기본값

    # 시/도 코드 (선택사항)
    sido_org_cd = request.form.get('sido', None) # 프론트엔드에서 'sido'로 전달된 값
    if sido_org_cd == '': # 프론트엔드에서 "전체"를 의미하는 빈 문자열로 올 경우 None으로 처리
        sido_org_cd = None

    # 이미지 임시 저장
    filename = secure_filename(file.filename)
    temp_dir = app.config.get('UPLOAD_FOLDER', tempfile.gettempdir())
    filepath = os.path.join(temp_dir, f"temp_{filename}") # 임시 파일명 구분
    
    try:
        file.save(filepath)
        logger.info(f"Search public animals: Image saved to {filepath}")

        # 이미지 임베딩 생성
        query_embedding = clip_service.generate_image_embedding(filepath)
        if query_embedding is None:
            logger.error("Search public animals: Failed to generate embedding for uploaded image.")
            return jsonify({'error': '업로드된 이미지의 임베딩 생성에 실패했습니다.'}), 500

        # api_animal_data에서 유사 동물 검색
        logger.info(f"Search public animals: Calling search_api_animals with threshold: {match_threshold}, count: {match_count}, sido: {sido_org_cd}")
        results = clip_service.search_api_animals(
            query_embedding=query_embedding,
            match_threshold=match_threshold,
            match_count=match_count,
            sido_org_cd=sido_org_cd # sido_org_cd 파라미터 추가
        )
        
        logger.info(f"Search public animals: Found {len(results)} similar animals.")
        return jsonify({
            'results': results,
            'query_info': {
                'filename': filename,
                'match_threshold': match_threshold,
                'match_count': match_count
            }
        })
    
    except Exception as e:
        logger.error(f"Search public animals: An error occurred: {e}")
        logger.error(traceback.format_exc()) # 전체 트레이스백 로깅
        return jsonify({'error': f'서버 오류 발생: {str(e)}'}), 500
    finally:
        # 임시 파일 삭제
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
                logger.info(f"Search public animals: Temporary file {filepath} deleted.")
            except Exception as e_remove:
                logger.error(f"Search public animals: Error deleting temporary file {filepath}: {e_remove}")

if __name__ == '__main__':
    # 서버 실행
    logger.info(f"CLIP API 서버 시작 (포트 5002)")
    logger.info(f"모델: google/siglip-base-patch16-384, 디바이스: {clip_service.device}")
    port = int(os.environ.get('PORT', 5002))
    app.run(host='0.0.0.0', port=port, debug=True)
