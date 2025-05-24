import axios from 'axios';

// API 기본 URL
const API_BASE_URL = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Axios 인스턴스 생성
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
    'ngrok-skip-browser-warning': 'true'
  }
});

/**
 * 서버 상태 확인
 * @returns {Promise<Object>} 서버 상태 정보
 */
export const checkHealth = async () => {
  try {
    const response = await apiClient.get('/health');
    return response.data;
  } catch (error) {
    console.error('서버 상태 확인 실패:', error);
    throw error;
  }
};

/**
 * 사용 가능한 모델 목록 조회
 * @returns {Promise<Object>} 모델 목록 정보
 */
export const getModels = async () => {
  try {
    const response = await apiClient.get('/models');
    return response.data;
  } catch (error) {
    console.error('모델 목록 조회 실패:', error);
    throw error;
  }
};

/**
 * 이미지와 텍스트를 사용하여 검색 수행
 * @param {File} imageFile - 검색할 이미지 파일
 * @param {string} text - 검색 텍스트 (선택 사항)
 * @returns {Promise<Object>} 검색 결과
 */
export const searchWithImageAndText = async (imageFile, text) => {
  try {
    const formData = new FormData();
    if (imageFile) {
      formData.append('image', imageFile);
    }
    if (text) {
      formData.append('text', text);
      // 백엔드 API가 'text_query' 매개변수를 기대하는 경우를 위한 처리
      formData.append('text_query', text);
    }

    const response = await axios.post(`${API_BASE_URL}/search`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    });

    // 응답 구조 디버깅
    console.log('API 응답 구조:', response.data);
    
    // 데이터 형식 표준화
    if (response.data.results) {
      // 이미 예상 형식인 경우
      return {
        results: response.data.results,
        processing_time_ms: response.data.processing_time_ms || 0
      };
    } else if (Array.isArray(response.data)) {
      // 배열로 직접 반환된 경우
      return {
        results: response.data,
        processing_time_ms: 0
      };
    } else if (response.data) {
      // 다른 구조의 응답인 경우 처리
      return {
        results: [response.data].filter(Boolean), // 유효한 경우만 포함
        processing_time_ms: 0
      };
    }
    
    // 기본 반환값 (빈 결과)
    return {
      results: [],
      processing_time_ms: 0
    };
  } catch (error) {
    console.error('검색 실패:', error);
    throw error;
  }
};

/**
 * 검색 결과의 상세 정보 조회
 * @param {string} resultId - 결과 ID
 * @returns {Promise<Object>} 결과 상세 정보
 */
export const getResultDetails = async (resultId) => {
  try {
    console.log("services/api.js의 getResultDetails 호출, resultId:", resultId);
    // 쿼리 파라미터 방식에서 경로 파라미터 방식으로 변경
    const response = await apiClient.get(`/results/${resultId}`);
    return response.data;
  } catch (error) {
    console.error('결과 조회 실패:', error);
    throw error;
  }
};

/**
 * 이미지 및 텍스트 임베딩 생성
 * @param {File} imageFile - 이미지 파일
 * @param {string} text - 텍스트 (선택 사항)
 * @returns {Promise<Object>} 생성된 임베딩
 */
export const createEmbedding = async (imageFile, text) => {
  try {
    const formData = new FormData();
    formData.append('image', imageFile);
    
    if (text) {
      formData.append('text', text);
    }

    const response = await axios.post(`${API_BASE_URL}/embed`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    });
    return response.data;
  } catch (error) {
    console.error('임베딩 생성 실패:', error);
    throw error;
  }
};

/**
 * 텍스트만 사용하여 임베딩 생성
 * @param {string} text - 텍스트
 * @returns {Promise<Object>} 생성된 임베딩
 */
export const createTextEmbedding = async (text) => {
  try {
    const response = await apiClient.post('/embed', { text });
    return response.data;
  } catch (error) {
    console.error('텍스트 임베딩 생성 실패:', error);
    throw error;
  }
};

export default {
  checkHealth,
  getModels,
  searchWithImageAndText,
  getResultDetails,
  createEmbedding,
  createTextEmbedding
};
