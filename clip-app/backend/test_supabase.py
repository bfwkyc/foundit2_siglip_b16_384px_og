import os
from dotenv import load_dotenv
from supabase import create_client
import torch
from transformers import CLIPProcessor, CLIPModel

# 환경 변수 로드
load_dotenv()

def test_supabase_connection():
    """Supabase 연결 테스트"""
    print("Supabase 연결 테스트 중...")
    
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        print("오류: SUPABASE_URL 또는 SUPABASE_KEY가 설정되지 않았습니다.")
        return False
    
    try:
        # Supabase 클라이언트 초기화
        supabase = create_client(supabase_url, supabase_key)
        
        # 간단한 쿼리 실행
        response = supabase.table('pet_embeddings').select('id').limit(1).execute()
        
        print(f"연결 성공: {response}")
        return True
    except Exception as e:
        print(f"연결 실패: {str(e)}")
        return False

def test_clip_model():
    """CLIP 모델 로드 테스트"""
    print("\nCLIP 모델 로드 테스트 중...")
    
    model_name = os.getenv('MODEL_NAME', 'openai/clip-vit-base-patch32')
    
    try:
        # CLIP 모델 로드
        model = CLIPModel.from_pretrained(
            model_name,
            torch_dtype=torch.float32,
            low_cpu_mem_usage=True
        )
        processor = CLIPProcessor.from_pretrained(model_name)
        
        print(f"모델 로드 성공: {model_name}")
        print(f"모델 타입: {type(model).__name__}")
        print(f"프로세서 타입: {type(processor).__name__}")
        return True
    except Exception as e:
        print(f"모델 로드 실패: {str(e)}")
        return False

def test_vector_operations():
    """벡터 연산 테스트"""
    print("\n벡터 연산 테스트 중...")
    
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    try:
        # Supabase 클라이언트 초기화
        supabase = create_client(supabase_url, supabase_key)
        
        # 테스트용 벡터
        test_vector = [0.1] * 512  # 512차원 테스트 벡터
        
        # 백터 연산 함수 호출 테스트
        response = supabase.rpc(
            'match_pet_embeddings',
            {
                'query_embedding': test_vector,
                'match_threshold': 0.5,
                'match_count': 5
            }
        ).execute()
        
        print(f"벡터 연산 성공: {response}")
        return True
    except Exception as e:
        print(f"벡터 연산 실패: {str(e)}")
        return False

if __name__ == "__main__":
    print("===== Supabase pgvector 테스트 =====")
    
    # 테스트 실행
    supabase_ok = test_supabase_connection()
    clip_ok = test_clip_model()
    vector_ok = test_vector_operations() if supabase_ok else False
    
    # 결과 요약
    print("\n===== 테스트 결과 =====")
    print(f"Supabase 연결: {'성공' if supabase_ok else '실패'}")
    print(f"CLIP 모델 로드: {'성공' if clip_ok else '실패'}")
    print(f"벡터 연산: {'성공' if vector_ok else '실패'}")
    
    if supabase_ok and clip_ok and vector_ok:
        print("\n모든 테스트 성공! Supabase pgvector와 CLIP 모델 연동이 준비되었습니다.")
    else:
        print("\n일부 테스트가 실패했습니다. 위 오류 메시지를 확인하세요.") 